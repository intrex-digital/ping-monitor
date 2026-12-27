"""Ingestion of completed probes and the queue that feeds it.

`IngestionService` is the transactional unit: insert raw samples idempotently, then recompute
exactly the 1-minute and 1-hour buckets that received new rows. `IngestionWriter` is the async queue
in front of it, with a bounded buffer and a one-second/1,000-row flush policy.

Target-state evaluation and health events are deliberately not here; the v2 evaluator in TASK-068
owns those decisions.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

from sqlalchemy import Table
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import ProbeSample
from app.monitor.probe_worker import ProbeOutcome
from app.monitor.rollups import (
    HOUR,
    SEAL_GRACE,
    Bucket,
    RollupBuilder,
    hour_bucket,
    minute_bucket,
)
from app.network.results import PingOutcome

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_CAPACITY = 50_000
DEFAULT_BATCH_SIZE = 1_000
DEFAULT_FLUSH_SECONDS = 1.0
DEFAULT_SEAL_SECONDS = 60.0


@dataclass(frozen=True, slots=True)
class IngestedSample:
    """One row destined for `probe_samples`."""

    target_id: int
    worker_id: int
    ts: datetime
    status: int
    rtt_us: int | None = None
    dns_lookup_us: int | None = None
    ttl: int | None = None
    icmp_type: int | None = None
    icmp_code: int | None = None
    error_detail: str | None = None

    @classmethod
    def from_outcome(cls, outcome: ProbeOutcome) -> IngestedSample:
        result = outcome.result
        if result.outcome is PingOutcome.REPLY and result.rtt_ms is not None:
            status = 0
            rtt_us: int | None = int(float(result.rtt_ms) * 1000 + 0.5)
        elif result.outcome is PingOutcome.REPLY:
            status = 2
            rtt_us = None
        elif result.outcome is PingOutcome.TIMEOUT:
            status = 1
            rtt_us = None
        else:
            status = 2
            rtt_us = None

        error = result.error
        if status == 2 and error is None and result.outcome is PingOutcome.REPLY:
            error = "reply without an RTT"
        return cls(
            target_id=outcome.target.id,
            worker_id=outcome.worker_id,
            ts=outcome.started_at,
            status=status,
            rtt_us=rtt_us,
            dns_lookup_us=result.dns_lookup_us,
            ttl=result.ttl,
            icmp_type=result.icmp_type,
            icmp_code=result.icmp_code,
            error_detail=None if error is None else error[:128],
        )

    def row(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "worker_id": self.worker_id,
            "ts": self.ts,
            "status": self.status,
            "rtt_us": self.rtt_us,
            "dns_lookup_us": self.dns_lookup_us,
            "ttl": self.ttl,
            "icmp_type": self.icmp_type,
            "icmp_code": self.icmp_code,
            "error_detail": self.error_detail,
        }


@dataclass(frozen=True, slots=True)
class Ingested:
    """What one batch inserted and which buckets it rebuilt."""

    inserted: int
    duplicates: int
    minutes: int
    hours: int


class IngestionService:
    """Insert a batch and rebuild the affected rollups in the caller's transaction."""

    async def ingest(
        self,
        session: AsyncSession,
        samples: Sequence[IngestedSample],
        *,
        now: datetime | None = None,
    ) -> Ingested:
        if not samples:
            return Ingested(inserted=0, duplicates=0, minutes=0, hours=0)

        await self._ensure_sample_partitions(session, samples)
        rows = [sample.row() for sample in samples]
        table = cast(Table, ProbeSample.__table__)
        statement = (
            pg_insert(table)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["target_id", "worker_id", "ts"])
            .returning(table.c.target_id, table.c.worker_id, table.c.ts)
        )
        inserted_rows = (await session.execute(statement)).all()
        if not inserted_rows:
            return Ingested(inserted=0, duplicates=len(rows), minutes=0, hours=0)

        minute_buckets = {Bucket(row[0], row[1], minute_bucket(row[2])) for row in inserted_rows}
        hour_buckets = {Bucket(row[0], row[1], hour_bucket(row[2])) for row in inserted_rows}
        await self._ensure_rollup_partitions(session, minute_buckets, hour_buckets)

        builder = RollupBuilder(session)
        await builder.rebuild_minutes(sorted(minute_buckets, key=_bucket_key))

        moment = (now or datetime.now(UTC)).astimezone(UTC)
        open_hours = [
            bucket for bucket in hour_buckets if bucket.bucket_start + HOUR + SEAL_GRACE > moment
        ]
        closed_hours = [
            bucket for bucket in hour_buckets if bucket.bucket_start + HOUR + SEAL_GRACE <= moment
        ]
        await builder.rebuild_hours(sorted(open_hours, key=_bucket_key), seal=False)
        await builder.rebuild_hours(sorted(closed_hours, key=_bucket_key), seal=True)

        return Ingested(
            inserted=len(inserted_rows),
            duplicates=len(rows) - len(inserted_rows),
            minutes=len(minute_buckets),
            hours=len(hour_buckets),
        )

    @staticmethod
    async def _ensure_sample_partitions(
        session: AsyncSession, samples: Sequence[IngestedSample]
    ) -> None:
        days = {sample.ts.astimezone(UTC).date() for sample in samples}
        for day in days:
            await _ensure_partition(session, "create_probe_samples_partition", day)

    @staticmethod
    async def _ensure_rollup_partitions(
        session: AsyncSession,
        minutes: Iterable[Bucket],
        hours: Iterable[Bucket],
    ) -> None:
        for day in {bucket.bucket_start.astimezone(UTC).date() for bucket in minutes}:
            await _ensure_partition(session, "create_probe_rollups_1m_partition", day)
        for month in {
            bucket.bucket_start.astimezone(UTC).date().replace(day=1) for bucket in hours
        }:
            await _ensure_partition(session, "create_probe_rollups_1h_partition", month)


