"""The minimal Windows service host.

It pings the configured targets on a fixed interval and logs one line per result. That is enough to
prove the packaged application runs as a service with nobody signed in, which is what TASK-007 asks
for. The real monitor engine replaces the loop in TASK-011 onwards.

Configuration comes from the environment, which is how the service wrapper passes it in:

    PINGMONITOR_TARGETS             comma separated addresses, default 127.0.0.1
    PINGMONITOR_INTERVAL_SECONDS    seconds between rounds, default 5
    PINGMONITOR_LOG_FILE            optional file to write logs to as well as standard error
"""

import logging
import os
import signal
import threading
import time
from types import FrameType

from app.core.logging import configure_logging
from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.icmp import IcmpPinger

DEFAULT_TARGETS = ("127.0.0.1",)
DEFAULT_INTERVAL_SECONDS = 5.0
INTERVAL_ENV = "PINGMONITOR_INTERVAL_SECONDS"
TARGETS_ENV = "PINGMONITOR_TARGETS"

logger = logging.getLogger("pingmonitor.service")


def read_targets() -> list[str]:
    """The addresses to ping, from the environment, falling back to loopback."""
    raw = os.environ.get(TARGETS_ENV, "")
    targets = [part.strip() for part in raw.split(",") if part.strip()]
    return targets or list(DEFAULT_TARGETS)


def read_interval() -> float:
    """The interval in seconds, ignoring anything that is not a positive number."""
    raw = os.environ.get(INTERVAL_ENV, "")
    try:
        interval = float(raw)
    except ValueError:
        return DEFAULT_INTERVAL_SECONDS
    return interval if interval > 0 else DEFAULT_INTERVAL_SECONDS


def ping_round(pinger: Pinger, targets: list[str]) -> None:
    """Ping every target once and log what came back."""
    for address in targets:
        result = pinger.ping(address, timeout_ms=DEFAULT_TIMEOUT_MS)
        logger.info("%s %s", address, result.describe())


def serve(pinger: Pinger, targets: list[str], interval: float, stop: threading.Event) -> None:
    """Ping until `stop` is set, keeping each round inside the interval."""
    while not stop.is_set():
        started = time.monotonic()
        try:
            ping_round(pinger, targets)
        except Exception:
            # A bad round must not kill the service; the next one may still work.
            logger.exception("a ping round failed")
        elapsed = time.monotonic() - started
        stop.wait(max(interval - elapsed, 0))


def main() -> int:
    configure_logging()

    stop = threading.Event()

    def request_stop(signum: int, _frame: FrameType | None) -> None:
        logger.info("stop requested (signal %s)", signum)
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)

    targets = read_targets()
    interval = read_interval()

    logger.info("service started: pinging %s every %.1f s", ", ".join(targets), interval)
    try:
        serve(IcmpPinger(), targets, interval, stop)
    finally:
        logger.info("service stopped")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
