from __future__ import annotations

import asyncio
import functools
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Callable


@dataclass
class TaskMeta:
    func: Callable
    timeout: int          # seconds
    retries: int
    retry_delay: int      # seconds between retries


class TaskKit:
    """
    Async task queue backed by ARQ and Redis.

    Usage:
        # Define once (e.g. myapp/tasks.py)
        tasks = TaskKit(redis_url="redis://localhost:6379")

        @tasks.task
        async def send_email(ctx, *, to: str, subject: str, body: str):
            ...

        @tasks.task(timeout=120, retries=3)
        async def generate_report(ctx, *, report_id: str):
            ...

        # Expose worker settings for arq CLI
        WorkerSettings = tasks.worker_settings()

        # Enqueue from anywhere (e.g. a backendkit endpoint)
        await tasks.enqueue(send_email, to="user@example.com", subject="Hi", body="...")

        # Deferred
        from datetime import timedelta
        await tasks.enqueue(send_email, ..., _defer_by=timedelta(minutes=5))

    Running the worker:
        arq myapp.tasks.WorkerSettings
    """

    def __init__(self, redis_url: str = "redis://localhost:6379") -> None:
        self._redis_url = redis_url
        self._tasks: dict[str, TaskMeta] = {}
        self._pool = None

    # --- Registration ---

    def task(
        self,
        func: Callable | None = None,
        *,
        timeout: int = 300,
        retries: int = 0,
        retry_delay: int = 1,
    ) -> Callable:
        """
        Decorator to register an async task function.

        @tasks.task
        async def my_task(ctx, *, arg1, arg2):
            ...

        @tasks.task(timeout=120, retries=3, retry_delay=5)
        async def slow_task(ctx, *, arg):
            ...
        """
        def decorator(f: Callable) -> Callable:
            self._tasks[f.__name__] = TaskMeta(
                func=f,
                timeout=timeout,
                retries=retries,
                retry_delay=retry_delay,
            )
            return f

        if func is not None:
            # Called as @tasks.task (no parentheses)
            return decorator(func)
        # Called as @tasks.task(...) with arguments
        return decorator

    # --- Connection pool ---

    async def startup(self) -> None:
        """Open the Redis connection pool. Called automatically on first enqueue if not done manually."""
        if self._pool is not None:
            return
        from arq import create_pool
        from arq.connections import RedisSettings
        self._pool = await create_pool(RedisSettings.from_dsn(self._redis_url))

    async def shutdown(self) -> None:
        """Close the Redis connection pool."""
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None

    async def __aenter__(self) -> "TaskKit":
        await self.startup()
        return self

    async def __aexit__(self, *_) -> None:
        await self.shutdown()

    async def _get_pool(self):
        if self._pool is None:
            await self.startup()
        return self._pool

    # --- Enqueueing ---

    async def enqueue(
        self,
        task_func: Callable,
        *,
        _defer_by: timedelta | None = None,
        _job_id: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """
        Enqueue a task for background execution.

        Args:
            task_func: The task function to enqueue (must be registered with @tasks.task).
            _defer_by: Optional delay before the job runs.
            _job_id: Optional explicit job ID (useful for deduplication).
            **kwargs: Arguments forwarded to the task function.

        Returns:
            arq Job object (or None if the job was deduplicated).
        """
        if task_func.__name__ not in self._tasks:
            raise ValueError(
                f"{task_func.__name__!r} is not a registered task. "
                "Decorate it with @tasks.task first."
            )
        pool = await self._get_pool()
        enqueue_kwargs: dict[str, Any] = {}
        if _defer_by is not None:
            enqueue_kwargs["_defer_by"] = _defer_by
        if _job_id is not None:
            enqueue_kwargs["_job_id"] = _job_id
        return await pool.enqueue_job(task_func.__name__, **kwargs, **enqueue_kwargs)

    # --- Worker settings ---

    def worker_settings(
        self,
        *,
        on_startup: Callable | None = None,
        on_shutdown: Callable | None = None,
        max_jobs: int = 10,
        job_timeout: int = 300,
        keep_result: int = 3600,
        queue_name: str = "arq:queue",
    ) -> type:
        """
        Generate an ARQ WorkerSettings class for use with the arq CLI.

        Typical usage at the bottom of your tasks module:
            WorkerSettings = tasks.worker_settings()

        Then start the worker with:
            arq myapp.tasks.WorkerSettings

        Args:
            on_startup: Async function called when worker starts. Receives ctx dict.
            on_shutdown: Async function called when worker shuts down. Receives ctx dict.
            max_jobs: Maximum concurrent jobs.
            job_timeout: Default job timeout in seconds.
            keep_result: How long to keep job results in Redis (seconds).
            queue_name: Redis queue name.
        """
        from arq.connections import RedisSettings

        functions = [meta.func for meta in self._tasks.values()]
        redis_settings = RedisSettings.from_dsn(self._redis_url)

        attrs: dict[str, Any] = {
            "functions": functions,
            "redis_settings": redis_settings,
            "max_jobs": max_jobs,
            "job_timeout": job_timeout,
            "keep_result": keep_result,
            "queue_name": queue_name,
        }
        if on_startup is not None:
            attrs["on_startup"] = on_startup
        if on_shutdown is not None:
            attrs["on_shutdown"] = on_shutdown

        return type("WorkerSettings", (), attrs)
