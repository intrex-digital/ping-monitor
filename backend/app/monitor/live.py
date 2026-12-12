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
    """What one host is doing right now, and the counters the dashboard grid shows."""

    host_id: int
    state: str
    rtt_ms: float | None
    failures: int
    #: Packet loss over the last five minutes, which drives the loss-based warning in DESIGN.md.
    loss_percent: float = 0.0
    #: When the displayed state began, for the Status Duration column.
    state_since: datetime | None = None
    #: Totals since the engine started or since the last reset.
    sent: int = 0
    received: int = 0
    #: The same counters for the last ten minutes.
    sent_10m: int = 0
    received_10m: int = 0
    loss_10m: float = 0.0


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
                    "state_since": (
                        None if status.state_since is None else status.state_since.isoformat()
                    ),
                    "sent": status.sent,
                    "received": status.received,
                    "sent_10m": status.sent_10m,
                    "received_10m": status.received_10m,
                    "loss_10m": status.loss_10m,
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
        """Yield every message published while the caller is watching.

        Tool runs produce a burst of lines and must not lose them to a one-slot queue the way a
        replaceable status snapshot can. A bounded buffer absorbs a normal traceroute/pathping run
        while still protecting a slow client from unbounded memory.
        """
        queue: asyncio.Queue[Message] = asyncio.Queue(maxsize=256)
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
