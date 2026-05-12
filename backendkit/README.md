# backendkit

FastAPI backend boilerplate — typed endpoints, streaming, pagination, and dual-mode calling (local in-process or remote HTTP) with zero repeated setup.

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from pydantic import BaseModel
from backendkit import BackendKit, Endpoint

kit = BackendKit()

class SumRequest(BaseModel):
    a: float
    b: float

class SumResponse(BaseModel):
    result: float

@kit.endpoint("/sum")
class SumEndpoint(Endpoint[SumRequest, SumResponse]):
    async def handle(self, request: SumRequest) -> SumResponse:
        return SumResponse(result=request.a + request.b)

# Call it directly — no HTTP server needed
result = await SumEndpoint.call(a=1, b=2)
# or
result = await SumEndpoint.call(SumRequest(a=1, b=2))
```

## Running the server

```python
import uvicorn
uvicorn.run(kit.app, host="0.0.0.0", port=8000)
```

---

## Endpoints

### Defining an endpoint

```python
@kit.endpoint("/path", method="POST")
class MyEndpoint(Endpoint[RequestModel, ResponseModel]):
    async def handle(self, request: RequestModel) -> ResponseModel:
        ...
```

`method` defaults to `POST`. Supports `GET`, `POST`, `PUT`, `PATCH`, `DELETE`.

### Calling an endpoint

```python
# Kwargs form (constructs the request model for you)
result = await MyEndpoint.call(field1=value1, field2=value2)

# Instance form
result = await MyEndpoint.call(MyRequest(field1=value1))

# Remote mode
result = await MyEndpoint.call(mode="remote", base_url="https://api.example.com")
```

### Path parameters

```python
class UserRequest(BaseModel):
    user_id: int
    include_deleted: bool = False

@kit.endpoint("/users/{user_id}", method="GET")
class GetUserEndpoint(Endpoint[UserRequest, UserResponse]):
    async def handle(self, request: UserRequest) -> UserResponse:
        ...
```

---

## Hooks

Override any hook in your endpoint class. They run in order: `authenticate` → `before_handle` → `handle` → `after_handle`.

```python
@kit.endpoint("/orders")
class CreateOrderEndpoint(Endpoint[OrderRequest, OrderResponse]):
    async def authenticate(self) -> None:
        # Raise UnauthorizedError or ForbiddenError to reject
        if not self.context.headers.get("authorization"):
            raise UnauthorizedError()

    async def before_handle(self, request: OrderRequest) -> None:
        # Runs after auth, before handle — good for validation/logging
        ...

    async def handle(self, request: OrderRequest) -> OrderResponse:
        ...

    async def after_handle(self, request: OrderRequest, response: OrderResponse) -> OrderResponse:
        # May modify and return the response
        return response
```

### Request context

Inside any hook or `handle`, `self.context` gives you access to the raw request:

```python
self.context.headers        # case-insensitive header mapping
self.context.method         # "POST", "GET", etc.
self.context.url            # full URL
self.context.query_params   # query string params
self.context.path_params    # path param dict
self.context.raw            # raw Starlette Request
```

---

## Streaming (SSE)

```python
from backendkit import StreamingEndpoint

class CountRequest(BaseModel):
    n: int = 5

@kit.endpoint("/count")
class CountEndpoint(StreamingEndpoint[CountRequest]):
    async def stream(self, request: CountRequest):
        for i in range(request.n):
            yield str(i)

# Client side
async for chunk in CountEndpoint.stream_call(n=3):
    print(chunk)  # "0", "1", "2"
```

---

## Pagination

```python
from backendkit import Endpoint, Page, PageRequest, CursorPage, CursorRequest

# Offset pagination
class ListRequest(PageRequest):  # adds page, page_size fields
    pass

class ListResponse(Page[Item]):  # adds items, total, pages fields
    pass

@kit.endpoint("/items", method="GET")
class ListEndpoint(Endpoint[ListRequest, ListResponse]):
    async def handle(self, request: ListRequest) -> ListResponse:
        start = (request.page - 1) * request.page_size
        return ListResponse.of(items[start:start + request.page_size], total=len(items), request=request)

# Cursor pagination
class CursorListResponse(CursorPage[Item]):  # adds items, next_cursor, has_more
    pass
```

---

## Background Tasks

```python
@kit.endpoint("/notify")
class NotifyEndpoint(Endpoint[NotifyRequest, NotifyResponse]):
    async def handle(self, request: NotifyRequest) -> NotifyResponse:
        self.add_background_task(send_email, to=request.email)
        return NotifyResponse(queued=True)
