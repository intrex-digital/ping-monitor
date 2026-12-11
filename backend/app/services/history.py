"""Statistics and the up and down log.

The numbers PRD.md asks for come from the raw results: TX is how many were sent, RX how many were
answered, loss is what is left over, and the latency range comes from the replies. A year of hourly
summaries exists for older data (TASK-015), but the windows offered here all sit inside the seven
days of raw results.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories import HostRepository, PingResultRepository, StatusEventRepository
from app.repositories.ping_results import DEFAULT_BUCKETS

#: The windows the interface offers, matching TASK-027.
RANGES: Final[dict[str, timedelta]] = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
}
DEFAULT_RANGE: Final = "24h"


class RangeNotAvailableError(Exception):
    """A window the interface does not offer."""


@dataclass(frozen=True, slots=True)
class HostStatistics:
    """Everything the statistics block shows for one host."""

    host_id: int
    start: datetime
    end: datetime
    sent: int
    received: int
    success_percent: float
    loss_percent: float
    min_rtt_ms: float | None
    avg_rtt_ms: float | None
    max_rtt_ms: float | None


@dataclass(frozen=True, slots=True)
class LatencyPointRead:
    """One point on the latency chart."""

    sent_at: datetime
    outcome: str
    rtt_ms: float | None


@dataclass(frozen=True, slots=True)
class EventRead:
    """One line of the up and down log, with how long the outage lasted."""

    id: int
    host_id: int
    host_name: str
    down_at: datetime
    up_at: datetime | None
    duration_seconds: float | None


def window_for(range_key: str, now: datetime | None = None) -> tuple[datetime, datetime]:
    """The start and end of a named window."""
    span = RANGES.get(range_key)
    if span is None:
        raise RangeNotAvailableError(f"{range_key!r} is not one of {', '.join(RANGES)}")

    end = now if now is not None else datetime.now(UTC)
    return end - span, end


class HistoryService:
    """Reads the statistics and the log."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def statistics(
        self, host_id: int, *, range_key: str = DEFAULT_RANGE, now: datetime | None = None
    ) -> HostStatistics:
        """TX, RX, success, loss and the latency range for one host."""
        start, end = window_for(range_key, now)

        async with session_scope(self._session_factory) as session:
            summary = await PingResultRepository(session).summary_between(
                host_id, start=start, end=end
            )

        sent = summary.sent
        received = summary.received
        success = (received / sent * 100) if sent else 0.0

        return HostStatistics(
            host_id=host_id,
            start=start,
            end=end,
            sent=sent,
            received=received,
            success_percent=round(success, 2),
            loss_percent=round(100 - success if sent else 0.0, 2),
            min_rtt_ms=summary.min_rtt_ms,
            avg_rtt_ms=None if summary.avg_rtt_ms is None else round(summary.avg_rtt_ms, 2),
            max_rtt_ms=summary.max_rtt_ms,
        )

    async def latency(
        self,
        host_id: int,
        *,
        range_key: str = DEFAULT_RANGE,
        limit: int = DEFAULT_BUCKETS,
        now: datetime | None = None,
    ) -> list[LatencyPointRead]:
        """The points of the latency chart, aggregated over the whole window."""
        start, end = window_for(range_key, now)

        async with session_scope(self._session_factory) as session:
            points = await PingResultRepository(session).latency_between(
                host_id, start=start, end=end, limit=limit
            )

        return [
            LatencyPointRead(sent_at=point.sent_at, outcome=point.outcome, rtt_ms=point.rtt_ms)
            for point in points
        ]

    async def events(
        self,
        *,
        host_id: int | None = None,
        open_only: bool | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 200,
        now: datetime | None = None,
    ) -> list[EventRead]:
        """The up and down log, with the duration of each outage."""
        current = now if now is not None else datetime.now(UTC)

        async with session_scope(self._session_factory) as session:
            events = await StatusEventRepository(session).list_filtered(
                host_id=host_id,
                open_only=open_only,
                start=start,
                end=end,
                limit=limit,
            )
            names = {host.id: host.name for host in await HostRepository(session).list_all()}

        entries: list[EventRead] = []
        for event in events:
            # An outage that is still running is measured to now, so the log never shows a blank
            # duration for the host that is down right now.
            finished = event.up_at if event.up_at is not None else current
            entries.append(
                EventRead(
                    id=event.id,
                    host_id=event.host_id,
                    host_name=names.get(event.host_id, str(event.host_id)),
                    down_at=event.down_at,
                    up_at=event.up_at,
                    duration_seconds=round((finished - event.down_at).total_seconds(), 1),
                )
            )

        return entries


__all__ = [
    "DEFAULT_RANGE",
    "RANGES",
    "EventRead",
    "HistoryService",
    "HostStatistics",
    "LatencyPointRead",
    "RangeNotAvailableError",
    "window_for",
]
