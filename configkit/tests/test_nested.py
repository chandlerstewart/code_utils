import os
import pytest
from pydantic_settings import SettingsConfigDict

from configkit import BaseConfig


class DatabaseConfig(BaseConfig):
    url: str = "sqlite:///default.db"
    pool_size: int = 5
    echo: bool = False


class CacheConfig(BaseConfig):
    host: str = "localhost"
    port: int = 6379


class AppConfig(BaseConfig):
    app_name: str = "myapp"
    db: DatabaseConfig = DatabaseConfig(_env_file=None)
    cache: CacheConfig = CacheConfig(_env_file=None)


# --- nested access ---

def test_nested_access():
    AppConfig.reset()
    cfg = AppConfig.load(env_files=[])
    assert cfg.db.url == "sqlite:///default.db"
    assert cfg.db.pool_size == 5
    assert cfg.cache.host == "localhost"
    assert cfg.cache.port == 6379


def test_nested_env_via_double_underscore():
    AppConfig.reset()
    os.environ["DB__URL"] = "postgresql://localhost/mydb"
    os.environ["DB__POOL_SIZE"] = "10"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.db.url == "postgresql://localhost/mydb"
        assert cfg.db.pool_size == 10
    finally:
        del os.environ["DB__URL"]
        del os.environ["DB__POOL_SIZE"]
        AppConfig.reset()


def test_nested_cache_env():
    AppConfig.reset()
    os.environ["CACHE__HOST"] = "redis.internal"
    os.environ["CACHE__PORT"] = "6380"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.cache.host == "redis.internal"
        assert cfg.cache.port == 6380
    finally:
        del os.environ["CACHE__HOST"]
        del os.environ["CACHE__PORT"]
        AppConfig.reset()


def test_flat_field_unaffected_by_nested_env():
    AppConfig.reset()
    os.environ["DB__URL"] = "postgresql://localhost/x"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.app_name == "myapp"  # flat field unchanged
    finally:
        del os.environ["DB__URL"]
        AppConfig.reset()
