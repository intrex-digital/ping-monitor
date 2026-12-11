"""Recording up and down events.

A host going down opens an event; the reply that brings it back closes it. Which hosts already have
an open event is held in memory and loaded from the database at start up, so a restart in the middle
of an outage continues that outage instead of starting a second one.
"""

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import Host
from app.monitor.state import HostState, Transition
from app.repositories import StatusEventRepository

logger = logging.getLogger(__name__)

DEFAULT_MAX_BUFFER = 10_000


class EventKind(StrEnum):
    """Whether an outage started or ended."""

    OPEN = "open"
    CLOSE = "close"


@dataclass(frozen=True, slots=True)
class EventIntent:
    """A change to record in the up and down log."""

    kind: EventKind
    host_id: int
    at: datetime


class PersistEvents(Protocol):
    """Writes one batch of event intents."""

    async def __call__(self, batch: Sequence[EventIntent]) -> int: ...


class EventRecorder:
    """Turns state transitions into up and down events."""

    def __init__(
        self,
        persist: PersistEvents,
        *,
        open_hosts: Iterable[int] = (),
        max_buffer: int = DEFAULT_MAX_BUFFER,
    ) -> None:
        self._persist = persist
        self._open_hosts: set[int] = set(open_hosts)
        self._buffer: deque[EventIntent] = deque()
        self._max_buffer = max_buffer
        self._dropped = 0
        self._write_failures = 0

    @property
    def open_hosts(self) -> frozenset[int]:
        """The hosts that currently have an outage in progress."""
        return frozenset(self._open_hosts)

    @property
    def pending(self) -> int:
        """How many events are waiting to be written."""
        return len(self._buffer)

    @property
    def dropped(self) -> int:
        """How many events were dropped because the buffer was full."""
        return self._dropped

    @property
    def write_failures(self) -> int:
        """How many flushes have failed in a row."""
        return self._write_failures

    def submit(self, transition: Transition) -> None:
        """Record the event a transition implies, if it implies one.

        Suspect never reaches the log: the interface shows it as Up, and only a real change between
        Up and Down is an outage.
        """
        if transition.current is HostState.DOWN:
            if transition.host_id in self._open_hosts:
                return
            self._open_hosts.add(transition.host_id)
            self._enqueue(EventIntent(EventKind.OPEN, transition.host_id, transition.at))
            return

        if transition.current is HostState.UP and transition.previous is HostState.DOWN:
            if transition.host_id not in self._open_hosts:
                return
            self._open_hosts.discard(transition.host_id)
            self._enqueue(EventIntent(EventKind.CLOSE, transition.host_id, transition.at))

    def forget_host(self, host_id: int) -> None:
        """Forget a deleted host, and drop anything queued for it.

        A deleted host may have an open outage row that the foreign key cascade removed. Keeping it
        in the open set would make a later recovery search for an event that no longer exists.
        """
        self._open_hosts.discard(host_id)
        kept = deque(intent for intent in self._buffer if intent.host_id != host_id)
        if len(kept) != len(self._buffer):
            self._buffer = kept

    async def flush(self) -> int:
        """Write the queued events and return how many were written."""
        if not self._buffer:
            return 0

        batch = list(self._buffer)
        self._buffer.clear()

        written = 0
        try:
            written = await self._persist(batch)
        except Exception as error:
            self._write_failures += 1
            self._requeue(batch[written:])
            logger.warning(
                "could not write %d status events, keeping them for the next attempt: %s",
                len(batch) - written,
                error,
            )
            return written

        if self._write_failures:
            logger.info(
                "status event writes are working again after %d failures", self._write_failures
            )
        self._write_failures = 0
        return written

    async def run(self, stop: asyncio.Event, *, interval_seconds: float = 1.0) -> None:
        """Flush once per interval until `stop` is set."""
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
            await self.flush()

        await self.flush()

    def _enqueue(self, intent: EventIntent) -> None:
        if len(self._buffer) >= self._max_buffer:
            self._buffer.popleft()
            self._dropped += 1
            logger.warning("the event buffer is full, %d events dropped", self._dropped)
        self._buffer.append(intent)

    def _requeue(self, intents: Sequence[EventIntent]) -> None:
        if not intents:
            return

        self._buffer.extendleft(reversed(intents))

        overflow = len(self._buffer) - self._max_buffer
        if overflow > 0:
            for _ in range(overflow):
                self._buffer.popleft()
            self._dropped += overflow
            logger.warning("dropped %d status events because the buffer is full", overflow)


def repository_event_persister(
    session_factory: async_sessionmaker[AsyncSession],
) -> PersistEvents:
    """A persister that writes through the status event repository."""

    async def persist(batch: Sequence[EventIntent]) -> int:
        # A deleted host takes its events with it (the foreign key cascades). Filtering here keeps a
        # restart-safe recorder from retrying an event for a host that is gone.
        ids = {intent.host_id for intent in batch}
        async with session_scope(session_factory) as session:
            existing = set(
                (await session.execute(select(Host.id).where(Host.id.in_(ids)))).scalars()
            )
            repository = StatusEventRepository(session)
            for intent in batch:
                if intent.host_id not in existing:
                    continue
                if intent.kind is EventKind.OPEN:
                    await repository.open(intent.host_id, down_at=intent.at)
                else:
                    await repository.close_open(intent.host_id, up_at=intent.at)
        return len(batch)

    return persist


async def load_open_hosts(session_factory: async_sessionmaker[AsyncSession]) -> set[int]:
    """The hosts with an outage in progress, which is how a restart resumes an open outage."""
    async with session_scope(session_factory) as session:
        events = await StatusEventRepository(session).list_open()
        return {event.host_id for event in events}


__all__ = [
    "EventIntent",
    "EventKind",
    "EventRecorder",
    "PersistEvents",
    "load_open_hosts",
    "repository_event_persister",
]
