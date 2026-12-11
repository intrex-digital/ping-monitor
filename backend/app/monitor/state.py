"""The Up, Suspect and Down state machine.

ARCHITECTURE.md defines it:

- Up becomes Suspect after one failure, and the host is retried quickly while it is Suspect.
- Suspect becomes Down after three consecutive failures.
- Suspect or Down becomes Up after one successful reply.

Suspect is internal: the interface shows it as Up. The tracker holds state in memory only, which is
what keeps a state change independent of the database being reachable.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

DEFAULT_FAILURE_THRESHOLD = 3


class HostState(StrEnum):
    """What the engine currently believes about a host."""

    UP = "up"
    SUSPECT = "suspect"
    DOWN = "down"
    PAUSED = "paused"


@dataclass(frozen=True, slots=True)
class Transition:
    """A change of state, which is what the up and down log records."""

    host_id: int
    previous: HostState
    current: HostState
    at: datetime

    @property
    def is_going_down(self) -> bool:
        """True when the host has just been declared down."""
        return self.current is HostState.DOWN

    @property
    def is_recovering(self) -> bool:
        """True when a host that was down is answering again."""
        return self.previous is HostState.DOWN and self.current is HostState.UP


@dataclass(slots=True)
class _Status:
    state: HostState
    consecutive_failures: int = 0
    last_rtt_ms: float | None = None


class StateTracker:
    """Holds the current state of every monitored host."""

    def __init__(self, *, failure_threshold: int = DEFAULT_FAILURE_THRESHOLD) -> None:
        if failure_threshold < 1:
            raise ValueError("the failure threshold must be at least 1")

        self._failure_threshold = failure_threshold
        self._statuses: dict[int, _Status] = {}

    @property
    def failure_threshold(self) -> int:
        """How many consecutive failures mark a host down."""
        return self._failure_threshold

    def set_failure_threshold(self, threshold: int) -> None:
        """Change how many failures mark a host down, without losing current state."""
        if threshold < 1:
            raise ValueError("the failure threshold must be at least 1")
        self._failure_threshold = threshold

    def register(self, host_id: int, *, paused: bool = False) -> None:
        """Start tracking a host. An existing host keeps its state."""
        if host_id in self._statuses:
            return
        self._statuses[host_id] = _Status(state=HostState.PAUSED if paused else HostState.UP)

    def remove(self, host_id: int) -> None:
        """Stop tracking a host."""
        self._statuses.pop(host_id, None)

    def hosts(self) -> list[int]:
        """Every tracked host."""
        return list(self._statuses)

    def state_of(self, host_id: int) -> HostState:
        """The state the engine holds for a host."""
        return self._statuses[host_id].state

    def display_state(self, host_id: int) -> HostState:
        """The state to show a person, where Suspect counts as Up."""
        state = self.state_of(host_id)
        return HostState.UP if state is HostState.SUSPECT else state

    def failure_count(self, host_id: int) -> int:
        """How many failures have happened since the last reply."""
        return self._statuses[host_id].consecutive_failures

    def last_rtt_ms(self, host_id: int) -> float | None:
        """The most recent reply time, or None."""
        return self._statuses[host_id].last_rtt_ms

    def should_retry_soon(self, host_id: int) -> bool:
        """True while the host is Suspect and therefore retried on the short interval."""
        return self.state_of(host_id) is HostState.SUSPECT

    def record_reply(
        self, host_id: int, *, at: datetime, rtt_ms: float | None = None
    ) -> Transition | None:
        """Record a successful reply and return the transition, if the state changed."""
        status = self._status_for(host_id)
        if status.state is HostState.PAUSED:
            return None

        previous = status.state
        status.consecutive_failures = 0
        status.last_rtt_ms = rtt_ms

        if previous is HostState.UP:
            return None

        status.state = HostState.UP
        return Transition(host_id, previous, HostState.UP, at)

    def record_failure(self, host_id: int, *, at: datetime) -> Transition | None:
        """Record a failed request and return the transition, if the state changed."""
        status = self._status_for(host_id)
        if status.state is HostState.PAUSED:
            return None

        status.consecutive_failures += 1
        previous = status.state

        if previous is HostState.UP:
            status.state = HostState.SUSPECT
            return Transition(host_id, previous, HostState.SUSPECT, at)

        if previous is HostState.SUSPECT and status.consecutive_failures >= self._failure_threshold:
            status.state = HostState.DOWN
            return Transition(host_id, previous, HostState.DOWN, at)

        return None

    def set_paused(self, host_id: int, *, paused: bool, at: datetime) -> Transition | None:
        """Pause or resume monitoring a host."""
        status = self._status_for(host_id)
        previous = status.state

        if paused:
            if previous is HostState.PAUSED:
                return None
            status.state = HostState.PAUSED
            status.consecutive_failures = 0
            return Transition(host_id, previous, HostState.PAUSED, at)

        if previous is not HostState.PAUSED:
            return None

        # Nothing is known about a host that was not being pinged, so it starts as Up and the next
        # failure takes it to Suspect like any other host.
        status.state = HostState.UP
        status.consecutive_failures = 0
        return Transition(host_id, previous, HostState.UP, at)

    def _status_for(self, host_id: int) -> _Status:
        status = self._statuses.get(host_id)
        if status is None:
            # A result for a host that was never registered would otherwise crash the engine, so it
            # is tracked from here on instead.
            status = _Status(state=HostState.UP)
            self._statuses[host_id] = status
        return status


__all__ = [
    "DEFAULT_FAILURE_THRESHOLD",
    "HostState",
    "StateTracker",
    "Transition",
]
