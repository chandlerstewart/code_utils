from __future__ import annotations

import os
from pathlib import Path
from typing import Any, ClassVar

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _redact(value: Any) -> Any:
    if isinstance(value, SecretStr):
        return "***"
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class BaseConfig(BaseSettings):
    """
    Base class for application configuration.

    Usage (flat):
        class Config(BaseConfig):
            app_name: str = "myapp"
            debug: bool = False
            database_url: str

        cfg = Config.load()

    Usage (nested):
        class DatabaseConfig(BaseConfig):
            url: str
            pool_size: int = 5

        class Config(BaseConfig):
            app_name: str = "myapp"
            db: DatabaseConfig = DatabaseConfig()

        cfg = Config.load()
        cfg.db.url  # nested access

    Env file priority (later files win):
        Config.load(env_files=[".env", ".env.local", ".env.production"])

    Env var prefix:
        class Config(BaseConfig):
            model_config = SettingsConfigDict(env_prefix="APP_")
            debug: bool = False  # reads APP_DEBUG
    """

    _instance: ClassVar[BaseConfig | None] = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    @classmethod
    def load(
        cls,
        *,
        env_files: list[str | Path] | str | Path | None = None,
        _env_override: dict[str, Any] | None = None,
        reload: bool = False,
    ) -> "BaseConfig":
        """
        Load and cache a singleton instance of the config.

        Args:
            env_files: One or more .env files to load (in order, later files win).
                       Defaults to ".env". Pass [] to skip file loading entirely.
            _env_override: Dict of env var overrides (mainly for testing).
            reload: Force re-creation even if a cached instance exists.
        """
        if cls._instance is not None and not reload:
            return cls._instance

        init_kwargs: dict[str, Any] = {}

        if _env_override:
            init_kwargs["_env_file"] = None
            for key, value in _env_override.items():
                os.environ[f"_CONFIGKIT_OVERRIDE_{key}"] = str(value)

        if env_files is not None:
            if isinstance(env_files, (str, Path)):
                env_files = [env_files]
            resolved = [Path(f) for f in env_files]
            init_kwargs["_env_file"] = resolved
        elif "_env_file" not in init_kwargs:
            default = cls.model_config.get("env_file", ".env")
            if default:
                init_kwargs["_env_file"] = default

        instance = cls(**init_kwargs)
        cls._instance = instance
        return instance

    @classmethod
    def reset(cls) -> None:
        """Clear the cached singleton (useful in tests)."""
        cls._instance = None

    @classmethod
    def from_env(cls, **overrides: Any) -> "BaseConfig":
        """
        Create a fresh (uncached) instance with env var overrides.
        Useful for tests:
            cfg = MyConfig.from_env(database_url="sqlite:///:memory:")
        """
        env_backup = {}
        try:
            for key, value in overrides.items():
                upper = key.upper()
                prefix = cls.model_config.get("env_prefix", "")
                env_key = f"{prefix}{upper}"
                env_backup[env_key] = os.environ.get(env_key)
                os.environ[env_key] = str(value)
            return cls(_env_file=None)
        finally:
            for env_key, original in env_backup.items():
                if original is None:
                    os.environ.pop(env_key, None)
                else:
                    os.environ[env_key] = original

    def model_dump_safe(self, **kwargs) -> dict[str, Any]:
        """
        Like model_dump(), but SecretStr values are replaced with '***'.
        Safe to pass to loggers or print at startup.
        """
        raw = self.model_dump(**kwargs)
        return _redact(raw)