```

---

## Exceptions

Raise these anywhere in your endpoint — they map directly to HTTP status codes:

| Exception | Status |
|---|---|
| `NotFoundError` | 404 |
| `BadRequestError` | 400 |
| `UnauthorizedError` | 401 |
| `ForbiddenError` | 403 |
| `ConflictError` | 409 |
| `UnprocessableError` | 422 |

```python
from backendkit import NotFoundError, UnauthorizedError

raise NotFoundError("User not found")
raise UnauthorizedError()  # detail defaults to "Unauthorized"
```

Map your own exceptions:

```python
kit.exception(InsufficientFundsError, status_code=402, detail="Insufficient funds")
# or with a callable
kit.exception(InsufficientFundsError, status_code=402, detail=lambda e: str(e))
```

---

## Routing & Prefixes

```python
# Prefix all routes on a kit
api = BackendKit(prefix="/api/v1")

# Combine kits
main = BackendKit()
main.include(api)
main.include(other_kit, prefix="/internal")
```

---

## CORS

Enable cross-origin requests for your frontend — call once after creating the kit:

```python
kit = BackendKit()

# Development
kit.cors(origins=["*"])

# Production
kit.cors(
    origins=["https://myapp.com", "https://www.myapp.com"],
    allow_credentials=True,   # required if sending Authorization headers or cookies from browser
)
```

> Note: `allow_credentials=True` requires explicit origins — `["*"]` won't work with it.

---

## Rate Limiting

Add per-IP rate limiting to any endpoint with the `rate_limit` parameter:

```python
@kit.endpoint("/auth/login", rate_limit="5/minute")
class LoginEndpoint(Endpoint[LoginRequest, LoginResponse]):
    ...

@kit.endpoint("/api/search", method="GET", rate_limit="100/hour")
class SearchEndpoint(Endpoint[SearchRequest, SearchResponse]):
    ...
```

Supported periods: `second`, `minute`, `hour`, `day`.

Requests over the limit receive a `429 Too Many Requests` response. The limiter is keyed by IP address per endpoint. It uses an in-memory sliding window — suitable for single-process deployments. For multi-process deployments, use Redis-backed rate limiting at the load balancer level.

`TooManyRequestsError` can also be raised manually anywhere in your endpoint:

```python
from backendkit import TooManyRequestsError

raise TooManyRequestsError("Slow down")
```

---

## Middleware

```python
@kit.middleware
async def log_requests(request: Request, call_next):
    response = await call_next(request)
    print(f"{request.method} {request.url} → {response.status_code}")
    return response
```

---

## Lifecycle

```python
# Explicit startup/shutdown (e.g. in tests)
async with kit:
    result = await MyEndpoint.call(...)

# With your own lifespan
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    await db.connect()
    yield
    await db.disconnect()

kit = BackendKit(lifespan=lifespan)
```

---

## Health Check

A `/health` endpoint is registered automatically on every `BackendKit` instance.

```python
kit = BackendKit()
# GET /health → {"status": "ok"}
```

Register named checks with the `@kit.health_check` decorator. Each check is an async function that raises on failure and returns normally on success:

```python
@kit.health_check("database")
async def check_db():
    await db.execute("SELECT 1")

@kit.health_check("redis")
async def check_redis():
    await redis.ping()
```

If all checks pass, the response is `200 {"status": "ok", "checks": {"database": {"status": "ok"}, ...}}`.

If any check fails, the response is `503 {"status": "degraded", "checks": {"database": {"status": "error", "detail": "..."}, ...}}`.

Customize the health check path:

```python
kit = BackendKit(health_path="/ping")
```

---

## Logging

BackendKit configures logging automatically at startup. Use `get_logger` in your own code:

```python
from backendkit import get_logger

logger = get_logger(__name__)
logger.info("Processing order: %s", order_id)
```

Control log level via environment variable:

```
LOG_LEVEL=DEBUG
```

---

## OpenAPI Metadata

```python
@kit.endpoint(
    "/users",
    method="POST",
    tags=["Users"],
    summary="Create a user",
    description="Creates a new user account.",
    deprecated=False,
)
class CreateUserEndpoint(Endpoint[CreateUserRequest, CreateUserResponse]):
    ...
```

---

## Calling modes

| Mode | When to use |
|---|---|
| `local` (default) | In-process — full ASGI stack, no network. Tests and internal calls. |
| `remote` | Real HTTP — calls `base_url` over the network. |

```bash
# Switch all calls to remote via env var
BACKENDKIT_MODE=remote
BACKENDKIT_BASE_URL=https://api.example.com
```
