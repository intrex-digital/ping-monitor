"""Writing ping results in batches, without letting the database stop the pinging.

The engine hands results here and never waits for a write. A flush happens once a second, and
if the database is stopped the results wait in a bounded buffer instead of being lost or
blocking the pinger: when the buffer is full the oldest are dropped and the loss is logged.
"""

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories import NewPingResult, PingResultRepository

logger = logging.getLogger(__name__)

#: At 500 hosts every 5 seconds this is about 1.4 hours of results, which is plenty of room for a
#: database restart without dropping anything.
DEFAULT_MAX_BUFFER = 100_000
DEFAULT_BATCH_SIZE = 1_000


@dataclass(frozen=True, slots=True)
class PendingResult:
    """One ping result on its way to the database."""

    host_id: int
    sent_at: datetime
    outcome: str
    rtt_ms: float | None = None
    error: str | None = None


class PersistResults(Protocol):
    """Writes one batch of results and reports how many rows were stored."""

    async def __call__(self, batch: Sequence[PendingResult]) -> int: ...


class BatchWriter:
    """Buffers ping results and writes them in batches."""

    def __init__(
        self,
        persist: PersistResults,
        *,
        max_buffer: int = DEFAULT_MAX_BUFFER,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> None:
        if max_buffer < 1:
            raise ValueError("the buffer limit must be at least 1")
        if batch_size < 1:
            raise ValueError("the batch size must be at least 1")

        self._persist = persist
        self._max_buffer = max_buffer
        self._batch_size = batch_size
        self._buffer: deque[PendingResult] = deque()
        self._dropped = 0
        self._write_failures = 0

    @property
    def pending(self) -> int:
        """How many results are waiting to be written."""
        return len(self._buffer)

    @property
    def dropped(self) -> int:
        """How many results have been thrown away because the buffer was full."""
        return self._dropped

    @property
    def write_failures(self) -> int:
        """How many flushes have failed in a row. Zero means the last flush worked."""
        return self._write_failures

    def submit(self, result: PendingResult) -> None:
        """Queue a result. This never blocks and never raises."""
        if len(self._buffer) >= self._max_buffer:
            self._buffer.popleft()
            self._dropped += 1
            if self._dropped == 1 or self._dropped % 1_000 == 0:
                logger.warning(
                    "the result buffer is full at %d, so %d results have been dropped",
                    self._max_buffer,
                    self._dropped,
                )

        self._buffer.append(result)

    async def flush(self) -> int:
        """Write what is buffered and return how many rows were stored.

        A failure is logged and the unwritten results are put back, so a database that is down costs
        nothing but delayed writes.
        """
        if not self._buffer:
            return 0

        batch = list(self._buffer)
        self._buffer.clear()

        written = 0
        try:
            for start in range(0, len(batch), self._batch_size):
                chunk = batch[start : start + self._batch_size]
                written += await self._persist(chunk)
        except Exception as error:
            self._write_failures += 1
            self._requeue(batch[written:])
            logger.warning(
                "could not write %d ping results, keeping them for the next attempt: %s",
                len(batch) - written,
                error,
            )
            return written

        if self._write_failures:
            logger.info(
                "ping result writes are working again after %d failures", self._write_failures
            )
        self._write_failures = 0
        return written

    async def run(self, stop: asyncio.Event, *, interval_seconds: float = 1.0) -> None:
        """Flush once per interval until `stop` is set, then flush what is left."""
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
            await self.flush()

        await self.flush()

    def _requeue(self, rows: Sequence[PendingResult]) -> None:
        if not rows:
            return

        self._buffer.extendleft(reversed(rows))

        overflow = len(self._buffer) - self._max_buffer
        if overflow > 0:
            for _ in range(overflow):
                self._buffer.popleft()
            self._dropped += overflow
            logger.warning(
                "dropped %d buffered ping results because the buffer limit is %d",
                overflow,
                self._max_buffer,
            )


def repository_persister(
    session_factory: async_sessionmaker[AsyncSession],
) -> PersistResults:
    """A persister that writes through the ping result repository."""

    async def persist(batch: Sequence[PendingResult]) -> int:
        rows = [
            NewPingResult(
                host_id=result.host_id,
                sent_at=result.sent_at,
                outcome=result.outcome,
                rtt_ms=result.rtt_ms,
                error=result.error,
            )
            for result in batch
        ]

        async with session_scope(session_factory) as session:
            return await PingResultRepository(session).add_many(rows)

    return persist


__all__ = [
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_MAX_BUFFER",
    "BatchWriter",
    "PendingResult",
    "PersistResults",
    "repository_persister",
]