def _bucket_key(bucket: Bucket) -> tuple[int, int, datetime]:
    return bucket.target_id, bucket.worker_id, bucket.bucket_start


async def _ensure_partition(session: AsyncSession, function: str, value: date) -> None:
    from sqlalchemy import text

    await session.execute(text(f"SELECT {function}(:value)"), {"value": value})


class IngestionWriter:
    """Bounded queue and background flusher for completed probes."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        queue_capacity: int = DEFAULT_QUEUE_CAPACITY,
        batch_size: int = DEFAULT_BATCH_SIZE,
        flush_seconds: float = DEFAULT_FLUSH_SECONDS,
        seal_seconds: float = DEFAULT_SEAL_SECONDS,
    ) -> None:
        if queue_capacity < 1 or batch_size < 1:
            raise ValueError("the queue and batch sizes must be positive")
        if flush_seconds <= 0 or seal_seconds <= 0:
            raise ValueError("the flush and seal intervals must be positive")

        self._session_factory = session_factory
        self._queue: asyncio.Queue[IngestedSample] = asyncio.Queue(queue_capacity)
        self._capacity = queue_capacity
        self._batch_size = min(batch_size, queue_capacity)
        self._flush_seconds = flush_seconds
        self._seal_seconds = seal_seconds
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._dropped = 0
        self._failed_flushes = 0
        self._last_flush_success_at: datetime | None = None
        self._last_flush_error: str | None = None
        self._retry_batches: deque[list[IngestedSample]] = deque()
        self._last_seal = 0.0
        self._first_seal = True

    @property
    def dropped(self) -> int:
        return self._dropped

    @property
    def failed_flushes(self) -> int:
        return self._failed_flushes

    @property
    def last_flush_success_at(self) -> datetime | None:
        return self._last_flush_success_at

    @property
    def last_flush_error(self) -> str | None:
        return self._last_flush_error

    def __len__(self) -> int:
        return self._queue.qsize() + sum(len(batch) for batch in self._retry_batches)

    def enqueue(self, outcome: ProbeOutcome) -> bool:
        """Queue one result; when full, drop the oldest and count it."""
        sample = IngestedSample.from_outcome(outcome)
        try:
            self._queue.put_nowait(sample)
            return True
        except asyncio.QueueFull:
            try:
                self._queue.get_nowait()
                self._dropped += 1
            except asyncio.QueueEmpty:
                pass
            try:
                self._queue.put_nowait(sample)
            except asyncio.QueueFull:
                self._dropped += 1
                return False
            return True

    async def start(self) -> None:
        if self._task is None:
            self._stop.clear()
            self._task = asyncio.create_task(self._run(), name="poll-ingestion")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            await self._task
            self._task = None
        if len(self):
            logger.error(
                "probe ingestion stopped with %d sample(s) still queued after failed flushes",
                len(self),
            )

    async def flush(self, samples: Sequence[IngestedSample]) -> Ingested:
        """Write one batch in a short transaction."""
        async with session_scope(self._session_factory) as session:
            return await IngestionService().ingest(session, samples)

    async def _run(self) -> None:
        while not self._stop.is_set():
            if self._retry_batches:
                batch = self._retry_batches.popleft()
            else:
                try:
                    first = await asyncio.wait_for(self._queue.get(), timeout=self._flush_seconds)
                except TimeoutError:
                    await self._seal_if_due()
                    continue

                batch = [first]
                while len(batch) < self._batch_size:
                    try:
                        batch.append(self._queue.get_nowait())
                    except asyncio.QueueEmpty:
                        break

            await self._flush_with_retry(batch)
            await self._seal_if_due()

    async def _flush_with_retry(self, batch: Sequence[IngestedSample]) -> None:
        delay = 0.5
        while not self._stop.is_set():
            try:
                await self.flush(batch)
                self._last_flush_success_at = datetime.now(UTC)
                self._last_flush_error = None
                return
            except Exception as error:
                self._failed_flushes += 1
                self._last_flush_error = str(error)
                logger.exception("probe ingestion failed; retrying in %.1fs", delay)
                if self._stop.is_set():
                    self._retry_batches.appendleft(list(batch))
                    return
                await asyncio.sleep(delay)
                delay = min(delay * 2, 10.0)
        self._retry_batches.appendleft(list(batch))

    async def _seal_if_due(self) -> None:
        now = asyncio.get_running_loop().time()
        if now - self._last_seal < self._seal_seconds:
            return
        self._last_seal = now
        try:
            async with session_scope(self._session_factory) as session:
                lookback = timedelta(days=7) if self._first_seal else timedelta(hours=2)
                await RollupBuilder(session).seal_due(now=datetime.now(UTC), lookback=lookback)
            self._first_seal = False
        except Exception:
            logger.exception("sealing closed probe hours failed")


__all__ = [
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_FLUSH_SECONDS",
    "DEFAULT_QUEUE_CAPACITY",
    "DEFAULT_SEAL_SECONDS",
    "Ingested",
    "IngestedSample",
    "IngestionService",
    "IngestionWriter",
]
