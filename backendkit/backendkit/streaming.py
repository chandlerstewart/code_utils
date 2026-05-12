import os
from typing import TYPE_CHECKING, AsyncIterator, Generic, Type, TypeVar, get_args, get_origin

import httpx
from fastapi import BackgroundTasks
from pydantic import BaseModel

from .endpoint import _resolve_path
from .exceptions import EndpointCallError, EndpointConfigError

if TYPE_CHECKING:
    from .context import RequestContext
    from .kit import BackendKit

TRequest = TypeVar("TRequest", bound=BaseModel)


class StreamingEndpoint(Generic[TRequest]):
    _kit: "BackendKit"
    _path: str
    _local_path: str
    _method: str
    _tags: list[str] | None
    _summary: str | None
    _description: str | None
    _deprecated: bool
    context: "RequestContext"
    background_tasks: BackgroundTasks

    # --- Hooks ---

    async def authenticate(self) -> None:
        """Runs before every request. Raise UnauthorizedError/ForbiddenError to reject."""

    async def before_stream(self, request: TRequest) -> None:
        """Runs after authentication, before stream()."""

    async def stream(self, request: TRequest) -> AsyncIterator[str]:
        """Yield string chunks. Each chunk is sent as an SSE data frame."""
        raise NotImplementedError
        yield  # marks this as an async generator function

    def add_background_task(self, func, *args, **kwargs) -> None:
        self.background_tasks.add_task(func, *args, **kwargs)

    # --- Client ---

    @classmethod
    def _get_request_type(cls) -> Type[TRequest]:
        for base in getattr(cls, "__orig_bases__", []):
            origin = get_origin(base)
            if origin is not None and issubclass(origin, StreamingEndpoint):
                args = get_args(base)
                if args:
                    return args[0]
        raise EndpointConfigError(
            f"{cls.__name__} must directly subclass StreamingEndpoint[TRequest]"
        )

    @classmethod
    async def stream_call(
        cls,
        request: TRequest | None = None,
        *,
        mode: str | None = None,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        if request is not None and kwargs:
            raise TypeError(
                f"{cls.__name__}.stream_call() received both a request instance and keyword arguments"
            )
        if request is None:
            request_type = cls._get_request_type()
            request = request_type(**kwargs)

        if not hasattr(cls, "_kit"):
            raise EndpointConfigError(
                f"{cls.__name__} is not registered with a BackendKit instance"
            )

        effective_mode = mode or os.environ.get("BACKENDKIT_MODE", "local")
        effective_base_url = (
            base_url
            or os.environ.get("BACKENDKIT_BASE_URL")
            or cls._kit._base_url
        )

        url, remaining = _resolve_path(cls._path, request.model_dump())
        method = cls._method.upper()
        extra = {"headers": headers} if headers else {}

        if effective_mode == "local":
            client = cls._kit._local_client
            if client is not None:
                async for chunk in _stream_request(client, method, url, remaining, extra):
                    yield chunk
            else:
                transport = httpx.ASGITransport(app=cls._kit.app)
                async with httpx.AsyncClient(
                    transport=transport, base_url="http://testserver"
                ) as tmp:
                    async for chunk in _stream_request(tmp, method, url, remaining, extra):
                        yield chunk
        else:
            if not effective_base_url:
                raise EndpointConfigError(
                    "base_url is required in remote mode — "
                    "set BACKENDKIT_BASE_URL or pass base_url= to call()"
                )
            client = cls._kit._remote_client
            if client is not None and base_url == cls._kit._base_url:
                async for chunk in _stream_request(client, method, url, remaining, extra):
                    yield chunk
            else:
                async with httpx.AsyncClient(base_url=effective_base_url) as tmp:
                    async for chunk in _stream_request(tmp, method, url, remaining, extra):
                        yield chunk


async def _stream_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    data: dict,
    extra: dict,
) -> AsyncIterator[str]:
    if method in ("POST", "PUT", "PATCH"):
        kwargs = {"json": data, **extra}
    else:
        kwargs = {"params": data, **extra}

    async with client.stream(method, url, **kwargs) as response:
        if response.is_error:
            content = await response.aread()
            try:
                import json
                detail = json.loads(content).get("detail", content.decode())
            except Exception:
                detail = content.decode()
            raise EndpointCallError(response.status_code, detail)

        async for line in response.aiter_lines():
            if line.startswith("data: "):
                yield line[6:]
