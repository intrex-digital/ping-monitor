"""Small in-memory TTL cache for derived lookup data.

Bootstrap files, RDAP answers and DNS records are useful for a short while and worthless afterwards.
The cache is process-local: a restart simply means one fresh lookup. Entries expire on read and the
oldest entry is evicted when the cap is reached.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable


class TtlCache[T]:
    """A bounded cache keyed by string, with a per-entry TTL and a fakeable clock."""

    def __init__(
        self,
        *,
        max_entries: int = 512,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_entries < 1:
            raise ValueError("a cache needs at least one entry")
        self._max_entries = max_entries
        self._clock = clock
        #: key -> (expires_at, inserted_at, value)
        self._entries: dict[str, tuple[float, float, T]] = {}

    def get(self, key: str) -> T | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, _inserted_at, value = entry
        if expires_at <= self._clock():
            self._entries.pop(key, None)
            return None
        return value

    def set(self, key: str, value: T, ttl_seconds: float) -> None:
        now = self._clock()
        if ttl_seconds <= 0:
            self._entries.pop(key, None)
            return
        self._entries.pop(key, None)
        self.prune()
        while len(self._entries) >= self._max_entries:
            self._entries.pop(next(iter(self._entries)))
        self._entries[key] = (now + ttl_seconds, now, value)

    def prune(self) -> None:
        """Drop entries whose TTL has passed."""
        now = self._clock()
        expired = [key for key, entry in self._entries.items() if entry[0] <= now]
        for key in expired:
            self._entries.pop(key, None)

    def clear(self) -> None:
        self._entries.clear()

    @property
    def size(self) -> int:
        return len(self._entries)

    async def get_or_fetch(
        self,
        key: str,
        ttl_seconds: float,
        producer: Callable[[], Awaitable[T]],
    ) -> tuple[T, bool]:
        """Return a cached value or produce and store one; the bool means "from cache"."""
        cached = self.get(key)
        if cached is not None:
            return cached, True
        value = await producer()
        self.set(key, value, ttl_seconds)
        return value, False


__all__ = ["TtlCache"]
