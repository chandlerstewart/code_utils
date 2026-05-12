"""Tests for Model base class and URL normalization."""

import pytest
from typing import Optional

from sqlmodel import Field

from dbkit import Model
from dbkit.database import _normalize_url


# --- URL normalization ---

def test_postgresql_url_normalized():
    assert _normalize_url("postgresql://user:pass@localhost/db") == "postgresql+asyncpg://user:pass@localhost/db"

def test_postgres_alias_normalized():
    assert _normalize_url("postgres://user:pass@localhost/db") == "postgresql+asyncpg://user:pass@localhost/db"

def test_sqlite_url_normalized():
    assert _normalize_url("sqlite:///mydb.db") == "sqlite+aiosqlite:///mydb.db"

def test_already_async_url_unchanged():
    assert _normalize_url("postgresql+asyncpg://user:pass@localhost/db") == "postgresql+asyncpg://user:pass@localhost/db"

def test_sqlite_aiosqlite_unchanged():
    assert _normalize_url("sqlite+aiosqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"

def test_memory_sqlite_normalized():
    assert _normalize_url("sqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"


# --- Model ---

def test_model_is_table():
    class Tag(Model, table=True):
        id: Optional[int] = Field(default=None, primary_key=True)
        name: str

    t = Tag(name="python")
    assert t.name == "python"

def test_model_field_defaults():
    class Category(Model, table=True):
        id: Optional[int] = Field(default=None, primary_key=True)
        label: str
        active: bool = True

    c = Category(label="tech")
    assert c.active is True
    assert c.id is None

def test_model_can_be_used_as_pydantic():
    class Product(Model, table=True):
        id: Optional[int] = Field(default=None, primary_key=True)
        name: str
        price: float

    p = Product.model_validate({"name": "Widget", "price": 9.99})
    assert p.name == "Widget"
    assert p.price == 9.99
