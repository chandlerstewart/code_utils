import pytest
from dbkit import Database


@pytest.fixture
async def db():
    """In-memory SQLite database for testing."""
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.startup(create_tables=True)
    yield database
    await database.shutdown()
