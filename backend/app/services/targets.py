"""Version 2 target reads and management.

This service exposes canonical target configuration and state/telemetry to the target API and UI.
Route handlers reload the active target runner after configuration changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    Host,
    ProbeRollup1h,
    ProbeRollup1m,
    ProbeSample,
    ProbeWorker,
    Target,
    TargetState,
)
from app.schemas.targets import TargetWrite

LOCAL_WORKER_ID = 1


class TargetError(Exception):
    """A target operation was refused."""


class TargetNotFoundError(TargetError):
    pass


class TargetConflictError(TargetError):
    pass


class TargetInvalidError(TargetError):
    pass


@dataclass(frozen=True, slots=True)
class TargetSummaryData:
    target: Target
    state: TargetState | None
    loss_10m: float | None
    firing_incidents: int
    highest_severity: str | None


@dataclass(frozen=True, slots=True)
class SeriesPointData:
    bucket_start: datetime
    sent_count: int
    ok_count: int
    loss_pct: float
    rtt_avg_us: float | None
    rtt_p95_us: int | None
    rtt_p99_us: int | None
    jitter_us: int | None


class TargetService:
    """Read targets/states/rollups and manage target configuration."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        dual_write_legacy: bool = True,
    ) -> None:
        self._session_factory = session_factory
        self._dual_write_legacy = dual_write_legacy

    async def list_targets(self) -> list[TargetSummaryData]:
        async with session_scope(self._session_factory) as session:
            targets = list(
                (await session.execute(select(Target).order_by(Target.name, Target.id))).scalars()
            )
            states = {
                state.target_id: state
                for state in (
                    await session.execute(
                        select(TargetState).where(TargetState.worker_id == LOCAL_WORKER_ID)
                    )
                ).scalars()
            }
            loss = await self._loss_10m(session)
            incidents = await self._firing_incidents(session)
            return [
                TargetSummaryData(
                    target=target,
                    state=states.get(target.id),
                    loss_10m=loss.get(target.id),
                    firing_incidents=incidents.get(target.id, (0, None))[0],
                    highest_severity=incidents.get(target.id, (0, None))[1],
                )
                for target in targets
            ]

    async def get(self, target_id: int) -> Target:
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            if target is None:
                raise TargetNotFoundError(f"target {target_id} does not exist")
            return target

    async def state(self, target_id: int) -> TargetState | None:
        async with session_scope(self._session_factory) as session:
            return await session.get(TargetState, (target_id, LOCAL_WORKER_ID))

    async def samples(
        self, target_id: int, *, limit: int = 200, before: datetime | None = None
    ) -> list[ProbeSample]:
        async with session_scope(self._session_factory) as session:
            statement = select(ProbeSample).where(ProbeSample.target_id == target_id)
            if before is not None:
                statement = statement.where(ProbeSample.ts < before)
            statement = statement.order_by(ProbeSample.ts.desc()).limit(limit)
            rows = list((await session.execute(statement)).scalars())
            rows.reverse()
            return rows

    async def series(
        self, target_id: int, *, range_key: str = "24h", step: str | None = None
    ) -> list[SeriesPointData]:
        duration, default_step = _RANGE[range_key] if range_key in _RANGE else _RANGE["24h"]
        chosen = step or default_step
        now = datetime.now(UTC)
        since = now - duration
        async with session_scope(self._session_factory) as session:
            if chosen == "1h":
                rows_1h = (
                    await session.execute(
                        select(ProbeRollup1h)
                        .where(
                            ProbeRollup1h.target_id == target_id,
                            ProbeRollup1h.worker_id == LOCAL_WORKER_ID,
                            ProbeRollup1h.bucket_start >= since,
                        )
                        .order_by(ProbeRollup1h.bucket_start)
                    )
                ).scalars()
                return [
                    SeriesPointData(
                        bucket_start=row.bucket_start,
                        sent_count=row.sent_count,
                        ok_count=row.ok_count,
                        loss_pct=float(row.loss_pct),
                        rtt_avg_us=None if row.rtt_avg_us is None else float(row.rtt_avg_us),
                        rtt_p95_us=row.rtt_p95_us,
                        rtt_p99_us=row.rtt_p99_us,
                        jitter_us=row.jitter_us,
                    )
                    for row in rows_1h
                ]

            rows_1m = (
                await session.execute(
                    select(ProbeRollup1m)
                    .where(
                        ProbeRollup1m.target_id == target_id,
                        ProbeRollup1m.worker_id == LOCAL_WORKER_ID,
                        ProbeRollup1m.bucket_start >= since,
                    )
                    .order_by(ProbeRollup1m.bucket_start)
                )
            ).scalars()
            return [
                SeriesPointData(
                    bucket_start=row.bucket_start,
                    sent_count=row.sent_count,
                    ok_count=row.ok_count,
                    loss_pct=float(row.loss_pct),
                    rtt_avg_us=None if row.rtt_avg_us is None else float(row.rtt_avg_us),
                    rtt_p95_us=row.rtt_p95_us,
                    rtt_p99_us=row.rtt_p99_us,
                    jitter_us=row.jitter_us,
                )
                for row in rows_1m
            ]

    async def create(self, payload: TargetWrite) -> Target:
        async with session_scope(self._session_factory) as session:
            target = Target(**payload.model_dump())
            session.add(target)
            try:
                await session.flush()
            except IntegrityError as error:
                raise TargetConflictError("that target already exists") from error
            await session.refresh(target)
            return target

    async def update(self, target_id: int, changes: dict[str, Any]) -> Target:
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            if target is None:
                raise TargetNotFoundError(f"target {target_id} does not exist")
            for key, value in changes.items():
                setattr(target, key, value)
            if target.protocol == "icmp" and target.port is not None:
                raise TargetInvalidError("icmp targets must not have a port")
            if target.protocol in {"tcp", "udp"} and target.port is None:
                raise TargetInvalidError("tcp and udp targets need a port")
            try:
                await session.flush()
                if self._dual_write_legacy and target.legacy_host_id is not None:
                    host = await session.get(Host, target.legacy_host_id)
                    if host is not None:
                        host.name = target.name
                        host.address = target.host_or_ip
                        host.group_name = target.site
                        host.notes = target.notes
                        host.enabled = target.enabled
                await session.flush()
            except IntegrityError as error:
                raise TargetConflictError("that target already exists") from error
            await session.refresh(target)
            return target

    async def delete(self, target_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            if target is None:
                raise TargetNotFoundError(f"target {target_id} does not exist")
            legacy_host_id = target.legacy_host_id
            await session.execute(delete(AlertIncident).where(AlertIncident.target_id == target_id))
            await session.execute(
                update(AlertIncident)
                .where(AlertIncident.suppressed_by == target_id)
                .values(suppressed_by=None)
            )
            await session.delete(target)
            if legacy_host_id is not None:
                await session.flush()
                host = await session.get(Host, legacy_host_id)
                if host is not None:
                    await session.delete(host)

    async def workers(self) -> list[ProbeWorker]:
        async with session_scope(self._session_factory) as session:
            return list(
                (await session.execute(select(ProbeWorker).order_by(ProbeWorker.id))).scalars()
            )

    @staticmethod
    async def _loss_10m(session: AsyncSession) -> dict[int, float | None]:
        since = datetime.now(UTC) - timedelta(minutes=10)
        rows = (
            await session.execute(
                select(
                    ProbeRollup1m.target_id,
                    func.sum(ProbeRollup1m.sent_count),
                    func.sum(ProbeRollup1m.ok_count),
                )
                .where(
                    ProbeRollup1m.worker_id == LOCAL_WORKER_ID,
                    ProbeRollup1m.bucket_start >= since,
                )
                .group_by(ProbeRollup1m.target_id)
            )
        ).all()
        result: dict[int, float | None] = {}
        for target_id, sent, ok in rows:
            sent_count = int(sent or 0)
            result[target_id] = (
                None if sent_count == 0 else (sent_count - int(ok or 0)) / sent_count * 100.0
            )
        return result

    @staticmethod
    async def _firing_incidents(
        session: AsyncSession,
    ) -> dict[int, tuple[int, str | None]]:
        rows = (
            await session.execute(
                select(AlertIncident.target_id, AlertRule.severity)
                .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
                .where(AlertIncident.state == "firing")
            )
        ).all()
        counts: dict[int, int] = {}
        severity: dict[int, str] = {}
        for target_id, rule_severity in rows:
            counts[target_id] = counts.get(target_id, 0) + 1
            if target_id not in severity or rule_severity == "critical":
                severity[target_id] = rule_severity
        return {target_id: (counts[target_id], severity[target_id]) for target_id in counts}


_RANGE: dict[str, tuple[timedelta, str]] = {
    "1h": (timedelta(hours=1), "1m"),
    "24h": (timedelta(hours=24), "1m"),
    "7d": (timedelta(days=7), "1h"),
}


__all__ = [
    "LOCAL_WORKER_ID",
    "SeriesPointData",
    "TargetConflictError",
    "TargetError",
    "TargetInvalidError",
    "TargetNotFoundError",
    "TargetService",
    "TargetSummaryData",
]
