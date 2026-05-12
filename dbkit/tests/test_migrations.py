"""Tests for migration scaffolding generation."""

import pytest
from pathlib import Path

from dbkit.migrations import init_migrations


def test_init_creates_alembic_ini(tmp_path):
    init_migrations(tmp_path)
    assert (tmp_path / "alembic.ini").exists()


def test_init_creates_migrations_dir(tmp_path):
    init_migrations(tmp_path)
    assert (tmp_path / "migrations").is_dir()


def test_init_creates_versions_dir(tmp_path):
    init_migrations(tmp_path)
    assert (tmp_path / "migrations" / "versions").is_dir()


def test_init_creates_env_py(tmp_path):
    init_migrations(tmp_path)
    env = (tmp_path / "migrations" / "env.py").read_text()
    assert "run_migrations_online" in env
    assert "SQLModel.metadata" in env


def test_init_creates_script_mako(tmp_path):
    init_migrations(tmp_path)
    assert (tmp_path / "migrations" / "script.py.mako").exists()


def test_init_with_url_writes_url(tmp_path):
    init_migrations(tmp_path, url="postgresql+asyncpg://user:pass@localhost/db")
    ini = (tmp_path / "alembic.ini").read_text()
    assert "postgresql+asyncpg://user:pass@localhost/db" in ini


def test_init_raises_if_already_exists(tmp_path):
    init_migrations(tmp_path)
    with pytest.raises(FileExistsError):
        init_migrations(tmp_path)
