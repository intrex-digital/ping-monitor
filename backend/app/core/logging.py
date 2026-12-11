"""Logging setup shared by the API and the service host."""

import logging
import logging.handlers
import os
import sys
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
LOG_FILE_ENV = "PINGMONITOR_LOG_FILE"
#: A service writes for months; an unbounded file eventually fills the disk. 10 MB x 5 files is
#: enough history for an operator without needing a log shipper on a monitoring box.
LOG_MAX_BYTES = 10 * 1024 * 1024
LOG_BACKUP_COUNT = 5

logger = logging.getLogger(__name__)


def configure_logging(level: int = logging.INFO) -> None:
    """Send logs to standard error, and also to a rotating file when `PINGMONITOR_LOG_FILE` is set.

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
            handlers.append(
                logging.handlers.RotatingFileHandler(
                    path,
                    maxBytes=LOG_MAX_BYTES,
                    backupCount=LOG_BACKUP_COUNT,
                    encoding="utf-8",
                )
            )
        except OSError as error:
            logger.warning("cannot write the log file %s: %s", log_file, error)

    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=handlers,
        force=True,
    )
