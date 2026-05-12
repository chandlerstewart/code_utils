import pytest
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from taskkit import TaskKit


# --- task registration ---

def test_task_decorator_registers_function():
    tasks = TaskKit()

    @tasks.task
    async def my_task(ctx, *, x: int):
        return x

    assert "my_task" in tasks._tasks


def test_task_decorator_with_parens_registers_function():
    tasks = TaskKit()

    @tasks.task(timeout=60, retries=2)
    async def my_task(ctx, *, x: int):
        return x

    assert "my_task" in tasks._tasks


def test_task_stores_default_metadata():
    tasks = TaskKit()

    @tasks.task
    async def my_task(ctx):
        pass

    meta = tasks._tasks["my_task"]
    assert meta.timeout == 300
    assert meta.retries == 0
    assert meta.retry_delay == 1


def test_task_stores_custom_metadata():
    tasks = TaskKit()

    @tasks.task(timeout=120, retries=3, retry_delay=5)
    async def my_task(ctx):
        pass

    meta = tasks._tasks["my_task"]
    assert meta.timeout == 120
    assert meta.retries == 3
    assert meta.retry_delay == 5


def test_task_stores_function_reference():
    tasks = TaskKit()

    async def my_task(ctx):
        pass

    tasks.task(my_task)
    assert tasks._tasks["my_task"].func is my_task


def test_multiple_tasks_registered():
    tasks = TaskKit()

    @tasks.task
    async def task_a(ctx):
        pass

    @tasks.task
    async def task_b(ctx):
        pass

    assert "task_a" in tasks._tasks
    assert "task_b" in tasks._tasks
    assert len(tasks._tasks) == 2


def test_decorator_returns_original_function():
    tasks = TaskKit()

    @tasks.task
    async def my_task(ctx, *, value: int):
        return value

    # function should be unchanged — still callable
    assert callable(my_task)
    assert my_task.__name__ == "my_task"


# --- enqueue ---

async def test_enqueue_calls_pool(monkeypatch):
    tasks = TaskKit()
    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(return_value=MagicMock())
    tasks._pool = mock_pool

    @tasks.task
    async def send_email(ctx, *, to: str):
        pass

    await tasks.enqueue(send_email, to="user@example.com")
    mock_pool.enqueue_job.assert_called_once_with("send_email", to="user@example.com")


async def test_enqueue_passes_kwargs(monkeypatch):
    tasks = TaskKit()
    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(return_value=MagicMock())
    tasks._pool = mock_pool

    @tasks.task
    async def process(ctx, *, a: int, b: str):
        pass

    await tasks.enqueue(process, a=1, b="hello")
    mock_pool.enqueue_job.assert_called_once_with("process", a=1, b="hello")


async def test_enqueue_with_defer_by(monkeypatch):
    tasks = TaskKit()
    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(return_value=MagicMock())
    tasks._pool = mock_pool

    @tasks.task
    async def delayed_task(ctx):
        pass

    delay = timedelta(minutes=5)
    await tasks.enqueue(delayed_task, _defer_by=delay)
    mock_pool.enqueue_job.assert_called_once_with("delayed_task", _defer_by=delay)


async def test_enqueue_with_job_id(monkeypatch):
    tasks = TaskKit()
    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(return_value=MagicMock())
    tasks._pool = mock_pool

    @tasks.task
    async def idempotent_task(ctx, *, user_id: str):
        pass

    await tasks.enqueue(idempotent_task, user_id="u1", _job_id="job-u1")
    mock_pool.enqueue_job.assert_called_once_with(
        "idempotent_task", user_id="u1", _job_id="job-u1"
    )


async def test_enqueue_unregistered_task_raises():
    tasks = TaskKit()

    async def not_registered(ctx):
        pass

    with pytest.raises(ValueError, match="not a registered task"):
        await tasks.enqueue(not_registered)


# --- worker settings ---

def test_worker_settings_has_functions():
    tasks = TaskKit()

    @tasks.task
    async def task_a(ctx):
        pass

    @tasks.task
    async def task_b(ctx):
        pass

    Settings = tasks.worker_settings()
    assert task_a in Settings.functions
    assert task_b in Settings.functions


def test_worker_settings_default_max_jobs():
    tasks = TaskKit()
    Settings = tasks.worker_settings()
    assert Settings.max_jobs == 10


def test_worker_settings_custom_max_jobs():
    tasks = TaskKit()
    Settings = tasks.worker_settings(max_jobs=25)
    assert Settings.max_jobs == 25


def test_worker_settings_default_job_timeout():
    tasks = TaskKit()
    Settings = tasks.worker_settings()
    assert Settings.job_timeout == 300


def test_worker_settings_custom_job_timeout():
    tasks = TaskKit()
    Settings = tasks.worker_settings(job_timeout=600)
    assert Settings.job_timeout == 600


def test_worker_settings_keep_result():
    tasks = TaskKit()
    Settings = tasks.worker_settings(keep_result=7200)
    assert Settings.keep_result == 7200


def test_worker_settings_with_startup_shutdown():
    tasks = TaskKit()

    async def startup(ctx):
        ctx["db"] = "connected"

    async def shutdown(ctx):
        pass

    Settings = tasks.worker_settings(on_startup=startup, on_shutdown=shutdown)
    assert Settings.on_startup is startup
    assert Settings.on_shutdown is shutdown


def test_worker_settings_no_startup_by_default():
    tasks = TaskKit()
    Settings = tasks.worker_settings()
    assert not hasattr(Settings, "on_startup")
    assert not hasattr(Settings, "on_shutdown")


def test_worker_settings_redis_settings():
    tasks = TaskKit(redis_url="redis://myhost:6380/1")
    Settings = tasks.worker_settings()
    assert Settings.redis_settings.host == "myhost"
    assert Settings.redis_settings.port == 6380


def test_worker_settings_custom_queue_name():
    tasks = TaskKit()
    Settings = tasks.worker_settings(queue_name="myapp:jobs")
    assert Settings.queue_name == "myapp:jobs"


# --- task functions execute correctly ---

async def test_task_function_executes():
    tasks = TaskKit()
    results = []

    @tasks.task
    async def collect(ctx, *, value: int):
        results.append(value)

    # Task functions are just async functions — call them directly
    await collect({}, value=42)
    assert results == [42]


async def test_task_function_with_ctx():
    tasks = TaskKit()

    @tasks.task
    async def use_ctx(ctx, *, key: str):
        return ctx.get(key)

    result = await use_ctx({"db": "connected"}, key="db")
    assert result == "connected"


# --- lifecycle ---

async def test_shutdown_when_not_started():
    tasks = TaskKit()
    # Should not raise
    await tasks.shutdown()


async def test_context_manager_startup_shutdown():
    tasks = TaskKit()

    mock_pool = AsyncMock()
    mock_pool.aclose = AsyncMock()

    with patch("arq.create_pool", return_value=mock_pool):
        with patch("arq.connections.RedisSettings.from_dsn"):
            async with tasks:
                assert tasks._pool is mock_pool

    mock_pool.aclose.assert_called_once()
    assert tasks._pool is None
