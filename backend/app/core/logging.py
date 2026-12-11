"""Logging setup shared by the API and the service host."""

import logging
import os
import sys
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
LOG_FILE_ENV = "PINGMONITOR_LOG_FILE"

logger = logging.getLogger(__name__)


def configure_logging(level: int = logging.INFO) -> None:
    """Send logs to standard error, and also to a file when `PINGMONITOR_LOG_FILE` is set.

    A service has no console, so the file handler is what makes a packaged service diagnosable. If
    the file cannot be opened, the service keeps running with only standard error rather than dying
    at start up, because a log path the account cannot write to is not a reason to stop monitoring.
    """
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]

    log_file = os.environ.get(LOG_FILE_ENV)
    if log_file:
        try:
            path = Path(log_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(logging.FileHandler(path, encoding="utf-8"))
        except OSError as error:
            logger.warning("cannot write the log file %s: %s", log_file, error)

    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=handlers,
        force=True,
    )
