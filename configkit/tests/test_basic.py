import os
import pytest
from pydantic import SecretStr, ValidationError
from pydantic_settings import SettingsConfigDict

from configkit import BaseConfig


class AppConfig(BaseConfig):
    app_name: str = "myapp"
    debug: bool = False
    port: int = 8000


class RequiredConfig(BaseConfig):
    database_url: str


# --- load() / singleton ---

def test_load_returns_instance():
    AppConfig.reset()
    cfg = AppConfig.load(env_files=[])
    assert isinstance(cfg, AppConfig)


def test_load_singleton():
    AppConfig.reset()
    a = AppConfig.load(env_files=[])
    b = AppConfig.load(env_files=[])
    assert a is b


def test_load_reload_creates_new():
    AppConfig.reset()
    a = AppConfig.load(env_files=[])
    b = AppConfig.load(env_files=[], reload=True)
    assert a is not b


def test_reset_clears_cache():
    AppConfig.reset()
    a = AppConfig.load(env_files=[])
    AppConfig.reset()
    b = AppConfig.load(env_files=[])
    assert a is not b


# --- defaults ---

def test_defaults_applied():
    AppConfig.reset()
    cfg = AppConfig.load(env_files=[])
    assert cfg.app_name == "myapp"
    assert cfg.debug is False
    assert cfg.port == 8000


# --- env var overrides ---

def test_env_var_overrides_default():
    AppConfig.reset()
    os.environ["APP_NAME"] = "overridden"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.app_name == "overridden"
    finally:
        del os.environ["APP_NAME"]
        AppConfig.reset()


def test_bool_env_var_parsing():
    AppConfig.reset()
    os.environ["DEBUG"] = "true"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.debug is True
    finally:
        del os.environ["DEBUG"]
        AppConfig.reset()


def test_int_env_var_parsing():
    AppConfig.reset()
    os.environ["PORT"] = "9000"
    try:
        cfg = AppConfig.load(env_files=[], reload=True)
        assert cfg.port == 9000
    finally:
        del os.environ["PORT"]
        AppConfig.reset()


# --- from_env() ---

def test_from_env_basic():
    cfg = AppConfig.from_env(app_name="test-app", port=1234)
    assert cfg.app_name == "test-app"
    assert cfg.port == 1234


def test_from_env_does_not_cache():
    AppConfig.reset()
    AppConfig.from_env(app_name="temp")
    assert AppConfig._instance is None


def test_from_env_does_not_pollute_env():
    AppConfig.from_env(app_name="ephemeral")
    assert "APP_NAME" not in os.environ


# --- required fields ---

def test_missing_required_field_raises():
    RequiredConfig.reset()
    with pytest.raises((ValidationError, Exception)):
        RequiredConfig.load(env_files=[])


def test_required_field_from_env():
    RequiredConfig.reset()
    os.environ["DATABASE_URL"] = "postgresql://localhost/test"
    try:
        cfg = RequiredConfig.load(env_files=[], reload=True)
        assert cfg.database_url == "postgresql://localhost/test"
    finally:
        del os.environ["DATABASE_URL"]
        RequiredConfig.reset()
