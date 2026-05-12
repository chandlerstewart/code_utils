import logging
import os
import pytest

from backendkit import get_logger, setup_logging
from backendkit.logging import _configured


# Reset logging state between tests
@pytest.fixture(autouse=True)
def reset_logging():
    import backendkit.logging as bk_log
    root_handlers = logging.root.handlers[:]
    root_level = logging.root.level
    bk_log._configured = False  # reset before the test
    yield
    bk_log._configured = False  # reset after the test
    logging.root.handlers = root_handlers
    logging.root.setLevel(root_level)
    logging.getLogger("httpx").setLevel(logging.NOTSET)
    logging.getLogger("httpcore").setLevel(logging.NOTSET)


# --- setup_logging ---

def test_setup_logging_sets_root_level():
    logging.root.handlers.clear()
    setup_logging("DEBUG")
    assert logging.root.level == logging.DEBUG


def test_setup_logging_default_is_info():
    logging.root.handlers.clear()
    setup_logging()
    assert logging.root.level == logging.INFO


def test_setup_logging_reads_env_var():
    logging.root.handlers.clear()
    os.environ["LOG_LEVEL"] = "WARNING"
    try:
        setup_logging()
        assert logging.root.level == logging.WARNING
    finally:
        del os.environ["LOG_LEVEL"]


def test_setup_logging_installs_handler():
    logging.root.handlers.clear()
    setup_logging()
    assert len(logging.root.handlers) >= 1


def test_setup_logging_only_runs_once():
    logging.root.handlers.clear()
    setup_logging("DEBUG")
    setup_logging("WARNING")  # should be ignored
    assert logging.root.level == logging.DEBUG


def test_setup_logging_respects_existing_handlers(capsys):
    # If user already has a handler, don't add another
    existing = logging.StreamHandler()
    logging.root.addHandler(existing)
    handler_count_before = len(logging.root.handlers)
    setup_logging()
    assert len(logging.root.handlers) == handler_count_before


def test_setup_logging_quiets_httpx():
    logging.root.handlers.clear()
    setup_logging()
    assert logging.getLogger("httpx").level == logging.WARNING


def test_setup_logging_quiets_httpcore():
    logging.root.handlers.clear()
    setup_logging()
    assert logging.getLogger("httpcore").level == logging.WARNING


def test_setup_logging_accepts_int_level():
    logging.root.handlers.clear()
    setup_logging(logging.DEBUG)
    assert logging.root.level == logging.DEBUG


# --- get_logger ---

def test_get_logger_returns_logger():
    logger = get_logger("myapp.users")
    assert isinstance(logger, logging.Logger)


def test_get_logger_uses_given_name():
    logger = get_logger("myapp.orders")
    assert logger.name == "myapp.orders"


def test_get_logger_with_dunder_name():
    logger = get_logger(__name__)
    assert logger.name == __name__


def test_get_logger_same_name_returns_same_instance():
    a = get_logger("myapp")
    b = get_logger("myapp")
    assert a is b


# --- integration: startup calls setup_logging ---

async def test_startup_configures_logging():
    import backendkit.logging as bk_log
    bk_log._configured = False
    logging.root.handlers.clear()

    from backendkit import BackendKit
    kit = BackendKit()
    await kit.startup()
    assert bk_log._configured is True
    await kit.shutdown()


async def test_startup_logs_endpoint_count(caplog):
    import backendkit.logging as bk_log
    bk_log._configured = False

    from backendkit import BackendKit, Endpoint
    from pydantic import BaseModel

    class Req(BaseModel):
        pass
    class Res(BaseModel):
        ok: bool = True

    kit = BackendKit()

    @kit.endpoint("/log-test")
    class LogTestEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            return Res()

    with caplog.at_level(logging.INFO, logger="backendkit.kit"):
        await kit.startup()

    assert "1" in caplog.text
    assert "endpoint" in caplog.text
    await kit.shutdown()
