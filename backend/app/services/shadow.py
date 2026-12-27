"""Compare legacy outage transitions with the v2 health history without changing either."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope


@dataclass(frozen=True, slots=True)
class ShadowRow:
    target_id: int
    name: str
    legacy_outages: int
    v2_outages: int
    legacy_down_seconds: float
    v2_down_seconds: float


@dataclass(frozen=True, slots=True)
class ShadowReport:
    start: datetime
    end: datetime
    rows: list[ShadowRow]
    mismatches: int


class ShadowComparisonService:
    """Read-only comparison used before incidents are switched on."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def compare(self, *, days: int = 7, now: datetime | None = None) -> ShadowReport:
        end = (now or datetime.now(UTC)).astimezone(UTC)
        start = end - timedelta(days=days)
        async with session_scope(self._session_factory) as session:
            targets = (
                await session.execute(
                    text(
                        "SELECT t.id, t.legacy_host_id, t.name, t.host_or_ip, h.address, "
                        "t.enabled, h.enabled, t.site, h.group_name, t.notes, h.notes "
                        "FROM targets t JOIN hosts h ON h.id = t.legacy_host_id "
                        "WHERE t.protocol = 'icmp' ORDER BY t.id"
                    )
                )
            ).all()
            rows: list[ShadowRow] = []
            mismatches = 0
            for (
                target_id,
                host_id,
                name,
                target_address,
                host_address,
                target_enabled,
                host_enabled,
                target_site,
                host_group,
                target_notes,
                host_notes,
            ) in targets:
                legacy = await self._legacy(session, host_id, start, end)
                v2 = await self._v2(session, target_id, start, end)
                if (
                    legacy[0] != v2[0]
                    or abs(legacy[1] - v2[1]) > 1.0
                    or target_address != host_address
                    or target_enabled != host_enabled
                    or target_site != host_group
                    or target_notes != host_notes
                ):
                    mismatches += 1
                rows.append(
                    ShadowRow(
                        target_id=target_id,
                        name=name,
                        legacy_outages=legacy[0],
                        v2_outages=v2[0],
                        legacy_down_seconds=legacy[1],
                        v2_down_seconds=v2[1],
                    )
                )
        return ShadowReport(start=start, end=end, rows=rows, mismatches=mismatches)

    @staticmethod
    async def _legacy(
        session: AsyncSession, target_id: int, start: datetime, end: datetime
    ) -> tuple[int, float]:
        rows = (
            await session.execute(
                text(
                    "SELECT down_at, up_at FROM status_events "
                    "WHERE host_id = :target AND down_at < :end "
                    "AND (up_at IS NULL OR up_at > :start)"
                ),
                {"target": target_id, "start": start, "end": end},
            )
        ).all()
        seconds = 0.0
        for down_at, up_at in rows:
            from_time = max(down_at, start)
            to_time = min(up_at or end, end)
            seconds += max((to_time - from_time).total_seconds(), 0.0)
        return len(rows), seconds

    @staticmethod
    async def _v2(
        session: AsyncSession, target_id: int, start: datetime, end: datetime
    ) -> tuple[int, float]:
        rows = (
            await session.execute(
                text(
                    "SELECT at, to_state FROM target_health_events "
                    "WHERE target_id = :target AND worker_id = 1 AND at < :end "
                    "AND to_state IN ('down','up') AND (at >= :start OR id = ("
                    "SELECT prior.id FROM target_health_events prior "
                    "WHERE prior.target_id = :target AND prior.worker_id = 1 "
                    "AND prior.to_state IN ('down','up') AND prior.at < :start "
                    "ORDER BY prior.at DESC, prior.id DESC LIMIT 1)) "
                    "ORDER BY at"
                ),
                {"target": target_id, "start": start, "end": end},
            )
        ).all()
        outages = sum(1 for _at, state in rows if state == "down")
        down_since: datetime | None = None
        seconds = 0.0
        for at, state in rows:
            if state == "down" and down_since is None:
                down_since = max(at, start)
            elif state == "up" and down_since is not None:
                seconds += max((at - down_since).total_seconds(), 0.0)
                down_since = None
        if down_since is not None:
            seconds += max((end - down_since).total_seconds(), 0.0)
        return outages, seconds


__all__ = ["ShadowComparisonService", "ShadowReport", "ShadowRow"]
