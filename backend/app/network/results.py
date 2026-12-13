"""Results returned by the network layer."""

from dataclasses import dataclass
from enum import StrEnum


class PingOutcome(StrEnum):
    """What became of a single echo request."""

    REPLY = "reply"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class PingResult:
    """The result of one echo request.

    `rtt_ms` is set only for a reply, and `error` only for an error, so a caller that checks the
    outcome never has to guess which field is meaningful.
    """

    outcome: PingOutcome
    rtt_ms: float | None = None
    error: str | None = None
    #: The address that answered, which traceroute needs and the monitor ignores.
    address: str | None = None
    #: The raw Windows ICMP status, kept so traceroute can tell a hop from a failure.
    status: int | None = None
    #: Measured name lookup time, or None when the target was already an IPv4 literal.
    dns_lookup_us: int | None = None
    #: ICMP metadata when the platform supplies it.
    ttl: int | None = None
    icmp_type: int | None = None
    icmp_code: int | None = None

    @classmethod
    def reply(
        cls, rtt_ms: float, *, address: str | None = None, status: int | None = None
    ) -> "PingResult":
        """The host answered after `rtt_ms` milliseconds."""
        return cls(outcome=PingOutcome.REPLY, rtt_ms=rtt_ms, address=address, status=status)

    @classmethod
    def timeout(cls) -> "PingResult":
        """The host stayed quiet for the whole timeout."""
        return cls(outcome=PingOutcome.TIMEOUT)

    @classmethod
    def failed(
        cls,
        error: str,
        *,
        address: str | None = None,
        status: int | None = None,
        rtt_ms: float | None = None,
    ) -> "PingResult":
        """The request could not be completed; `error` says why.

        A TTL-expired reply is an ERROR for outcome purposes but still has a useful round-trip
        time, so an error may carry `rtt_ms` for traceroute/pathping.
        """
        return cls(
            outcome=PingOutcome.ERROR,
            error=error,
            address=address,
            status=status,
            rtt_ms=rtt_ms,
        )

    @property
    def is_reply(self) -> bool:
        """True when the host answered."""
        return self.outcome is PingOutcome.REPLY

    def describe(self) -> str:
        """A short readable form, used by the service log and the command line tools."""
        if self.outcome is PingOutcome.REPLY and self.rtt_ms is not None:
            return f"reply {self.rtt_ms:.0f} ms"
        if self.outcome is PingOutcome.TIMEOUT:
            return "timeout"
        return f"error: {self.error}"
