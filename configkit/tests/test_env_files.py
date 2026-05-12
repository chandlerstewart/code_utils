import os
import pytest
from pathlib import Path

from configkit import BaseConfig


class FileConfig(BaseConfig):
    app_name: str = "default"
    debug: bool = False
    secret_key: str = "insecure"


# --- single .env file ---

def test_load_from_env_file(tmp_path):
    FileConfig.reset()
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=from-file\nDEBUG=true\n")
    cfg = FileConfig.load(env_files=[env_file], reload=True)
    assert cfg.app_name == "from-file"
    assert cfg.debug is True
    FileConfig.reset()


def test_missing_env_file_uses_defaults(tmp_path):
    FileConfig.reset()
    nonexistent = tmp_path / ".env.missing"
    cfg = FileConfig.load(env_files=[nonexistent], reload=True)
    assert cfg.app_name == "default"
    FileConfig.reset()


# --- multi-file priority (later files win) ---

def test_later_file_overrides_earlier(tmp_path):
    FileConfig.reset()
    base = tmp_path / ".env"
    local = tmp_path / ".env.local"
    base.write_text("APP_NAME=base\nDEBUG=false\n")
    local.write_text("APP_NAME=local\n")
    cfg = FileConfig.load(env_files=[base, local], reload=True)
    assert cfg.app_name == "local"
    assert cfg.debug is False  # not in local, falls back to base
    FileConfig.reset()


def test_three_file_priority(tmp_path):
    FileConfig.reset()
    base = tmp_path / ".env"
    shared = tmp_path / ".env.shared"
    local = tmp_path / ".env.local"
    base.write_text("APP_NAME=base\nDEBUG=false\nSECRET_KEY=base-secret\n")
    shared.write_text("APP_NAME=shared\n")
    local.write_text("APP_NAME=local\n")
    cfg = FileConfig.load(env_files=[base, shared, local], reload=True)
    assert cfg.app_name == "local"        # local wins
    assert cfg.secret_key == "base-secret"  # only in base
    FileConfig.reset()


def test_empty_env_files_uses_defaults():
    FileConfig.reset()
    cfg = FileConfig.load(env_files=[], reload=True)
    assert cfg.app_name == "default"
    FileConfig.reset()


def test_env_var_beats_file(tmp_path):
    FileConfig.reset()
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=from-file\n")
    os.environ["APP_NAME"] = "from-env-var"
    try:
        cfg = FileConfig.load(env_files=[env_file], reload=True)
        assert cfg.app_name == "from-env-var"
    finally:
        del os.environ["APP_NAME"]
        FileConfig.reset()
