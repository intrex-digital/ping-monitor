"""Pushing live status to connected browsers.

ARCHITECTURE.md has the engine publish once a second to everyone watching. A slow browser must not
slow the monitor down, so each subscriber has a one-slot queue: when a new snapshot arrives and the
old one has not been read, the old one is dropped. Losing an intermediate snapshot is harmless
because every snapshot is a complete picture.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class HostStatus:
    """What one host is doing right now."""

    host_id: int
    state: str
    rtt_ms: float | None
    failures: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Everything the dashboard needs in one message."""

    at: datetime
    hosts: tuple[HostStatus, ...]

    def as_message(self) -> dict[str, object]:
        """The JSON shape the browser receives."""
        return {
            "at": self.at.isoformat(),
            "hosts": [
                {
                    "host_id": status.host_id,
                    "state": status.state,
                    "rtt_ms": status.rtt_ms,
                    "failures": status.failures,
                }
                for status in self.hosts
            ],
        }


class LiveHub:
    """Fan-out of snapshots to every connected browser."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[Snapshot]] = set()

    @property
    def subscriber_count(self) -> int:
        """How many browsers are watching."""
        return len(self._subscribers)

    def publish(self, snapshot: Snapshot) -> None:
        """Hand a snapshot to every subscriber, dropping anything they have not read."""
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(snapshot)

    async def subscribe(self) -> AsyncGenerator[Snapshot, None]:
        """Yield every snapshot published while the caller is watching."""
        queue: asyncio.Queue[Snapshot] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers.discard(queue)


def snapshot_of(engine_status: list[HostStatus]) -> Snapshot:
    """A snapshot stamped with the time it was taken."""
    return Snapshot(at=datetime.now(UTC), hosts=tuple(engine_status))


__all__ = ["HostStatus", "LiveHub", "Snapshot", "snapshot_of"]
