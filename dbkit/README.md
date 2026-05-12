# dbkit

Async database layer for Python backends — SQLModel models, simple CRUD helpers, and painless Alembic migrations.

## Installation

```bash
# PostgreSQL
pip install -e ".[postgres]"

# SQLite (tests / local dev)
pip install -e ".[sqlite]"

# Both
pip install -e ".[all]"
```

## Quick Start

```python
from typing import Optional
from sqlmodel import Field
from dbkit import Database, Model

# Define a model — it's both a Pydantic model and a DB table
class User(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str
    name: str

# Connect
db = Database(url="postgresql://user:pass@localhost/mydb")
await db.startup()

# Insert
user = await db.add(User(email="alice@example.com", name="Alice"))
print(user.id)  # DB-generated PK

# Fetch by PK
user = await db.get(User, 1)

# Update
user = await db.update(user, name="Alice Smith")

# Delete
await db.delete(user)

# Shutdown
await db.shutdown()
```

## Running the server

```python
# With backendkit lifecycle
kit = BackendKit(lifespan=lifespan)

@asynccontextmanager
async def lifespan(app):
    await db.startup()
    yield
    await db.shutdown()
```

Or use the context manager form in tests:

```python
async with Database("sqlite+aiosqlite:///:memory:") as db:
    await db.create_tables()
    ...
```

---

## Models

Define models by subclassing `Model` with `table=True`. `Model` is a re-export of `SQLModel` — use `Field`, `Relationship`, etc. directly from `sqlmodel`.

```python
from typing import Optional
from sqlmodel import Field, Relationship
from dbkit import Model

class Team(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str

class Player(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    team_id: Optional[int] = Field(default=None, foreign_key="team.id")
```

Because `Model` is a Pydantic model too, you get validation, serialization, and `model_validate()` for free.

---

## Database URLs

Pass any standard database URL — sync driver prefixes are automatically rewritten to async equivalents:

| You write | Used internally |
|---|---|
| `postgresql://...` | `postgresql+asyncpg://...` |
| `postgres://...` | `postgresql+asyncpg://...` |
| `sqlite:///...` | `sqlite+aiosqlite://...` |
| `postgresql+asyncpg://...` | unchanged |

```python
db = Database("postgresql://user:pass@localhost/mydb")
db = Database("sqlite:///local.db")
db = Database("sqlite:///:memory:")  # for tests
```

---

## CRUD helpers

### `add(instance)` — INSERT

```python
user = await db.add(User(email="alice@example.com", name="Alice"))
print(user.id)  # populated after insert
```

### `get(Model, pk)` — SELECT by primary key

Returns `None` if not found.

```python
user = await db.get(User, 42)
```

### `get_or_raise(Model, pk)` — SELECT or raise

Raises `NotFoundError` (from backendkit) if backendkit is installed, otherwise `LookupError`.

```python
user = await db.get_or_raise(User, 42)  # raises if missing
```

### `all(statement)` — SELECT many

```python
from sqlmodel import select

users = await db.all(select(User).where(User.active == True))
```

### `first(statement)` — SELECT one or None

```python
user = await db.first(select(User).where(User.email == "alice@example.com"))
```

### `update(instance, **fields)` — UPDATE

```python
user = await db.update(user, name="Alice Smith", email="alice.smith@example.com")
```

### `delete(instance)` — DELETE

```python
await db.delete(user)
```

### `count(statement)` — SELECT COUNT

```python
from sqlalchemy import func, select

n = await db.count(select(func.count()).select_from(User))
```

---

## Raw sessions

For queries that don't fit the helpers, use a session directly:

```python
from sqlmodel import select

async with db.session() as session:
    result = await session.execute(
        select(User).where(User.team_id == 5).order_by(User.name)
    )
    users = result.scalars().all()
```

The session commits on clean exit and rolls back on any exception.

---

## Creating tables

For development and tests — creates all `table=True` models:

```python
await db.startup(create_tables=True)
# or after startup:
await db.create_tables()
```

For production, use Alembic migrations (see below).

---

## Migrations (Alembic)

### Setup

```python
from dbkit.migrations import init_migrations

init_migrations(".", url="postgresql+asyncpg://user:pass@localhost/mydb")
```

This creates:

```
alembic.ini
migrations/
  env.py          # async-compatible, wired to SQLModel.metadata
  script.py.mako
  versions/
```

### Workflow

1. Edit `migrations/env.py` to import your models (so Alembic can see them):

```python
# migrations/env.py
from myapp.models import User, Post  # noqa: F401
```

2. Generate a migration:

```bash
alembic revision --autogenerate -m "initial"
```

3. Apply it:

```bash
alembic upgrade head
```

---

## Integration with backendkit

```python
from contextlib import asynccontextmanager
from backendkit import BackendKit
from dbkit import Database, Model
from sqlmodel import Field, select
from typing import Optional

db = Database(url="postgresql://user:pass@localhost/mydb")

@asynccontextmanager
async def lifespan(app):
    await db.startup()
    yield
    await db.shutdown()

kit = BackendKit(lifespan=lifespan)

class User(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str
    name: str

class GetUserRequest(BaseModel):
    user_id: int

class GetUserResponse(BaseModel):
    id: int
    email: str
    name: str

@kit.endpoint("/users/{user_id}", method="GET")
class GetUserEndpoint(Endpoint[GetUserRequest, GetUserResponse]):
    async def handle(self, request: GetUserRequest) -> GetUserResponse:
        user = await db.get_or_raise(User, request.user_id)
        return GetUserResponse(id=user.id, email=user.email, name=user.name)
```

---

## Testing

Use an in-memory SQLite database — no real DB required:

```python
import pytest
from dbkit import Database

@pytest.fixture
async def db():
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.startup(create_tables=True)
    yield database
    await database.shutdown()

async def test_create_user(db):
    user = await db.add(User(email="test@example.com", name="Test"))
    assert user.id is not None
```
