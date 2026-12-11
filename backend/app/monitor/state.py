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
from datetime import UTC, datetime, timedelta
from enum import StrEnum

DEFAULT_FAILURE_THRESHOLD = 3
#: DESIGN.md: the warning looks at the last five minutes.
DEFAULT_WARNING_WINDOW = timedelta(minutes=5)
#: The dashboard shows Sent/Received/Loss for the last ten minutes as well as the totals.
STATS_WINDOW = timedelta(minutes=10)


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
    #: When the state a person sees began, for the dashboard's status duration.
    state_since: datetime = field(default_factory=lambda: datetime.now(UTC))
    #: Results since the engine started or since the last reset, for the Sent/Received columns.
    sent: int = 0
    received: int = 0
    #: (when, did it reply) for the warning and last-ten-minutes windows, oldest first.
    recent: deque[tuple[datetime, bool]] = field(default_factory=deque)


def _display(state: HostState) -> HostState:
    """Suspect is internal and shown as Up, which is what the status duration follows."""
    return HostState.UP if state is HostState.SUSPECT else state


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
        self._stats_window = max(warning_window, STATS_WINDOW)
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
        state = HostState.PAUSED if paused else HostState.UP
        self._statuses[host_id] = _Status(state=state, state_since=datetime.now(UTC))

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

        self._purge(status, at=now)
        horizon = now - self._warning_window
        recent = [(at, replied) for at, replied in status.recent if at >= horizon]
        if not recent:
            return 0.0

        failed = sum(1 for _at, replied in recent if not replied)
        return round(failed / len(recent) * 100, 2)

    def state_since(self, host_id: int) -> datetime | None:
        """When the state a person sees began, or None for an unknown host."""
        status = self._statuses.get(host_id)
        return None if status is None else status.state_since

    def totals(self, host_id: int) -> tuple[int, int]:
        """Sent and received since the engine started or the last reset."""
        status = self._statuses.get(host_id)
        if status is None:
            return 0, 0
        return status.sent, status.received

    def window_counts(
        self, host_id: int, *, now: datetime, window: timedelta = STATS_WINDOW
    ) -> tuple[int, int]:
        """Sent and received inside a window, for the last-ten-minutes columns."""
        status = self._statuses.get(host_id)
        if status is None:
            return 0, 0

        self._purge(status, at=now)
        horizon = now - window
        recent = [(at, replied) for at, replied in status.recent if at >= horizon]
        return len(recent), sum(1 for _at, replied in recent if replied)

    def reset(self, host_id: int, *, at: datetime) -> None:
        """Clear one host's counters and history, keeping its current state."""
        status = self._statuses.get(host_id)
        if status is None:
            return
        status.sent = 0
        status.received = 0
        status.recent.clear()
        status.state_since = at

    def reset_all(self, *, at: datetime) -> None:
        """Clear every host's counters, as Reset All Ping Stats does."""
        for host_id in self._statuses:
            self.reset(host_id, at=at)

    def _purge(self, status: _Status, *, at: datetime) -> None:
        horizon = at - self._stats_window
        while status.recent and status.recent[0][0] < horizon:
            status.recent.popleft()

    def _remember(self, status: _Status, *, at: datetime, replied: bool) -> None:
        """Record one result, dropping what has aged out of the longest window."""
        self._purge(status, at=at)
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
        status.sent += 1
        status.received += 1
        self._remember(status, at=at, replied=True)

        if previous is HostState.UP:
            return None

        status.state = HostState.UP
        if _display(previous) is not HostState.UP:
            status.state_since = at
        return Transition(host_id, previous, HostState.UP, at)

    def record_failure(self, host_id: int, *, at: datetime) -> Transition | None:
        """Record a failed request and return the transition, if the state changed."""
        status = self._status_for(host_id)
        if status.state is HostState.PAUSED:
            return None

        status.consecutive_failures += 1
        status.sent += 1
        self._remember(status, at=at, replied=False)
        previous = status.state

        if previous is HostState.UP:
            status.state = HostState.SUSPECT
            # Suspect is shown as Up, so the visible status has not changed and its duration keeps
            # running from when the host was last Up.
            return Transition(host_id, previous, HostState.SUSPECT, at)

        if previous is HostState.SUSPECT and status.consecutive_failures >= self._failure_threshold:
            status.state = HostState.DOWN
            status.state_since = at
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
            status.state_since = at
            return Transition(host_id, previous, HostState.PAUSED, at)

        if previous is not HostState.PAUSED:
            return None

        # Nothing is known about a host that was not being pinged, so it starts as Up and the next
        # failure takes it to Suspect like any other host.
        status.state = HostState.UP
        status.consecutive_failures = 0
        status.state_since = at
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
    "STATS_WINDOW",
    "HostState",
    "StateTracker",
    "Transition",
]
