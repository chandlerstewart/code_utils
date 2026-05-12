import os
import pytest
from pydantic_settings import SettingsConfigDict

from configkit import BaseConfig


class PrefixedConfig(BaseConfig):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    name: str = "myapp"
    debug: bool = False
    port: int = 8000


class NestedPrefixedConfig(BaseConfig):
    model_config = SettingsConfigDict(
        env_prefix="SVC_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    host: str = "localhost"
    port: int = 5000


def test_prefix_reads_correct_env():
    PrefixedConfig.reset()
    os.environ["APP_NAME"] = "prefixed-app"
    os.environ["NAME"] = "wrong"
    try:
        cfg = PrefixedConfig.load(env_files=[], reload=True)
        assert cfg.name == "prefixed-app"
    finally:
        del os.environ["APP_NAME"]
        del os.environ["NAME"]
        PrefixedConfig.reset()


def test_prefix_ignores_unprefixed():
    PrefixedConfig.reset()
    os.environ["DEBUG"] = "true"
    try:
        cfg = PrefixedConfig.load(env_files=[], reload=True)
        assert cfg.debug is False  # APP_DEBUG not set
    finally:
        del os.environ["DEBUG"]
        PrefixedConfig.reset()


def test_prefix_all_fields():
    PrefixedConfig.reset()
    os.environ["APP_NAME"] = "test"
    os.environ["APP_DEBUG"] = "true"
    os.environ["APP_PORT"] = "9999"
    try:
        cfg = PrefixedConfig.load(env_files=[], reload=True)
        assert cfg.name == "test"
        assert cfg.debug is True
        assert cfg.port == 9999
    finally:
        del os.environ["APP_NAME"]
        del os.environ["APP_DEBUG"]
        del os.environ["APP_PORT"]
        PrefixedConfig.reset()


def test_prefix_from_file(tmp_path):
    PrefixedConfig.reset()
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=file-app\nAPP_PORT=7777\n")
    cfg = PrefixedConfig.load(env_files=[env_file], reload=True)
    assert cfg.name == "file-app"
    assert cfg.port == 7777
    PrefixedConfig.reset()


def test_different_prefixes_independent():
    PrefixedConfig.reset()
    NestedPrefixedConfig.reset()
    os.environ["APP_PORT"] = "8001"
    os.environ["SVC_PORT"] = "5001"
    try:
        app_cfg = PrefixedConfig.load(env_files=[], reload=True)
        svc_cfg = NestedPrefixedConfig.load(env_files=[], reload=True)
        assert app_cfg.port == 8001
        assert svc_cfg.port == 5001
    finally:
        del os.environ["APP_PORT"]
        del os.environ["SVC_PORT"]
        PrefixedConfig.reset()
        NestedPrefixedConfig.reset()
