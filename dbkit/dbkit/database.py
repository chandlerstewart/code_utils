"""
Async database layer built on SQLModel + SQLAlchemy.

Usage:
    from dbkit import Database

    db = Database(url="postgresql://user:pass@localhost/mydb")

    async def startup():
        await db.startup()

    async def shutdown():
        await db.shutdown()

    async with db.session() as session:
        user = await db.get(User, user_id)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Sequence, Type, TypeVar

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel, select as sqlmodel_select

T = TypeVar("T", bound=SQLModel)


def _normalize_url(url: str) -> str:
    """
    Ensure the database URL uses an async driver.

    postgresql:// or postgres:// → postgresql+asyncpg://
    sqlite://                    → sqlite+aiosqlite://
    Already-correct URLs pass through unchanged.
    """
    if url.startswith("postgresql://") or url.startswith("postgres://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1).replace(
            "postgres://", "postgresql+asyncpg://", 1
        )
    if url.startswith("sqlite://") and not url.startswith("sqlite+"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return url


class Database:
    """
    Async database client with CRUD helpers.

    Parameters
    ----------
    url:
        Database URL. Sync driver prefixes (``postgresql://``, ``sqlite://``)
        are automatically rewritten to their async equivalents.
    echo:
        Pass ``True`` to log all SQL statements (useful during development).
    pool_size / max_overflow:
        SQLAlchemy connection pool settings. Ignored for SQLite.
    """

    def __init__(
        self,
        url: str,
        *,
        echo: bool = False,
        pool_size: int = 5,
        max_overflow: int = 10,
    ) -> None:
        self._raw_url = url
        self._url = _normalize_url(url)
        self._echo = echo
        self._pool_size = pool_size
        self._max_overflow = max_overflow
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def startup(self, *, create_tables: bool = False) -> None:
        """
        Connect to the database.

        Parameters
        ----------
        create_tables:
            If ``True``, run ``CREATE TABLE IF NOT EXISTS`` for every
            SQLModel table class. Handy for tests and simple dev setups.
            In production, use Alembic migrations instead.
        """
        kwargs: dict[str, Any] = {"echo": self._echo}
        if not self._url.startswith("sqlite"):
            kwargs["pool_size"] = self._pool_size
            kwargs["max_overflow"] = self._max_overflow

        self._engine = create_async_engine(self._url, **kwargs)
        self._session_factory = async_sessionmaker(
            self._engine, expire_on_commit=False
        )

        if create_tables:
            async with self._engine.begin() as conn:
                await conn.run_sync(SQLModel.metadata.create_all)

    async def shutdown(self) -> None:
        """Dispose the connection pool."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None

    async def drop_tables(self) -> None:
        """Drop all tables. Useful in tests."""
        if self._engine is None:
            raise RuntimeError("Database not started. Call startup() first.")
        async with self._engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.drop_all)

    async def create_tables(self) -> None:
        """Create all tables defined by SQLModel subclasses."""
        if self._engine is None:
            raise RuntimeError("Database not started. Call startup() first.")
        async with self._engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    # ------------------------------------------------------------------
    # Context manager — async with db: ...
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "Database":
        await self.startup()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.shutdown()

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Open a database session.

        Commits on clean exit, rolls back on exception.

        Example::

            async with db.session() as session:
                result = await session.execute(select(User))
        """
        if self._session_factory is None:
            raise RuntimeError("Database not started. Call startup() first.")
        async with self._session_factory() as sess:
            try:
                yield sess
                await sess.commit()
            except Exception:
                await sess.rollback()
                raise

    # ------------------------------------------------------------------
    # CRUD helpers
    # ------------------------------------------------------------------

    async def add(self, instance: T) -> T:
        """
        INSERT a row and refresh it from the database.

        Returns the instance with any DB-generated fields (e.g. ``id``) populated.
        """
        async with self.session() as sess:
            sess.add(instance)
            await sess.flush()
            await sess.refresh(instance)
            return instance

    async def get(self, model: Type[T], pk: Any) -> T | None:
        """
        SELECT a row by primary key.

        Returns ``None`` if not found.
        """
        async with self.session() as sess:
            return await sess.get(model, pk)

    async def get_or_raise(self, model: Type[T], pk: Any) -> T:
        """
        SELECT a row by primary key.

        Raises ``NotFoundError`` (from backendkit) if not found, or a plain
        ``LookupError`` if backendkit is not installed.
        """
        result = await self.get(model, pk)
        if result is None:
            try:
                from backendkit import NotFoundError
                raise NotFoundError(f"{model.__name__} not found")
            except ImportError:
                raise LookupError(f"{model.__name__} with pk={pk!r} not found")
        return result

    async def all(self, statement: Any) -> Sequence[Any]:
        """
        Execute a SELECT statement and return all results.

        Example::

            users = await db.all(select(User).where(User.active == True))
        """
        async with self.session() as sess:
            result = await sess.execute(statement)
            return result.scalars().all()

    async def first(self, statement: Any) -> Any | None:
        """
        Execute a SELECT statement and return the first result, or ``None``.
        """
        async with self.session() as sess:
            result = await sess.execute(statement)
            return result.scalars().first()

    async def delete(self, instance: T) -> None:
        """DELETE a row."""
        async with self.session() as sess:
            instance_in_session = await sess.merge(instance)
            await sess.delete(instance_in_session)

    async def update(self, instance: T, **fields: Any) -> T:
        """
        Update fields on an existing row and return the refreshed instance.

        Example::

            user = await db.update(user, name="Alice", email="alice@example.com")
        """
        for key, value in fields.items():
            setattr(instance, key, value)
        async with self.session() as sess:
            merged = await sess.merge(instance)
            await sess.flush()
            await sess.refresh(merged)
            return merged

    async def count(self, statement: Any) -> int:
        """
        Execute a SELECT COUNT statement.

        Example::

            from sqlalchemy import func, select
            n = await db.count(select(func.count()).select_from(User))
        """
        async with self.session() as sess:
            result = await sess.execute(statement)
            return result.scalar_one()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def url(self) -> str:
        """The normalized (async-driver) URL."""
        return self._url

    @property
    def engine(self) -> AsyncEngine:
        """The underlying SQLAlchemy async engine."""
        if self._engine is None:
            raise RuntimeError("Database not started. Call startup() first.")
        return self._engine
