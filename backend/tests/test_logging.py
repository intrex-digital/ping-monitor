"""Tests for the logging setup."""

import logging
from pathlib import Path

import pytest

from app.core.logging import LOG_FILE_ENV, configure_logging


def test_configure_logging_falls_back_when_the_file_cannot_be_opened(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A path whose parent is a regular file cannot be created, which is how an unwritable log
    # location behaves at start up.
    impossible = Path(__file__) / "service.log"
    monkeypatch.setenv(LOG_FILE_ENV, str(impossible))

    configure_logging()

    handlers = logging.getLogger().handlers
    assert handlers, "logging must still be configured"
    assert any(isinstance(handler, logging.StreamHandler) for handler in handlers)
