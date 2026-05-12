import pytest
from pydantic import SecretStr

from configkit import BaseConfig
from configkit.testing import config_fixture


class ServiceConfig(BaseConfig):
    name: str = "svc"
    debug: bool = False
    db_url: str = "sqlite:///prod.db"


class OtherConfig(BaseConfig):
    port: int = 8000


# fixtures defined at module level (same pattern as conftest.py)
clean_config = config_fixture(ServiceConfig)
overridden_config = config_fixture(ServiceConfig, db_url="sqlite:///:memory:", debug=True)
multi_reset = config_fixture(ServiceConfig, OtherConfig)


def test_fixture_resets_between_tests_a(clean_config):
    ServiceConfig.load(env_files=[])
    assert ServiceConfig._instance is not None


def test_fixture_resets_between_tests_b(clean_config):
    # instance from previous test should be gone
    assert ServiceConfig._instance is None


def test_overridden_fixture_injects_instance(overridden_config):
    assert overridden_config.db_url == "sqlite:///:memory:"
    assert overridden_config.debug is True


def test_overridden_fixture_does_not_cache(overridden_config):
    assert ServiceConfig._instance is None


def test_overridden_fixture_resets_after(overridden_config):
    pass  # verified in the next test


def test_overridden_fixture_clean_after_previous():
    assert ServiceConfig._instance is None


def test_multi_reset_clears_both(multi_reset):
    ServiceConfig.load(env_files=[])
    OtherConfig.load(env_files=[])
    assert ServiceConfig._instance is not None
    assert OtherConfig._instance is not None


def test_multi_reset_cleaned_up():
    assert ServiceConfig._instance is None
    assert OtherConfig._instance is None
