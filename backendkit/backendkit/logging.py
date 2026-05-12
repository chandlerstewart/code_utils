from __future__ import annotations

import logging
import os
import sys

# Third-party loggers that are noisy at INFO — clamp them to WARNING
_QUIET = [
    "httpx",
    "httpcore",
    "uvicorn.access",  # handled separately — keep access logs at INFO
]

_NOISY_AT_DEBUG = [
    "httpx",
    "httpcore",
]

_FORMAT = "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(level: str | int | None = None) -> None:
    """
    Configure the root logger with a clean format.

    Call this once at startup — BackendKit calls it automatically.
    Safe to call multiple times; subsequent calls are no-ops unless force=True.

    Log level priority:
        1. `level` argument
        2. LOG_LEVEL environment variable
        3. INFO (default)
    """
    global _configured
    if _configured:
        return

    # Resolve level
    if level is None:
        level = os.environ.get("LOG_LEVEL", "INFO").upper()
    if isinstance(level, str):
        level = getattr(logging, level, logging.INFO)

    # Only install a handler if none exist yet (don't stomp on user's config)
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT))
        root.addHandler(handler)

    root.setLevel(level)

    # Quiet noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a named logger. Use __name__ as the name:

        from backendkit import get_logger
        logger = get_logger(__name__)
        logger.info("Server started")
    """
    return logging.getLogger(name)
