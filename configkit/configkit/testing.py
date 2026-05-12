from __future__ import annotations

from typing import Any

import pytest

from .config import BaseConfig


def config_fixture(*config_classes: type[BaseConfig], **overrides: Any):
    """
    Returns a pytest fixture that resets one or more config classes around each test.

    Usage in conftest.py:
        from configkit.testing import config_fixture
        from myapp.config import Config

        app_config = config_fixture(Config)

    Usage with overrides (fresh uncached instance injected into the test):
        app_config = config_fixture(Config, database_url="sqlite:///:memory:")

    In your test:
        async def test_something(app_config):
            assert app_config.database_url == "sqlite:///:memory:"
    """
    @pytest.fixture
    def _fixture():
        for cls in config_classes:
            cls.reset()
        if overrides:
            if len(config_classes) != 1:
                raise ValueError("overrides require exactly one config class")
            instance = config_classes[0].from_env(**overrides)
            yield instance
        else:
            yield
        for cls in config_classes:
            cls.reset()

    return _fixture
