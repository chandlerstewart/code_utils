import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Callable, Type

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import create_model

from .context import RequestContext
from .endpoint import Endpoint
from .exceptions import EndpointError, TooManyRequestsError
from .logging import get_logger, setup_logging
from .streaming import StreamingEndpoint, _stream_request

_log = get_logger(__name__)

_RATE_PERIODS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def _parse_rate(rate_str: str) -> tuple[int, int]:
    """Parse '10/minute' → (10, 60). Raises ValueError on bad format."""
    try:
        limit_part, period = rate_str.split("/")
        limit = int(limit_part.strip())
        window = _RATE_PERIODS[period.strip().lower()]
        return limit, window
    except (ValueError, KeyError):
        raise ValueError(
            f"Invalid rate limit {rate_str!r}. "
            "Expected format: 'N/second', 'N/minute', 'N/hour', or 'N/day'."
        )


class _RateLimiter:
    """In-memory sliding window rate limiter. Safe for single-process deployments."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self._limit = limit
        self._window = window_seconds
        self._requests: dict[str, deque] = defaultdict(deque)

    def is_allowed(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        bucket = self._requests[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self._limit:
            return False
        bucket.append(now)
        return True


async def _make_context(request: Request) -> RequestContext:
    return RequestContext(raw=request)


async def _invoke(
    cls: Type[Endpoint],
    request,
    context: RequestContext,
    background_tasks: BackgroundTasks,
    rate_limiter: "_RateLimiter | None" = None,
):
    if rate_limiter is not None:
        client_ip = context.raw.client.host if context.raw.client else "unknown"
        key = f"{cls._path}:{client_ip}"
        if not rate_limiter.is_allowed(key):
            raise TooManyRequestsError()
    instance = cls()
    instance.context = context
    instance.background_tasks = background_tasks
    await instance.authenticate()
    await instance.before_handle(request)
    response = await instance.handle(request)
    return await instance.after_handle(request, response)


def _make_body_type(request_type, path_param_names: set):
    """Return a Pydantic model with path param fields removed, or None if no fields remain."""
    if not path_param_names:
        return request_type

    non_path = {
        name: (info.annotation, info)
        for name, info in request_type.model_fields.items()
        if name not in path_param_names
    }

    if len(non_path) == len(request_type.model_fields):
        return request_type

    if not non_path:
        return None

    return create_model(f"_{request_type.__name__}Body", **non_path)


class BackendKit:
    def __init__(
        self,
        base_url: str | None = None,
        prefix: str = "",
        health_path: str = "/health",
        **fastapi_kwargs,
    ) -> None:
        self._base_url = base_url
        self._prefix = self._normalize_prefix(prefix)
        self._endpoints: list[Type[Endpoint] | Type[StreamingEndpoint]] = []
        self._local_client: httpx.AsyncClient | None = None
        self._remote_client: httpx.AsyncClient | None = None
        self._health_checks: dict[str, Callable] = {}

        user_lifespan = fastapi_kwargs.pop("lifespan", None)
        self._user_lifespan = user_lifespan
        self.app = FastAPI(lifespan=self._lifespan, **fastapi_kwargs)
        self.app.add_exception_handler(EndpointError, self._handle_endpoint_error)
        self._register_health_route(health_path)

    # --- Lifecycle ---

    async def startup(self) -> None:
        """Open persistent clients. Called automatically via lifespan when serving."""
        if self._local_client is not None:
            return
        setup_logging()
        self._local_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://testserver",
        )
        if self._base_url:
            self._remote_client = httpx.AsyncClient(base_url=self._base_url)
        _log.info("BackendKit started — %d endpoint(s) registered", len(self._endpoints))

    async def shutdown(self) -> None:
        """Close persistent clients."""
        if self._local_client:
            await self._local_client.aclose()
            self._local_client = None
        if self._remote_client:
            await self._remote_client.aclose()
            self._remote_client = None
        _log.info("BackendKit shut down")

    async def __aenter__(self) -> "BackendKit":
        await self.startup()
        return self

    async def __aexit__(self, *_) -> None:
        await self.shutdown()

    @asynccontextmanager
    async def _lifespan(self, app: FastAPI):
        await self.startup()
        if self._user_lifespan:
            async with self._user_lifespan(app):
                yield
        else:
            yield
        await self.shutdown()

    # --- Registration ---

    def endpoint(
        self,
        path: str,
        method: str = "POST",
        *,
        tags: list[str] | None = None,
        summary: str | None = None,
        description: str | None = None,
        deprecated: bool = False,
        rate_limit: str | None = None,
    ) -> Callable:
        def decorator(cls: Type[Endpoint] | Type[StreamingEndpoint]) -> Type:
            cls._kit = self
            cls._local_path = path
            cls._path = self._prefix + path
            cls._method = method.upper()
            cls._tags = tags
            cls._summary = summary
            cls._description = description
            cls._deprecated = deprecated
            cls._rate_limiter = (
                _RateLimiter(*_parse_rate(rate_limit)) if rate_limit else None
            )
            self._endpoints.append(cls)
            self._register_route(cls)
            return cls

        return decorator

    def include(self, other: "BackendKit", prefix: str = "") -> None:
        """Mount another kit's routes onto this app.

        Full path = prefix + other._prefix + endpoint._local_path.
        After inclusion, endpoint.call() routes through this kit's app.
        Register all endpoints on the other kit before calling include().
        """
        extra = self._normalize_prefix(prefix)
        for ep_cls in other._endpoints:
            ep_cls._kit = self
            ep_cls._path = extra + other._prefix + ep_cls._local_path
            self._register_route(ep_cls)

    def exception(
        self,
        exc_type: Type[Exception],
        *,
        status_code: int,
        detail: str | Callable[[Exception], str] | None = None,
    ) -> None:
        """Map an arbitrary exception type to an HTTP status code."""

        async def handler(request: Request, exc: Exception) -> JSONResponse:
            if callable(detail):
                msg = detail(exc)
            elif detail is not None:
                msg = detail
            else:
                msg = str(exc)
            return JSONResponse(status_code=status_code, content={"detail": msg})

        self.app.add_exception_handler(exc_type, handler)

    def cors(
        self,
        *,
        origins: list[str] = ["*"],
        allow_credentials: bool = False,
        allow_methods: list[str] = ["*"],
        allow_headers: list[str] = ["*"],
    ) -> None:
        """
        Enable CORS for the app.

        Call this once after creating your BackendKit instance:

            kit = BackendKit()
            kit.cors(origins=["https://myapp.com"])

        For development:
            kit.cors(origins=["*"])

        For authenticated requests (cookies / Authorization header from browser):
            kit.cors(origins=["https://myapp.com"], allow_credentials=True)
            # Note: allow_credentials=True requires explicit origins, not ["*"]
        """
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=allow_credentials,
            allow_methods=allow_methods,
            allow_headers=allow_headers,
        )

    def middleware(self, func: Callable) -> Callable:
        """Register an HTTP middleware on the app."""
        self.app.middleware("http")(func)
        return func

    def health_check(self, name: str) -> Callable:
        """
        Register a named health check function.

        The function should raise any exception if the check fails.
        Returning normally means the check passed.

            @kit.health_check("database")
            async def check_db():
                await db.execute("SELECT 1")
        """
        def decorator(func: Callable) -> Callable:
            self._health_checks[name] = func
            return func
        return decorator

    # --- Route building ---

    def _register_health_route(self, path: str) -> None:
        kit = self

        async def health_handler() -> JSONResponse:
            checks: dict[str, dict] = {}
            degraded = False

            for name, func in kit._health_checks.items():
                try:
                    await func()
                    checks[name] = {"status": "ok"}
                except Exception as exc:
                    checks[name] = {"status": "error", "detail": str(exc)}
                    degraded = True

            status = "degraded" if degraded else "ok"
            code = 503 if degraded else 200
            body: dict = {"status": status}
            if checks:
                body["checks"] = checks
            return JSONResponse(content=body, status_code=code)

        self.app.add_api_route(
            path,
            health_handler,
            methods=["GET"],
            tags=["Health"],
            summary="Health check",
            include_in_schema=True,
        )

    def _register_route(self, cls) -> None:
        if isinstance(cls, type) and issubclass(cls, StreamingEndpoint):
            self._register_streaming_route(cls)
        else:
            self._register_standard_route(cls)

    def _register_standard_route(self, cls: Type[Endpoint]) -> None:
        request_type, response_type = cls._get_type_args()
        method = cls._method
        rate_limiter = getattr(cls, "_rate_limiter", None)

        path_param_names = set(re.findall(r"\{(\w+)\}", cls._path))
        body_type = _make_body_type(request_type, path_param_names)
        has_body = body_type is not None and bool(body_type.model_fields)

        if not path_param_names:
            # ── No path params ────────────────────────────────────────────────
            if method == "GET" and not has_body:
                # No query fields — instantiate the empty model directly so
                # FastAPI doesn't see BaseModel.__init__(**data) as a required param.
                async def handler(
                    context=Depends(_make_context),
                    background_tasks=None,
                ) -> response_type:
                    return await _invoke(cls, request_type(), context, background_tasks, rate_limiter)

                handler.__annotations__ = {
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": response_type,
                }
            elif method == "GET":
                async def handler(
                    request=Depends(),
                    context=Depends(_make_context),
                    background_tasks=None,
                ) -> response_type:
                    return await _invoke(cls, request, context, background_tasks, rate_limiter)

                handler.__annotations__ = {
                    "request": request_type,
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": response_type,
                }
            else:
                async def handler(
                    request,
                    context=Depends(_make_context),
                    background_tasks=None,
                ) -> response_type:
                    return await _invoke(cls, request, context, background_tasks, rate_limiter)

                handler.__annotations__ = {
                    "request": request_type,
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": response_type,
                }

        elif has_body:
            # ── Path params + body/query fields ──────────────────────────────
            if method == "GET":
                async def handler(
                    _body=Depends(),
                    context=Depends(_make_context),
                    background_tasks=None,
                ) -> response_type:
                    data = _body.model_dump()
                    data.update(context.path_params)
                    return await _invoke(
                        cls, request_type.model_validate(data), context, background_tasks, rate_limiter
                    )
            else:
                async def handler(
                    _body,
                    context=Depends(_make_context),
                    background_tasks=None,
                ) -> response_type:
                    data = _body.model_dump()
                    data.update(context.path_params)
                    return await _invoke(
                        cls, request_type.model_validate(data), context, background_tasks, rate_limiter
                    )

            handler.__annotations__ = {
                "_body": body_type,
                "context": RequestContext,
                "background_tasks": BackgroundTasks,
                "return": response_type,
            }

        else:
            # ── Path params only ─────────────────────────────────────────────
            async def handler(
                context=Depends(_make_context),
                background_tasks=None,
            ) -> response_type:
                return await _invoke(
                    cls,
                    request_type.model_validate(dict(context.path_params)),
                    context,
                    background_tasks,
                    rate_limiter,
                )

            handler.__annotations__ = {
                "context": RequestContext,
                "background_tasks": BackgroundTasks,
                "return": response_type,
            }

        handler.__name__ = f"{cls.__name__}_handler"

        self.app.add_api_route(
            cls._path,
            handler,
            methods=[method],
            response_model=response_type,
            tags=getattr(cls, "_tags", None),
            summary=getattr(cls, "_summary", None),
            description=getattr(cls, "_description", None),
            deprecated=getattr(cls, "_deprecated", False),
        )

    def _register_streaming_route(self, cls: Type[StreamingEndpoint]) -> None:
        request_type = cls._get_request_type()
        method = cls._method

        path_param_names = set(re.findall(r"\{(\w+)\}", cls._path))
        body_type = _make_body_type(request_type, path_param_names)
        has_body = body_type is not None and bool(body_type.model_fields)

        if not path_param_names:
            if method == "GET" and not has_body:
                async def handler(
                    context=Depends(_make_context),
                    background_tasks=None,
                ):
                    return await _invoke_stream(cls, request_type(), context, background_tasks)

                handler.__annotations__ = {
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": StreamingResponse,
                }
            elif method == "GET":
                async def handler(
                    request=Depends(),
                    context=Depends(_make_context),
                    background_tasks=None,
                ):
                    return await _invoke_stream(cls, request, context, background_tasks)

                handler.__annotations__ = {
                    "request": request_type,
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": StreamingResponse,
                }
            else:
                async def handler(
                    request,
                    context=Depends(_make_context),
                    background_tasks=None,
                ):
                    return await _invoke_stream(cls, request, context, background_tasks)

                handler.__annotations__ = {
                    "request": request_type,
                    "context": RequestContext,
                    "background_tasks": BackgroundTasks,
                    "return": StreamingResponse,
                }

        elif has_body:
            if method == "GET":
                async def handler(
                    _body=Depends(),
                    context=Depends(_make_context),
                    background_tasks=None,
                ):
                    data = _body.model_dump()
                    data.update(context.path_params)
                    return await _invoke_stream(
                        cls, request_type.model_validate(data), context, background_tasks
                    )
            else:
                async def handler(
                    _body,
                    context=Depends(_make_context),
                    background_tasks=None,
                ):
                    data = _body.model_dump()
                    data.update(context.path_params)
                    return await _invoke_stream(
                        cls, request_type.model_validate(data), context, background_tasks
                    )

            handler.__annotations__ = {
                "_body": body_type,
                "context": RequestContext,
                "background_tasks": BackgroundTasks,
                "return": StreamingResponse,
            }

        else:
            async def handler(
                context=Depends(_make_context),
                background_tasks=None,
            ):
                return await _invoke_stream(
                    cls,
                    request_type.model_validate(dict(context.path_params)),
                    context,
                    background_tasks,
                )

            handler.__annotations__ = {
                "context": RequestContext,
                "background_tasks": BackgroundTasks,
                "return": StreamingResponse,
            }

        handler.__name__ = f"{cls.__name__}_handler"

        self.app.add_api_route(
            cls._path,
            handler,
            methods=[method],
            tags=getattr(cls, "_tags", None),
            summary=getattr(cls, "_summary", None),
            description=getattr(cls, "_description", None),
            deprecated=getattr(cls, "_deprecated", False),
        )

    @staticmethod
    def _normalize_prefix(prefix: str) -> str:
        if not prefix:
            return ""
        return "/" + prefix.strip("/")

    @staticmethod
    async def _handle_endpoint_error(request: Request, exc: EndpointError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )


async def _invoke_stream(
    cls: Type[StreamingEndpoint],
    request,
    context: RequestContext,
    background_tasks: BackgroundTasks,
) -> StreamingResponse:
    instance = cls()
    instance.context = context
    instance.background_tasks = background_tasks
    await instance.authenticate()
    await instance.before_stream(request)

    async def generate():
        async for chunk in instance.stream(request):
            yield f"data: {chunk}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
