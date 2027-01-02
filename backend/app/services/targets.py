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
    DeviceGroup,
    Host,
    ProbeRollup1h,
    ProbeRollup1m,
    ProbeSample,
    ProbeWorker,
    Site,
    Target,
    TargetGroupMembership,
    TargetState,
)
from app.schemas.inventory import BulkTargetsRead, BulkTargetsWrite
from app.schemas.targets import TargetWrite
from app.services.pdf_export import build_pdf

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
            values = payload.model_dump()
            target = Target(**values)
            await self._apply_site(session, target, values)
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
            site_values = {key: changes[key] for key in ("site", "site_id") if key in changes}
            for key, value in changes.items():
                if key not in {"site", "site_id"}:
                    setattr(target, key, value)
            if site_values:
                await self._apply_site(session, target, site_values)
            if target.protocol == "icmp" and target.port is not None:
                raise TargetInvalidError("icmp targets must not have a port")
            if target.protocol in {"tcp", "udp"} and target.port is None:
                raise TargetInvalidError("tcp and udp targets need a port")
            try:
                await session.flush()
                await self._sync_legacy_host(session, target)
                await session.flush()
            except IntegrityError as error:
                raise TargetConflictError("that target already exists") from error
            await session.refresh(target)
            return target

    async def bulk(self, payload: BulkTargetsWrite) -> BulkTargetsRead:
        async with session_scope(self._session_factory) as session:
            if payload.operation == "create":
                created: list[Target] = []
                for values in (target.model_dump() for target in payload.targets):
                    target = Target(**values)
                    await self._apply_site(session, target, values)
                    session.add(target)
                    created.append(target)
                try:
                    await session.flush()
                except IntegrityError as error:
                    raise TargetConflictError("one or more targets already exist") from error
                return BulkTargetsRead(
                    operation=payload.operation,
                    affected=len(created),
                    target_ids=[target.id for target in created],
                )

            targets = list(
                (
                    await session.execute(
                        select(Target).where(Target.id.in_(payload.target_ids)).order_by(Target.id)
                    )
                ).scalars()
            )
            if len(targets) != len(payload.target_ids):
                missing = set(payload.target_ids) - {target.id for target in targets}
                missing_text = ", ".join(map(str, sorted(missing)))
                raise TargetNotFoundError(f"targets do not exist: {missing_text}")

            operation = payload.operation
            if operation == "update":
                assert payload.changes is not None
                values = payload.changes.model_dump(exclude_unset=True)
                site_values = {key: values[key] for key in ("site", "site_id") if key in values}
                for target in targets:
                    for key, value in values.items():
                        if key not in {"site", "site_id"}:
                            setattr(target, key, value)
                    if site_values:
                        await self._apply_site(session, target, site_values)
                    self._validate_protocol(target)
            elif operation in {"pause", "resume"}:
                for target in targets:
                    target.enabled = operation == "resume"
            elif operation == "assign_site":
                site = None
                if payload.site_id is not None:
                    site = await session.get(Site, payload.site_id)
                    if site is None:
                        raise TargetNotFoundError("site does not exist")
                for target in targets:
                    target.site_id = None if site is None else site.id
                    target.site = None if site is None else site.name
            elif operation in {"add_group", "remove_group"}:
                group = await session.get(DeviceGroup, payload.group_id)
                if group is None:
                    raise TargetNotFoundError("group does not exist")
                if operation == "add_group":
                    existing = set(
                        (
                            await session.execute(
                                select(TargetGroupMembership.target_id).where(
                                    TargetGroupMembership.group_id == group.id,
                                    TargetGroupMembership.target_id.in_(payload.target_ids),
                                )
                            )
                        ).scalars()
                    )
                    session.add_all(
                        TargetGroupMembership(target_id=target.id, group_id=group.id)
                        for target in targets
                        if target.id not in existing
                    )
                else:
                    await session.execute(
                        delete(TargetGroupMembership).where(
                            TargetGroupMembership.group_id == group.id,
                            TargetGroupMembership.target_id.in_(payload.target_ids),
                        )
                    )
            elif operation == "delete":
                legacy_ids = [target.legacy_host_id for target in targets if target.legacy_host_id]
                await session.execute(
                    delete(AlertIncident).where(AlertIncident.target_id.in_(payload.target_ids))
                )
                await session.execute(
                    update(AlertIncident)
                    .where(AlertIncident.suppressed_by.in_(payload.target_ids))
                    .values(suppressed_by=None)
                )
                for target in targets:
                    await session.delete(target)
                await session.flush()
                for host_id in legacy_ids:
                    host = await session.get(Host, host_id)
                    if host is not None:
                        await session.delete(host)

            if operation != "delete":
                now = datetime.now(UTC)
                for target in targets:
                    target.updated_at = now
                    await self._sync_legacy_host(session, target)
            try:
                await session.flush()
            except IntegrityError as error:
                raise TargetConflictError(
                    "the bulk target operation conflicts with existing data"
                ) from error
            return BulkTargetsRead(
                operation=operation,
                affected=len(targets),
                target_ids=[target.id for target in targets],
            )

    async def _apply_site(
        self, session: AsyncSession, target: Target, values: dict[str, Any]
    ) -> None:
        if "site_id" in values:
            site_id = values["site_id"]
            if site_id is None:
                target.site_id = None
                target.site = values.get("site")
                return
            site = await session.get(Site, site_id)
            if site is None:
                raise TargetNotFoundError("site does not exist")
            target.site_id = site.id
            target.site = site.name
            return
        if "site" in values:
            name = values["site"]
            target.site = name.strip() or None if name else None
            target.site_id = None
            if target.site is not None:
                site = await session.scalar(
                    select(Site).where(func.lower(Site.name) == target.site.lower())
                )
                if site is not None:
                    target.site_id = site.id
                    target.site = site.name

    async def _sync_legacy_host(self, session: AsyncSession, target: Target) -> None:
        if self._dual_write_legacy and target.legacy_host_id is not None:
            host = await session.get(Host, target.legacy_host_id)
            if host is not None:
                host.name = target.name
                host.address = target.host_or_ip
                host.group_name = target.site
                host.notes = target.notes
                host.enabled = target.enabled

    @staticmethod
    def _validate_protocol(target: Target) -> None:
        if target.protocol == "icmp" and target.port is not None:
            raise TargetInvalidError("icmp targets must not have a port")
        if target.protocol in {"tcp", "udp"} and target.port is None:
            raise TargetInvalidError("tcp and udp targets need a port")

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

    async def export_csv(self) -> bytes:
        async with session_scope(self._session_factory) as session:
            targets = list(
                (
                    await session.execute(
                        select(Target, Site.name)
                        .outerjoin(Site, Site.id == Target.site_id)
                        .order_by(Target.name, Target.id)
                    )
                ).all()
            )
            memberships = (
                await session.execute(
                    select(
                        TargetGroupMembership.target_id,
                        DeviceGroup.name,
                    )
                    .join(DeviceGroup, DeviceGroup.id == TargetGroupMembership.group_id)
                    .order_by(DeviceGroup.name)
                )
            ).all()
            groups: dict[int, list[str]] = {}
            for target_id, group_name in memberships:
                groups.setdefault(target_id, []).append(group_name)
            columns = (
                [
                    "id",
                    "name",
                    "host_or_ip",
                    "site",
                    "groups",
                    "protocol",
                    "port",
                    "enabled",
                    "interval_ms",
                    "timeout_ms",
                    "notes",
                ]
            )
            rows: list[list[object]] = []
            for target, canonical_site in targets:
                rows.append(
                    [
                        target.id,
                        target.name,
                        target.host_or_ip,
                        canonical_site or target.site or "",
                        "; ".join(groups.get(target.id, [])),
                        target.protocol,
                        target.port or "",
                        target.enabled,
                        target.interval_ms,
                        target.timeout_ms,
                        target.notes or "",
                    ]
                )
            return build_pdf(
                "Target Export",
                subtitle="Current target configuration",
                columns=columns,
                rows=rows,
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
