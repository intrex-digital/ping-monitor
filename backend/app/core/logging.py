"""Logging setup shared by the API and the service host."""

import logging
import os
import sys
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
LOG_FILE_ENV = "PINGMONITOR_LOG_FILE"


def configure_logging(level: int = logging.INFO) -> None:
    """Send logs to standard error, and also to a file when `PINGMONITOR_LOG_FILE` is set.

    A service has no console, so the file handler is what makes a packaged service diagnosable.
    """
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]

    log_file = os.environ.get(LOG_FILE_ENV)
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(path, encoding="utf-8"))

    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=handlers,
        force=True,
    )
