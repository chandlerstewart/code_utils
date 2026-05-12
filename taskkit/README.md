# taskkit

Async background task queue for Python backends — define tasks with a decorator, enqueue from anywhere, run workers with a single command. Backed by ARQ and Redis.

## Installation

```bash
pip install -e .
```

Requires a running Redis instance. For local development, `docker compose up` from a deploykit-generated project includes Redis automatically.

---

## Quick Start

```python
# myapp/tasks.py

from taskkit import TaskKit

tasks = TaskKit(redis_url="redis://localhost:6379")


@tasks.task
async def send_welcome_email(ctx, *, user_id: str, email: str):
    # runs in the worker process
    await email_client.send(to=email, subject="Welcome!")


@tasks.task(timeout=120, retries=3, retry_delay=10)
async def generate_report(ctx, *, report_id: str):
    await report_service.build(report_id)


# Expose worker settings for arq
WorkerSettings = tasks.worker_settings()
```

**Enqueue from a backendkit endpoint:**

```python
from myapp.tasks import tasks, send_welcome_email

@kit.endpoint("/users")
class CreateUserEndpoint(Endpoint[CreateUserRequest, CreateUserResponse]):
    async def handle(self, request: CreateUserRequest) -> CreateUserResponse:
        user = await db.create_user(request)
        await tasks.enqueue(send_welcome_email, user_id=str(user.id), email=user.email)
        return CreateUserResponse(id=user.id)
```

**Start the worker (separate process):**

```bash
arq myapp.tasks.WorkerSettings
```

---

## Defining tasks

Task functions take `ctx` as the first argument (the ARQ job context), followed by keyword arguments.

```python
@tasks.task
async def my_task(ctx, *, arg1: str, arg2: int):
    ...
```

With options:

```python
@tasks.task(timeout=120, retries=3, retry_delay=5)
async def retry_task(ctx, *, payload: dict):
    ...
```

| Option | Default | Description |
|---|---|---|
| `timeout` | `300` | Max seconds the task can run before being cancelled. |
| `retries` | `0` | Number of times to retry on failure. |
| `retry_delay` | `1` | Seconds between retries. |

The `ctx` dict is populated by ARQ and can hold shared resources set up in `on_startup`:

```python
async def startup(ctx):
    ctx["db"] = await create_db_pool()

async def shutdown(ctx):
    await ctx["db"].close()

WorkerSettings = tasks.worker_settings(on_startup=startup, on_shutdown=shutdown)
```

Then in your task:

```python
@tasks.task
async def create_user(ctx, *, email: str):
    db = ctx["db"]
    await db.execute("INSERT INTO users ...")
```

---

## Enqueueing tasks

```python
# Basic
await tasks.enqueue(send_email, to="user@example.com", subject="Hi")

# Deferred — runs after a delay
from datetime import timedelta
await tasks.enqueue(send_email, to="...", _defer_by=timedelta(minutes=30))

# Deduplicated — if a job with this ID already exists, it's skipped
await tasks.enqueue(sync_user, user_id="u123", _job_id="sync-u123")
```

`tasks.enqueue()` opens a Redis connection automatically on the first call. For better performance, call `await tasks.startup()` when your app starts (e.g. in backendkit's lifespan):

```python
from contextlib import asynccontextmanager
from myapp.tasks import tasks

@asynccontextmanager
async def lifespan(app):
    await tasks.startup()
    yield
    await tasks.shutdown()

kit = BackendKit(lifespan=lifespan)
```

---

## Worker settings

```python
WorkerSettings = tasks.worker_settings(
    on_startup=startup,       # async func called when worker starts
    on_shutdown=shutdown,     # async func called when worker stops
    max_jobs=10,              # max concurrent jobs (default: 10)
    job_timeout=300,          # default job timeout in seconds (default: 300)
    keep_result=3600,         # seconds to keep results in Redis (default: 3600)
    queue_name="arq:queue",   # Redis queue key (default: "arq:queue")
)
```

This generates an ARQ-compatible `WorkerSettings` class. Pass it to the arq CLI:

```bash
arq myapp.tasks.WorkerSettings
```

---

## Running on Railway

The worker runs as a separate service alongside your API. Add it to your `docker-compose.yml`:

```yaml
services:
  api:
    build: .
    command: uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
    env_file: [.env]

  worker:
    build: .
    command: arq myapp.tasks.WorkerSettings
    env_file: [.env]
    depends_on: [redis]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
```

On Railway, add a second service pointing to the same repo with the start command set to `arq myapp.tasks.WorkerSettings`.

---

## Testing tasks

Task functions are plain async functions. Test them directly without Redis:

```python
async def test_send_email():
    ctx = {}  # empty context is fine for unit tests
    # call the function directly
    await send_welcome_email(ctx, user_id="u1", email="test@example.com")
    # assert your side effects
```

To test enqueue behaviour, mock the pool:

```python
from unittest.mock import AsyncMock

async def test_enqueue_called(monkeypatch):
    mock_pool = AsyncMock()
    tasks._pool = mock_pool

    await tasks.enqueue(send_welcome_email, user_id="u1", email="test@example.com")

    mock_pool.enqueue_job.assert_called_once_with(
        "send_welcome_email", user_id="u1", email="test@example.com"
    )
```
