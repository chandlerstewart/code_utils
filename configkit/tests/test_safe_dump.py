import pytest
from pydantic import SecretStr

from configkit import BaseConfig


class AppConfig(BaseConfig):
    name: str = "myapp"
    api_key: SecretStr = SecretStr("default-key")
    debug: bool = False


class NestedSecretsConfig(BaseConfig):
    name: str = "app"
    credentials: dict = {}


class DeepConfig(BaseConfig):
    name: str = "deep"
    keys: list[SecretStr] = []


def test_safe_dump_redacts_secret_str():
    cfg = AppConfig.from_env()
    dumped = cfg.model_dump_safe()
    assert dumped["api_key"] == "***"


def test_safe_dump_keeps_plain_fields():
    cfg = AppConfig.from_env()
    dumped = cfg.model_dump_safe()
    assert dumped["name"] == "myapp"
    assert dumped["debug"] is False


def test_safe_dump_result_is_string_not_secret():
    cfg = AppConfig.from_env()
    dumped = cfg.model_dump_safe()
    assert isinstance(dumped["api_key"], str)


def test_safe_dump_does_not_affect_model_dump():
    cfg = AppConfig.from_env()
    cfg.model_dump_safe()
    raw = cfg.model_dump()
    assert isinstance(raw["api_key"], SecretStr)


def test_safe_dump_is_loggable():
    cfg = AppConfig.from_env()
    dumped = cfg.model_dump_safe()
    logged = str(dumped)
    assert "default-key" not in logged
    assert "***" in logged


def test_safe_dump_list_of_secrets():
    import os
    os.environ["KEYS"] = '["token1", "token2"]'
    try:
        cfg = DeepConfig.from_env()
        dumped = cfg.model_dump_safe()
        for v in dumped["keys"]:
            assert v == "***"
    finally:
        del os.environ["KEYS"]
