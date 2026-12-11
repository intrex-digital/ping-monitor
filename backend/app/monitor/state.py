"""The Up, Suspect and Down state machine.

ARCHITECTURE.md defines it:

- Up becomes Suspect after one failure, and the host is retried quickly while it is Suspect.
- Suspect becomes Down after three consecutive failures.
- Suspect or Down becomes Up after one successful reply.

Suspect is internal: the interface shows it as Up. The tracker holds state in memory only, which is
what keeps a state change independent of the database being reachable.

It also keeps a short rolling window of results per host, which is what the loss-based warning in
DESIGN.md needs: a person should see a warning when a host replies but drops packets, not only
when it
is slow.
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

DEFAULT_FAILURE_THRESHOLD = 3
#: DESIGN.md: the warning looks at the last five minutes.
DEFAULT_WARNING_WINDOW = timedelta(minutes=5)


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
    #: (when, did it reply) for the warning window, oldest first.
    recent: deque[tuple[datetime, bool]] = field(default_factory=deque)


class StateTracker:
    """Holds the current state of every monitored host."""

    def __init__(
        self,
        *,
        failure_threshold: int = DEFAULT_FAILURE_THRESHOLD,
        warning_window: timedelta = DEFAULT_WARNING_WINDOW,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("the failure threshold must be at least 1")
        if warning_window <= timedelta(0):
            raise ValueError("the warning window must last longer than nothing")

        self._failure_threshold = failure_threshold
        self._warning_window = warning_window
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

    def loss_percent(self, host_id: int, *, now: datetime) -> float:
        """Packet loss over the warning window, as a percentage.

        Zero when there is nothing to measure, so a host that has just been added does not start
        with a warning it has not earned.
        """
        status = self._statuses.get(host_id)
        if status is None:
            return 0.0

        horizon = now - self._warning_window
        while status.recent and status.recent[0][0] < horizon:
            status.recent.popleft()

        total = len(status.recent)
        if total == 0:
            return 0.0

        failed = sum(1 for _at, replied in status.recent if not replied)
        return round(failed / total * 100, 2)

    def _remember(self, status: _Status, *, at: datetime, replied: bool) -> None:
        """Record one result for the warning window, dropping what has aged out."""
        horizon = at - self._warning_window
        while status.recent and status.recent[0][0] < horizon:
            status.recent.popleft()
        status.recent.append((at, replied))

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
        self._remember(status, at=at, replied=True)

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
        self._remember(status, at=at, replied=False)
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
            status.recent.clear()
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
    "DEFAULT_WARNING_WINDOW",
    "HostState",
    "StateTracker",
    "Transition",
]
