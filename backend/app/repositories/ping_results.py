"""The ping_results table.

The monitor engine inserts in batches once a second, so the batch insert here takes a sequence and
sends one statement.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PingRecord


@dataclass(frozen=True, slots=True)
class NewPingResult:
    """One result waiting to be written."""

    host_id: int
    sent_at: datetime
    outcome: str
    rtt_ms: float | None = None
    error: str | None = None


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
