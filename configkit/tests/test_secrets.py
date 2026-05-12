import os
import pytest
from pydantic import SecretStr

from configkit import BaseConfig


class SecretConfig(BaseConfig):
    api_key: SecretStr
    database_password: SecretStr
    public_name: str = "myapp"


class OptionalSecretConfig(BaseConfig):
    token: SecretStr | None = None
    name: str = "app"


# --- SecretStr basics ---

def test_secret_str_not_exposed_in_repr():
    os.environ["API_KEY"] = "super-secret"
    os.environ["DATABASE_PASSWORD"] = "db-pass"
    try:
        cfg = SecretConfig.from_env()
        assert "super-secret" not in repr(cfg)
        assert "super-secret" not in str(cfg)
    finally:
        del os.environ["API_KEY"]
        del os.environ["DATABASE_PASSWORD"]


def test_secret_str_get_secret_value():
    os.environ["API_KEY"] = "my-api-key"
    os.environ["DATABASE_PASSWORD"] = "my-db-pass"
    try:
        cfg = SecretConfig.from_env()
        assert cfg.api_key.get_secret_value() == "my-api-key"
        assert cfg.database_password.get_secret_value() == "my-db-pass"
    finally:
        del os.environ["API_KEY"]
        del os.environ["DATABASE_PASSWORD"]


def test_secret_from_env_file(tmp_path):
    SecretConfig.reset()
    env_file = tmp_path / ".env"
    env_file.write_text("API_KEY=file-key\nDATABASE_PASSWORD=file-pass\n")
    cfg = SecretConfig.load(env_files=[env_file], reload=True)
    assert cfg.api_key.get_secret_value() == "file-key"
    SecretConfig.reset()


def test_optional_secret_none_by_default():
    OptionalSecretConfig.reset()
    cfg = OptionalSecretConfig.load(env_files=[])
    assert cfg.token is None
    OptionalSecretConfig.reset()


def test_optional_secret_set_via_env():
    OptionalSecretConfig.reset()
    os.environ["TOKEN"] = "bearer-xyz"
    try:
        cfg = OptionalSecretConfig.load(env_files=[], reload=True)
        assert cfg.token is not None
        assert cfg.token.get_secret_value() == "bearer-xyz"
    finally:
        del os.environ["TOKEN"]
        OptionalSecretConfig.reset()


def test_secret_does_not_appear_in_model_dump():
    os.environ["API_KEY"] = "hidden"
    os.environ["DATABASE_PASSWORD"] = "also-hidden"
    try:
        cfg = SecretConfig.from_env()
        dumped = cfg.model_dump()
        # model_dump() returns SecretStr objects, not raw strings
        assert dumped["api_key"].get_secret_value() == "hidden"
        assert "hidden" not in str(dumped)
    finally:
        del os.environ["API_KEY"]
        del os.environ["DATABASE_PASSWORD"]
