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

    @classmethod
    def reply(cls, rtt_ms: float) -> "PingResult":
        """The host answered after `rtt_ms` milliseconds."""
        return cls(outcome=PingOutcome.REPLY, rtt_ms=rtt_ms)

    @classmethod
    def timeout(cls) -> "PingResult":
        """The host stayed quiet for the whole timeout."""
        return cls(outcome=PingOutcome.TIMEOUT)

    @classmethod
    def failed(cls, error: str) -> "PingResult":
        """The request could not be completed; `error` says why."""
        return cls(outcome=PingOutcome.ERROR, error=error)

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
