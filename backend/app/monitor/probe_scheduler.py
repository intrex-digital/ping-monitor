"""Per-target probe scheduling with jitter and bounded dispatch.

The v1 `Scheduler` spreads the first round across one global interval. Version 2 gives every target
its own interval and a small deterministic jitter, and it must not dispatch a target that is still
in flight. This module is deliberately free of database and network calls so the timing rules can
be tested without sleeping.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass

DEFAULT_JITTER_RATIO = 0.08
MIN_DELAY_SECONDS = 0.05


@dataclass(frozen=True, slots=True)
class ProbeTarget:
    """The subset of a target the scheduler and worker need."""

    id: int
    name: str
    address: str
    interval_ms: int
    timeout_ms: int = 1000
    protocol: str = "icmp"
    port: int | None = None
    payload_bytes: int = 56
    enabled: bool = True

    def __post_init__(self) -> None:
        if self.interval_ms < 1000:
            raise ValueError("the interval must be at least 1000 ms")
        if self.timeout_ms < 1:
            raise ValueError("the timeout must be positive")

    @property
    def interval_seconds(self) -> float:
        return self.interval_ms / 1000.0

    @property
    def timeout_seconds(self) -> float:
        return self.timeout_ms / 1000.0

    def label(self) -> str:
        return f"{self.name} ({self.address})" if self.name else self.address


#: A fraction in [-1, 1] for a target and scheduling round. Injected in tests so timing is exact.
JitterSource = Callable[[int, int], float]


def _hashed_fraction(value: str) -> float:
    digest = hashlib.sha256(value.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


class ProbeScheduler:
    """Holds every enabled target's next due time.

    `due` removes what it returns; the worker must call `finish` or `defer` for each target, which
    is what prevents a slow probe from being dispatched twice. Time is monotonic seconds supplied
    by the caller.
    """

    def __init__(
        self,
        *,
        jitter_ratio: float = DEFAULT_JITTER_RATIO,
        jitter: JitterSource | None = None,
    ) -> None:
        if not 0.0 <= jitter_ratio <= 0.5:
            raise ValueError("the jitter ratio must be between 0 and 0.5")

        self._jitter_ratio = jitter_ratio
        self._jitter = jitter if jitter is not None else self._default_jitter
        self._targets: dict[int, ProbeTarget] = {}
        self._due_at: dict[int, float] = {}
        self._round: dict[int, int] = {}

    def __len__(self) -> int:
        return len(self._targets)

    def has(self, target_id: int) -> bool:
        return target_id in self._targets

    def due_count(self) -> int:
        return len(self._due_at)

    def next_due_at(self) -> float | None:
        return min(self._due_at.values()) if self._due_at else None

    def target(self, target_id: int) -> ProbeTarget | None:
        return self._targets.get(target_id)

    def set_targets(self, targets: Iterable[ProbeTarget], *, now: float) -> None:
        """Replace the enabled target set without disturbing targets already scheduled.

        A new target is spread deterministically inside its own interval, so a 500-host import does
        not create a burst. An existing target keeps its due time unless its interval changed, in
        which case it is rescheduled from `now`.
        """
        wanted = {target.id: target for target in targets if target.enabled}
        for target_id in list(self._targets):
            if target_id not in wanted:
                self.remove(target_id)

        for target_id, target in wanted.items():
            previous = self._targets.get(target_id)
            self._targets[target_id] = target
            if previous is None:
                spread = _hashed_fraction(f"spread:{target_id}")
                self._round.setdefault(target_id, 0)
                self._due_at[target_id] = now + spread * target.interval_seconds
            elif previous.interval_ms != target.interval_ms:
                self._round[target_id] = self._round.get(target_id, 0) + 1
                self._due_at[target_id] = now + self._jittered_interval(target_id)

    def due(self, now: float, *, limit: int | None = None) -> list[ProbeTarget]:
        """Remove and return targets whose next due time has passed."""
        if limit is not None and limit < 0:
            raise ValueError("the limit cannot be negative")

        ready = sorted(
            ((due_at, target_id) for target_id, due_at in self._due_at.items() if due_at <= now),
        )
        if limit is not None:
            ready = ready[:limit]

        targets: list[ProbeTarget] = []
        for _due_at, target_id in ready:
            self._due_at.pop(target_id, None)
            target = self._targets.get(target_id)
            if target is not None:
                targets.append(target)
        return targets

    def finish(self, target_id: int, *, now: float, failed: bool = False) -> None:
        """Put a target back on its interval after a probe completed."""
        target = self._targets.get(target_id)
        if target is None:
            return

        self._round[target_id] = self._round.get(target_id, 0) + 1
        interval = self._jittered_interval(target_id)
        if failed:
            # A failed target is retried on the normal interval; the v2 state evaluator will later
            # choose a shorter retry. Keeping the normal interval here avoids a hidden global retry.
            interval = target.interval_seconds
        self._due_at[target_id] = now + max(interval, MIN_DELAY_SECONDS)

    def defer(self, target_id: int, *, now: float, seconds: float) -> None:
        """Put a target back later without treating it as a completed probe."""
        if target_id in self._targets:
            self._due_at[target_id] = now + max(seconds, MIN_DELAY_SECONDS)

    def remove(self, target_id: int) -> None:
        self._targets.pop(target_id, None)
        self._due_at.pop(target_id, None)
        self._round.pop(target_id, None)

    def _jittered_interval(self, target_id: int) -> float:
        target = self._targets[target_id]
        fraction = max(-1.0, min(1.0, self._jitter(target_id, self._round[target_id])))
        return target.interval_seconds * (1.0 + self._jitter_ratio * fraction)

    def _default_jitter(self, target_id: int, round_number: int) -> float:
        return 2.0 * _hashed_fraction(f"jitter:{target_id}:{round_number}") - 1.0

    def due_after(self, seconds: float, *, now: float) -> int:
        """How many targets are due within `seconds`; useful for diagnostics."""
        horizon = now + max(seconds, 0.0)
        return sum(1 for due_at in self._due_at.values() if due_at <= horizon)

    @property
    def jitter_seconds_max(self) -> float:
        """The largest forward or backward shift a target can receive."""
        return self._jitter_ratio


__all__ = [
    "DEFAULT_JITTER_RATIO",
    "MIN_DELAY_SECONDS",
    "JitterSource",
    "ProbeScheduler",
    "ProbeTarget",
]
