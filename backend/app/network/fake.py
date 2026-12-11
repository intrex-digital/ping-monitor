"""A pinger that answers from a script instead of the network.

It exists so tests and benchmarks can drive the monitor engine without sending a packet. It is
never wired into the running application.
"""

import time
from collections.abc import Iterable, Mapping

from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.results import PingResult


class FakePinger:
    """Answers each address with a scripted result.

    Addresses without a scripted answer fall back to `default`, which is a reply by default.
    """

    def __init__(
        self,
        replies: Mapping[str, PingResult] | None = None,
        *,
        default: PingResult | None = None,
        latency_ms: float = 0,
    ) -> None:
        self._replies = dict(replies or {})
        self._default = default if default is not None else PingResult.reply(1.0)
        self._latency_seconds = max(latency_ms, 0) / 1000
        self.calls: list[str] = []
        self.timeouts_requested: list[int] = []
        self.ttls_requested: list[int | None] = []

    def ping(
        self, address: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS, ttl: int | None = None
    ) -> PingResult:
        """Record the call and answer from the script.

        `latency_ms` stands in for the time the real network would spend, so a benchmark can
        exercise timeouts and slow hosts without waiting for real packets.
        """
        self.calls.append(address)
        self.timeouts_requested.append(timeout_ms)
        self.ttls_requested.append(ttl)

        if self._latency_seconds:
            time.sleep(self._latency_seconds)

        return self._replies.get(address, self._default)


def pinger_for(addresses: Iterable[str], result: PingResult) -> FakePinger:
    """A fake that answers every address with the same result."""
    return FakePinger(dict.fromkeys(addresses, result))
