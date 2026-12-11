"""The interface the rest of the application uses to reach the network."""

from typing import Final, Protocol, runtime_checkable

from app.network.results import PingResult

DEFAULT_TIMEOUT_MS: Final = 1000


@runtime_checkable
class Pinger(Protocol):
    """Anything that can send one echo request to one address.

    The monitor engine and the network tools depend on this interface only, so a test or a
    benchmark can substitute a fake implementation and never touch the real network.
    """

    def ping(
        self, address: str, *, timeout_ms: int = DEFAULT_TIMEOUT_MS, ttl: int | None = None
    ) -> PingResult:
        """Send one echo request to `address` and report what came back."""
        ...
