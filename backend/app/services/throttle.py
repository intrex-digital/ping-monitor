"""Slowing down repeated failed sign-in attempts.

ARCHITECTURE.md asks for repeated failed logins to be slowed down. This is a small in-memory guard:
the first few attempts are free, after that each answer is delayed a little longer, and a client
keeps going is refused outright for a while.

It is deliberately in memory. It defends the sign-in endpoint against a script on the network, and a
restart clearing it is acceptable for a tool with one account; a persistent counter would be a
different decision and is not made here.
"""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final

#: Five attempts before anything slows down: enough for a person who misremembers a password.
DEFAULT_FREE_ATTEMPTS: Final = 5
DEFAULT_WINDOW: Final = timedelta(minutes=15)
DEFAULT_BASE_DELAY_SECONDS: Final = 1.0
DEFAULT_MAX_DELAY_SECONDS: Final = 30.0
DEFAULT_BLOCK_AFTER: Final = 10
DEFAULT_BLOCK_FOR: Final = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class ThrottlePolicy:
    """How tolerant the sign-in endpoint is."""

    free_attempts: int = DEFAULT_FREE_ATTEMPTS
    window: timedelta = DEFAULT_WINDOW
    base_delay_seconds: float = DEFAULT_BASE_DELAY_SECONDS
    max_delay_seconds: float = DEFAULT_MAX_DELAY_SECONDS
    block_after: int = DEFAULT_BLOCK_AFTER
    block_for: timedelta = DEFAULT_BLOCK_FOR

    def __post_init__(self) -> None:
        if self.free_attempts < 0:
            raise ValueError("the free attempt count cannot be negative")
        if self.window <= timedelta(0) or self.block_for <= timedelta(0):
            raise ValueError("the window and the block must last longer than nothing")
        if self.block_after <= self.free_attempts:
            raise ValueError("a client has to be blocked after the free attempts are used up")
        if self.base_delay_seconds < 0 or self.max_delay_seconds < self.base_delay_seconds:
            raise ValueError("the delays must increase from a non-negative base")


@dataclass(frozen=True, slots=True)
class ThrottleDecision:
    """What the sign-in endpoint should do before checking a password."""

    blocked: bool
    retry_after_seconds: float
    delay_seconds: float


@dataclass(slots=True)
class _Entry:
    failures: deque[float] = field(default_factory=deque)
    blocked_until: float = 0.0


class LoginThrottle:
    """Counts failures per client and decides how long to wait."""

    def __init__(
        self,
        policy: ThrottlePolicy | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._policy = policy if policy is not None else ThrottlePolicy()
        self._clock = clock
        self._entries: dict[str, _Entry] = {}

    @property
    def policy(self) -> ThrottlePolicy:
        """The rules in force."""
        return self._policy

    def check(self, key: str) -> ThrottleDecision:
        """What to do about the next attempt from `key`.

        Asking does not create a record, so a passing visitor leaves nothing behind.
        """
        now = self._clock()
        entry = self._entries.get(key)

        if entry is None:
            return ThrottleDecision(blocked=False, retry_after_seconds=0.0, delay_seconds=0.0)

        self._prune(entry, now)

        if entry.blocked_until > now:
            return ThrottleDecision(
                blocked=True,
                retry_after_seconds=entry.blocked_until - now,
                delay_seconds=0.0,
            )

        # After `free_attempts` failures the next answer is delayed: the delay counts from the first
        # attempt beyond the free allowance, so a limit of five means attempt six already waits.
        extra = len(entry.failures) - self._policy.free_attempts + 1
        if extra <= 0:
            return ThrottleDecision(blocked=False, retry_after_seconds=0.0, delay_seconds=0.0)

        delay = min(
            self._policy.base_delay_seconds * (2 ** (extra - 1)),
            self._policy.max_delay_seconds,
        )
        return ThrottleDecision(blocked=False, retry_after_seconds=0.0, delay_seconds=delay)

    def record_failure(self, key: str) -> None:
        """Count one failed attempt, and block the client if it has gone far enough."""
        now = self._clock()
        entry = self._entries.setdefault(key, _Entry())
        self._prune(entry, now)
        entry.failures.append(now)

        if len(entry.failures) >= self._policy.block_after:
            entry.blocked_until = now + self._policy.block_for.total_seconds()

    def record_success(self, key: str) -> None:
        """A correct password clears the client's record."""
        self._entries.pop(key, None)

    def forget(self, key: str) -> None:
        """Remove a client's history."""
        self._entries.pop(key, None)

    def __len__(self) -> int:
        return len(self._entries)

    def _prune(self, entry: _Entry, now: float) -> _Entry:
        horizon = now - self._policy.window.total_seconds()

        while entry.failures and entry.failures[0] < horizon:
            entry.failures.popleft()

        return entry


__all__ = [
    "DEFAULT_BLOCK_AFTER",
    "DEFAULT_FREE_ATTEMPTS",
    "LoginThrottle",
    "ThrottleDecision",
    "ThrottlePolicy",
]
