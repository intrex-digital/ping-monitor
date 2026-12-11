"""Pushing live status and tool output to connected browsers.

The engine publishes once a second and the tools stream their results down the same channel. Each
subscriber has a one-slot queue: when a new message arrives and the old one has not been read, the
old one is dropped. A status snapshot is always complete, so a dropped one costs a second of
staleness; a tool run is watched as it happens, so a dropped line is visible rather than silent.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

Message = dict[str, Any]


@dataclass(frozen=True, slots=True)
class HostStatus:
    """What one host is doing right now."""

    host_id: int
    state: str
    rtt_ms: float | None
    failures: int
    #: Packet loss over the last five minutes, which drives the loss-based warning in DESIGN.md.
    loss_percent: float = 0.0


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Everything the dashboard needs in one message."""

    at: datetime
    hosts: tuple[HostStatus, ...]

    def as_message(self) -> Message:
        """The JSON shape the browser receives."""
        return {
            "type": "status",
            "at": self.at.isoformat(),
            "hosts": [
                {
                    "host_id": status.host_id,
                    "state": status.state,
                    "rtt_ms": status.rtt_ms,
                    "failures": status.failures,
                    "loss_percent": status.loss_percent,
                }
                for status in self.hosts
            ],
        }


class LiveHub:
    """Fan-out of messages to every connected browser."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[Message]] = set()

    @property
    def subscriber_count(self) -> int:
        """How many browsers are watching."""
        return len(self._subscribers)

    def publish(self, message: Message) -> None:
        """Hand a message to every subscriber, dropping anything they have not read."""
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(message)

    def publish_snapshot(self, snapshot: Snapshot) -> None:
        """Send a status snapshot."""
        self.publish(snapshot.as_message())

    def publish_tool(self, event: Message) -> None:
        """Send one event from a running network tool."""
        self.publish({"type": "tool", **event})

    async def subscribe(self) -> AsyncGenerator[Message, None]:
        """Yield every message published while the caller is watching."""
        queue: asyncio.Queue[Message] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers.discard(queue)


def snapshot_of(statuses: list[HostStatus]) -> Snapshot:
    """A snapshot stamped with the time it was taken."""
    return Snapshot(at=datetime.now(UTC), hosts=tuple(statuses))


__all__ = ["HostStatus", "LiveHub", "Message", "Snapshot", "snapshot_of"]
