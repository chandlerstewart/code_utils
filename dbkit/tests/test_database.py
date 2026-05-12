"""Tests for Database CRUD operations and session management."""

import pytest
from typing import Optional

from sqlmodel import Field, select

from dbkit import Database, Model


# --- Shared test model ---
# table=True registers the class with SQLModel.metadata globally, so we use
# a single definition here and import it in other test modules if needed.

class Item(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    quantity: int = 0


# --- Startup / shutdown ---

async def test_startup_creates_engine():
    db = Database("sqlite+aiosqlite:///:memory:")
    await db.startup(create_tables=True)
    assert db.engine is not None
    await db.shutdown()


async def test_shutdown_clears_engine():
    db = Database("sqlite+aiosqlite:///:memory:")
    await db.startup()
    await db.shutdown()
    with pytest.raises(RuntimeError, match="not started"):
        _ = db.engine


async def test_async_context_manager():
    async with Database("sqlite+aiosqlite:///:memory:") as db:
        await db.create_tables()
        assert db.engine is not None


async def test_url_property_normalized():
    db = Database("sqlite:///:memory:")
    assert db.url == "sqlite+aiosqlite:///:memory:"


# --- add ---

async def test_add_returns_instance_with_id(db):
    item = await db.add(Item(name="apple", quantity=5))
    assert item.id is not None
    assert item.name == "apple"


async def test_add_multiple_rows(db):
    a = await db.add(Item(name="banana"))
    b = await db.add(Item(name="cherry"))
    assert a.id != b.id


# --- get ---

async def test_get_returns_row(db):
    created = await db.add(Item(name="date"))
    fetched = await db.get(Item, created.id)
    assert fetched is not None
    assert fetched.name == "date"


async def test_get_missing_returns_none(db):
    result = await db.get(Item, 99999)
    assert result is None


# --- get_or_raise ---

async def test_get_or_raise_returns_row(db):
    created = await db.add(Item(name="elderberry"))
    fetched = await db.get_or_raise(Item, created.id)
    assert fetched.name == "elderberry"


async def test_get_or_raise_missing_raises(db):
    # Raises NotFoundError if backendkit is installed, LookupError otherwise.
    try:
        from backendkit import NotFoundError
        exc = NotFoundError
    except ImportError:
        exc = LookupError

    with pytest.raises(exc):
        await db.get_or_raise(Item, 99999)


# --- all ---

async def test_all_returns_matching_rows(db):
    await db.add(Item(name="fig", quantity=1))
    await db.add(Item(name="grape", quantity=2))
    await db.add(Item(name="honeydew", quantity=1))

    rows = await db.all(select(Item).where(Item.quantity == 1))
    names = {r.name for r in rows}
    assert "fig" in names
    assert "honeydew" in names
    assert "grape" not in names


async def test_all_returns_empty_list(db):
    rows = await db.all(select(Item).where(Item.name == "nonexistent"))
    assert list(rows) == []


# --- first ---

async def test_first_returns_one_row(db):
    await db.add(Item(name="kiwi"))
    await db.add(Item(name="lemon"))
    row = await db.first(select(Item).order_by(Item.name))
    assert row is not None


async def test_first_returns_none_when_empty(db):
    row = await db.first(select(Item).where(Item.name == "nobody"))
    assert row is None


# --- delete ---

async def test_delete_removes_row(db):
    item = await db.add(Item(name="mango"))
    await db.delete(item)
    result = await db.get(Item, item.id)
    assert result is None


# --- update ---

async def test_update_changes_fields(db):
    item = await db.add(Item(name="nectarine", quantity=3))
    updated = await db.update(item, quantity=10)
    assert updated.quantity == 10
    # Verify persisted
    fetched = await db.get(Item, item.id)
    assert fetched.quantity == 10


async def test_update_multiple_fields(db):
    item = await db.add(Item(name="orange"))
    updated = await db.update(item, name="tangerine", quantity=7)
    assert updated.name == "tangerine"
    assert updated.quantity == 7


# --- count ---

async def test_count_rows(db):
    from sqlalchemy import func

    await db.add(Item(name="papaya"))
    await db.add(Item(name="quince"))

    n = await db.count(select(func.count()).select_from(Item))
    assert n >= 2


# --- raw session ---

async def test_raw_session_executes_query(db):
    await db.add(Item(name="raspberry"))
    async with db.session() as sess:
        result = await sess.execute(select(Item).where(Item.name == "raspberry"))
        row = result.scalars().first()
    assert row is not None
    assert row.name == "raspberry"


async def test_session_rollback_on_error(db):
    """A session that raises should roll back without corrupting the DB."""
    item = await db.add(Item(name="strawberry"))

    try:
        async with db.session() as sess:
            instance = await sess.get(Item, item.id)
            instance.name = "should-not-persist"
            raise ValueError("deliberate error")
    except ValueError:
        pass

    # Name should still be original
    fetched = await db.get(Item, item.id)
    assert fetched.name == "strawberry"


# --- not started ---

async def test_session_without_startup_raises():
    db = Database("sqlite+aiosqlite:///:memory:")
    with pytest.raises(RuntimeError, match="not started"):
        async with db.session():
            pass
