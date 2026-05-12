import os
import re
from typing import TYPE_CHECKING, Generic, Type, TypeVar, get_args, get_origin

import httpx
from fastapi import BackgroundTasks
from pydantic import BaseModel

from .context import RequestContext
from .exceptions import EndpointCallError, EndpointConfigError

if TYPE_CHECKING:
    from .kit import BackendKit

TRequest = TypeVar("TRequest", bound=BaseModel)
TResponse = TypeVar("TResponse", bound=BaseModel)


def _resolve_path(path_template: str, data: dict) -> tuple[str, dict]:
    """Interpolate path params into the URL template, return (url, remaining_data)."""
    path_param_names = set(re.findall(r"\{(\w+)\}", path_template))
    if not path_param_names:
        return path_template, data
    url = path_template
    remaining = {}
    for key, value in data.items():
        if key in path_param_names:
            url = url.replace(f"{{{key}}}", str(value))
        else:
            remaining[key] = value
    return url, remaining


class Endpoint(Generic[TRequest, TResponse]):
    _kit: "BackendKit"
    _path: str
    _local_path: str
    _method: str
    _tags: list[str] | None
    _summary: str | None
    _description: str | None
    _deprecated: bool
    context: RequestContext
    background_tasks: BackgroundTasks

    def add_background_task(self, func, *args, **kwargs) -> None:
        self.background_tasks.add_task(func, *args, **kwargs)

    # --- Hooks (override in subclasses) ---

    async def authenticate(self) -> None:
        """Runs before every request. Raise UnauthorizedError/ForbiddenError to reject."""

    async def before_handle(self, request: TRequest) -> None:
        """Runs after authentication, before handle()."""

    async def handle(self, request: TRequest) -> TResponse:
        raise NotImplementedError

    async def after_handle(self, request: TRequest, response: TResponse) -> TResponse:
        """Runs after handle(). May modify and return the response."""
        return response

    # --- Internals ---

    @classmethod
    def _get_type_args(cls) -> tuple[Type[TRequest], Type[TResponse]]:
        for base in getattr(cls, "__orig_bases__", []):
            origin = get_origin(base)
            if origin is not None and issubclass(origin, Endpoint):
                args = get_args(base)
                if len(args) == 2:
                    return args[0], args[1]
        raise EndpointConfigError(
            f"{cls.__name__} must directly subclass Endpoint[TRequest, TResponse]"
        )

    @classmethod
    async def call(
        cls,
        request: TRequest | None = None,
        *,
        mode: str | None = None,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
        **kwargs,
    ) -> TResponse:
        if request is not None and kwargs:
            raise TypeError(
                f"{cls.__name__}.call() received both a request instance and keyword arguments"
            )
        if request is None:
            request_type, _ = cls._get_type_args()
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

        _, response_type = cls._get_type_args()

        if effective_mode == "local":
            return await cls._call_local(request, response_type, headers)
        elif effective_mode == "remote":
            if not effective_base_url:
                raise EndpointConfigError(
                    "base_url is required in remote mode — "
                    "set BACKENDKIT_BASE_URL or pass base_url= to call()"
                )
            return await cls._call_remote(request, response_type, effective_base_url, headers)
        else:
            raise EndpointConfigError(
                f"Unknown mode {effective_mode!r} — expected 'local' or 'remote'"
            )

    @classmethod
    async def _call_local(
        cls,
        request: TRequest,
        response_type: Type[TResponse],
        headers: dict[str, str] | None,
    ) -> TResponse:
        client = cls._kit._local_client
        if client is not None:
            resp = await cls._send(client, request, headers)
            return cls._parse_response(resp, response_type)
        transport = httpx.ASGITransport(app=cls._kit.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as tmp:
            resp = await cls._send(tmp, request, headers)
        return cls._parse_response(resp, response_type)

    @classmethod
    async def _call_remote(
        cls,
        request: TRequest,
        response_type: Type[TResponse],
        base_url: str,
        headers: dict[str, str] | None,
    ) -> TResponse:
        client = cls._kit._remote_client
        if client is not None and base_url == cls._kit._base_url:
            resp = await cls._send(client, request, headers)
            return cls._parse_response(resp, response_type)
        async with httpx.AsyncClient(base_url=base_url) as tmp:
            resp = await cls._send(tmp, request, headers)
        return cls._parse_response(resp, response_type)

    @classmethod
    async def _send(
        cls,
        client: httpx.AsyncClient,
        request: TRequest,
        headers: dict[str, str] | None,
    ) -> httpx.Response:
        method = cls._method.lower()
        url, remaining = _resolve_path(cls._path, request.model_dump())
        extra = {"headers": headers} if headers else {}
        if method in ("post", "put", "patch"):
            return await getattr(client, method)(url, json=remaining, **extra)
        else:
            return await getattr(client, method)(url, params=remaining, **extra)

    @classmethod
    def _parse_response(
        cls,
        resp: httpx.Response,
        response_type: Type[TResponse],
    ) -> TResponse:
        if resp.is_error:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise EndpointCallError(resp.status_code, detail)
        return response_type.model_validate(resp.json())
