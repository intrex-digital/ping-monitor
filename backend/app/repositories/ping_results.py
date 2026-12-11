"""The ping_results table.

The monitor engine inserts in batches once a second, so the batch insert here takes a sequence and
sends one statement. The chart reads a fixed number of buckets rather than every raw row: a 7-day
window at a 5-second interval is 120,000 rows for one host, which is both too many to draw and too
many to send.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Select, delete, func, insert, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PingHourly, PingRecord

#: How many points a chart gets, whatever window it asks for.
DEFAULT_BUCKETS: Final = 300


@dataclass(frozen=True, slots=True)
class NewPingResult:
    """One result waiting to be written."""

    host_id: int
    sent_at: datetime
    outcome: str
    rtt_ms: float | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PingSummary:
    """What a window of results adds up to."""

    sent: int
    received: int
    min_rtt_ms: float | None
    avg_rtt_ms: float | None
    max_rtt_ms: float | None


@dataclass(frozen=True, slots=True)
class LatencyPoint:
    """One point on the latency chart."""

    sent_at: datetime
    outcome: str
    rtt_ms: float | None


def bucket_width_seconds(start: datetime, end: datetime, buckets: int) -> float:
    """The width of one chart bucket, in seconds, with a one-second floor.

    A window shorter than `buckets` seconds would otherwise ask PostgreSQL for a zero-width bucket.
    """
    if buckets < 1:
        raise ValueError("at least one bucket is needed")

    span = max((end - start).total_seconds(), 1.0)
    return max(span / buckets, 1.0)


def latency_bucket_statement(
    host_id: int, *, start: datetime, end: datetime, limit: int = DEFAULT_BUCKETS
) -> Select[Any]:
    """The aggregation behind a latency chart.

    `make_interval` takes its parts positionally in PostgreSQL; the named `secs =>` form is not
    something SQLAlchemy's `func` can build, which is why the bucket width is passed as the seventh
    argument. Building the statement here (rather than inside the async method) lets a unit test
    compile it without a database.
    """
    width = bucket_width_seconds(start, end, limit)
    bucket = func.date_bin(
        func.make_interval(0, 0, 0, 0, 0, 0, literal(width)),
        PingRecord.sent_at,
        literal(start, type_=PingRecord.sent_at.type),
    ).label("bucket")

    return (
        select(
            bucket,
            func.count().label("sent"),
            func.count().filter(PingRecord.outcome == "reply").label("received"),
            func.avg(PingRecord.rtt_ms).label("avg_rtt"),
        )
        .where(PingRecord.host_id == host_id)
        .where(PingRecord.sent_at >= start)
        .where(PingRecord.sent_at < end)
        .group_by(bucket)
        .order_by(bucket)
    )


class PingResultRepository:
    """Writes and reads raw ping results."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_many(self, results: Sequence[NewPingResult]) -> int:
        """Insert a batch and return how many rows were written."""
        if not results:
            return 0

        rows = [
            {
                "host_id": result.host_id,
                "sent_at": result.sent_at,
                "outcome": result.outcome,
                "rtt_ms": result.rtt_ms,
                "error": result.error,
            }
            for result in results
        ]
        await self._session.execute(insert(PingRecord), rows)
        return len(rows)

    async def recent(self, host_id: int, *, limit: int = 100) -> Sequence[PingRecord]:
        """The newest results for one host, newest first."""
        statement = (
            select(PingRecord)
            .where(PingRecord.host_id == host_id)
            .order_by(PingRecord.sent_at.desc())
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return result.scalars().all()

    async def summary_between(self, host_id: int, *, start: datetime, end: datetime) -> PingSummary:
        """TX, RX and the latency range for a window."""
        statement = (
            select(
                func.count().label("sent"),
                func.count().filter(PingRecord.outcome == "reply").label("received"),
                func.min(PingRecord.rtt_ms).label("min_rtt"),
                func.avg(PingRecord.rtt_ms).label("avg_rtt"),
                func.max(PingRecord.rtt_ms).label("max_rtt"),
            )
            .where(PingRecord.host_id == host_id)
            .where(PingRecord.sent_at >= start)
            .where(PingRecord.sent_at < end)
        )
        row = (await self._session.execute(statement)).one()

        return PingSummary(
            sent=int(row.sent),
            received=int(row.received),
            min_rtt_ms=None if row.min_rtt is None else float(row.min_rtt),
            avg_rtt_ms=None if row.avg_rtt is None else float(row.avg_rtt),
            max_rtt_ms=None if row.max_rtt is None else float(row.max_rtt),
        )

    async def latency_between(
        self, host_id: int, *, start: datetime, end: datetime, limit: int = DEFAULT_BUCKETS
    ) -> Sequence[LatencyPoint]:
        """The points of a latency chart, oldest first.

        The window is divided into at most `limit` buckets and each bucket is averaged, so a 24-hour
        or 7-day chart still covers the whole window instead of the newest few minutes. A bucket
        with no reply is reported as a failure, which the chart draws as a gap with a marker.
        """
        statement = latency_bucket_statement(host_id, start=start, end=end, limit=limit)
        rows = (await self._session.execute(statement)).all()

        points: list[LatencyPoint] = []
        for row in rows:
            replied = int(row.received) > 0
            points.append(
                LatencyPoint(
                    sent_at=row.bucket,
                    outcome="reply" if replied else "timeout",
                    rtt_ms=None if row.avg_rtt is None else round(float(row.avg_rtt), 2),
                )
            )
        return points

    async def count_between(
        self, host_id: int, *, start: datetime, end: datetime
    ) -> tuple[int, int]:
        """Sent and received counts in a window, which is where TX and RX start.

        Queries on this table must filter by time, so the window is required rather than optional.
        The counting happens in the database rather than in Python, because a day of one host's
        results runs to tens of thousands of rows.
        """
        statement = (
            select(
                func.count().label("sent"),
                func.count().filter(PingRecord.outcome == "reply").label("received"),
            )
            .where(PingRecord.host_id == host_id)
            .where(PingRecord.sent_at >= start)
            .where(PingRecord.sent_at < end)
        )
        result = await self._session.execute(statement)
        sent, received = result.one()
        return int(sent), int(received)

    async def delete_for_host(self, host_id: int) -> None:
        """Remove a host's raw results and hourly summaries, as its Reset action does."""
        await self._session.execute(delete(PingRecord).where(PingRecord.host_id == host_id))
        await self._session.execute(delete(PingHourly).where(PingHourly.host_id == host_id))

    async def delete_all(self) -> None:
        """Remove every result and summary. TRUNCATE keeps a Reset All quick on a large table."""
        await self._session.execute(text("TRUNCATE TABLE ping_results, ping_hourly"))
