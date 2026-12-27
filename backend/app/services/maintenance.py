"""Partition creation and retention for the version 2 telemetry tables.

Retention never drops a raw partition until its 1-minute rollups are present. A failure to find the
rollups is reported and the partition is left in place, so a maintenance bug cannot silently delete
the only copy of a day.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope

SAMPLE_RETENTION_DAYS = 14
ROLLUP_1M_RETENTION_DAYS = 90
ROLLUP_1H_RETENTION_MONTHS = 24
HEALTH_RETENTION_DAYS = 365
INCIDENT_RETENTION_DAYS = 730
SAMPLE_FUTURE_DAYS = 3
ROLLUP_1M_FUTURE_DAYS = 3
ROLLUP_1H_FUTURE_MONTHS = 2

_PARTITION = re.compile(r"^(probe_samples|probe_rollups_1m|probe_rollups_1h)_(\d{8}|\d{6})$")


@dataclass
class MaintenanceReport:
    dry_run: bool
    created: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    health_events_deleted: int = 0
    incidents_deleted: int = 0
    leases_deleted: int = 0
    trace_runs_deleted: int = 0
    diagnostic_jobs_deleted: int = 0


class MaintenanceService:
    """Create future partitions and drop data past its retention."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def run(
        self,
        *,
        now: datetime | None = None,
        dry_run: bool = False,
    ) -> MaintenanceReport:
        moment = (now or datetime.now(UTC)).astimezone(UTC)
        report = MaintenanceReport(dry_run=dry_run)
        async with session_scope(self._session_factory) as session:
            await self._create_future(session, moment, report, dry_run=dry_run)
            await self._drop_old(session, moment, report, dry_run=dry_run)
            await self._delete_rows(session, moment, report, dry_run=dry_run)
        return report

    async def _create_future(
        self,
        session: AsyncSession,
        now: datetime,
        report: MaintenanceReport,
        *,
        dry_run: bool,
    ) -> None:
        today = now.date()
        for offset in range(SAMPLE_FUTURE_DAYS + 1):
            day = today + timedelta(days=offset)
            await self._create(session, "probe_samples", day, report, dry_run=dry_run)

        for offset in range(ROLLUP_1M_FUTURE_DAYS + 1):
            day = today + timedelta(days=offset)
            await self._create(session, "probe_rollups_1m", day, report, dry_run=dry_run)

        month = today.replace(day=1)
        for _ in range(ROLLUP_1H_FUTURE_MONTHS + 1):
            await self._create(session, "probe_rollups_1h", month, report, dry_run=dry_run)
            month = _next_month(month)

    async def _create(
        self,
        session: AsyncSession,
        kind: str,
        day: date,
        report: MaintenanceReport,
        *,
        dry_run: bool,
    ) -> None:
        function = {
            "probe_samples": "create_probe_samples_partition",
            "probe_rollups_1m": "create_probe_rollups_1m_partition",
            "probe_rollups_1h": "create_probe_rollups_1h_partition",
        }[kind]
        name = _partition_name(kind, day)
        if await self._exists(session, name):
            return
        report.created.append(name)
        if not dry_run:
            await session.execute(text(f"SELECT {function}(:day)"), {"day": day})

    async def _drop_old(
        self,
        session: AsyncSession,
        now: datetime,
        report: MaintenanceReport,
        *,
        dry_run: bool,
    ) -> None:
        rows = (
            await session.execute(
                text(
                    """
                    SELECT child.relname
                    FROM pg_inherits i
                    JOIN pg_class child ON child.oid = i.inhrelid
                    WHERE i.inhparent = 'probe_samples'::regclass
                    """
                )
            )
        ).scalars()
        sample_cutoff = now.date() - timedelta(days=SAMPLE_RETENTION_DAYS)
        for name in rows:
            parsed = _parse_partition(name)
            if parsed is None or parsed[0] != "probe_samples":
                continue
            day = parsed[1]
            if day >= sample_cutoff:
                continue
            if not await self._raw_partition_safe_to_drop(session, name, day):
                report.skipped.append(name)
                continue
            report.dropped.append(name)
            if not dry_run:
                await session.execute(text(f'DROP TABLE IF EXISTS "{name}"'))

        await self._drop_rollup_partitions(
            session,
            table="probe_rollups_1m",
            cutoff=now.date() - timedelta(days=ROLLUP_1M_RETENTION_DAYS),
            report=report,
            dry_run=dry_run,
            guard_retained_raw=True,
        )
        await self._drop_rollup_partitions(
            session,
            table="probe_rollups_1h",
            cutoff=_months_before(now.date(), ROLLUP_1H_RETENTION_MONTHS),
            report=report,
            dry_run=dry_run,
            guard_retained_raw=True,
        )

    async def _drop_rollup_partitions(
        self,
        session: AsyncSession,
        *,
        table: str,
        cutoff: date,
        report: MaintenanceReport,
        dry_run: bool,
        guard_retained_raw: bool = False,
    ) -> None:
        rows = (
            await session.execute(
                text(
                    """
                    SELECT child.relname
                    FROM pg_inherits i
                    JOIN pg_class child ON child.oid = i.inhrelid
                    WHERE i.inhparent = CAST(:parent AS regclass)
                    """
                ),
                {"parent": table},
            )
        ).scalars()
        for name in rows:
            parsed = _parse_partition(name)
            if parsed is None or parsed[0] != table:
                continue
            if parsed[1] >= cutoff:
                continue
            if guard_retained_raw and await self._raw_still_retained(
                session, name, parsed[1], report
            ):
                report.skipped.append(name)
                continue
            report.dropped.append(name)
            if not dry_run:
                await session.execute(text(f'DROP TABLE IF EXISTS "{name}"'))

    async def _raw_still_retained(
        self,
        session: AsyncSession,
        rollup_name: str,
        day: date,
        report: MaintenanceReport,
    ) -> bool:
        if rollup_name.startswith("probe_rollups_1m_"):
            raw_name = f"probe_samples_{day.strftime('%Y%m%d')}"
        else:
            raw_name = f"probe_samples_{day.strftime('%Y%m%d')}"
        if raw_name in report.dropped:
            return False
        return await self._exists(session, raw_name)

    async def _raw_partition_safe_to_drop(
        self, session: AsyncSession, name: str, day: date
    ) -> bool:
        count = await session.scalar(text(f'SELECT count(*) FROM "{name}"'))
        if not count:
            return True
        rollups = await session.scalar(
            text(
                "SELECT COALESCE(sum(sent_count), 0) FROM probe_rollups_1m "
                "WHERE bucket_start >= :start AND bucket_start < :end"
            ),
            {"start": day, "end": day + timedelta(days=1)},
        )
        return int(rollups or 0) >= int(count)

    async def _delete_rows(
        self,
        session: AsyncSession,
        now: datetime,
        report: MaintenanceReport,
        *,
        dry_run: bool,
    ) -> None:
        health_cutoff = now - timedelta(days=HEALTH_RETENTION_DAYS)
        incident_cutoff = now - timedelta(days=INCIDENT_RETENTION_DAYS)
        diagnostic_cutoff = now - timedelta(days=90)
        if dry_run:
            report.health_events_deleted = int(
                await session.scalar(
                    text("SELECT count(*) FROM target_health_events WHERE at < :cutoff"),
                    {"cutoff": health_cutoff},
                )
                or 0
            )
            report.incidents_deleted = int(
                await session.scalar(
                    text("SELECT count(*) FROM alert_incidents WHERE opened_at < :cutoff"),
                    {"cutoff": incident_cutoff},
                )
                or 0
            )
            report.leases_deleted = int(
                await session.scalar(
                    text("SELECT count(*) FROM probe_leases WHERE lease_until < :now"),
                    {"now": now},
                )
                or 0
            )
            report.trace_runs_deleted = int(
                await session.scalar(
                    text("SELECT count(*) FROM trace_runs WHERE started_at < :cutoff"),
                    {"cutoff": diagnostic_cutoff},
                )
                or 0
            )
            report.diagnostic_jobs_deleted = int(
                await session.scalar(
                    text("SELECT count(*) FROM diagnostic_jobs WHERE created_at < :cutoff"),
                    {"cutoff": diagnostic_cutoff},
                )
                or 0
            )
            return

        health = await session.execute(
            text("DELETE FROM target_health_events WHERE at < :cutoff"),
            {"cutoff": health_cutoff},
        )
        incidents = await session.execute(
            text("DELETE FROM alert_incidents WHERE opened_at < :cutoff"),
            {"cutoff": incident_cutoff},
        )
        leases = await session.execute(
            text("DELETE FROM probe_leases WHERE lease_until < :now"),
            {"now": now},
        )
        traces = await session.execute(
            text("DELETE FROM trace_runs WHERE started_at < :cutoff"),
            {"cutoff": diagnostic_cutoff},
        )
        jobs = await session.execute(
            text("DELETE FROM diagnostic_jobs WHERE created_at < :cutoff"),
            {"cutoff": diagnostic_cutoff},
        )
        report.health_events_deleted = int(getattr(health, "rowcount", 0) or 0)
        report.incidents_deleted = int(getattr(incidents, "rowcount", 0) or 0)
        report.leases_deleted = int(getattr(leases, "rowcount", 0) or 0)
        report.trace_runs_deleted = int(getattr(traces, "rowcount", 0) or 0)
        report.diagnostic_jobs_deleted = int(getattr(jobs, "rowcount", 0) or 0)

    @staticmethod
    async def _exists(session: AsyncSession, name: str) -> bool:
        return bool(
            await session.scalar(
                text("SELECT to_regclass(:name) IS NOT NULL"), {"name": f"public.{name}"}
            )
        )


def _partition_name(kind: str, day: date) -> str:
    suffix = day.strftime("%Y%m%d") if kind != "probe_rollups_1h" else day.strftime("%Y%m")
    return f"{kind}_{suffix}"


def _parse_partition(name: str) -> tuple[str, date] | None:
    match = _PARTITION.match(name)
    if match is None:
        return None
    kind, suffix = match.groups()
    try:
        day = (
            datetime.strptime(suffix, "%Y%m%d").date()
            if len(suffix) == 8
            else datetime.strptime(suffix, "%Y%m").date()
        )
    except ValueError:
        return None
    return kind, day


def _next_month(day: date) -> date:
    return date(
        day.year + (1 if day.month == 12 else 0), 1 if day.month == 12 else day.month + 1, 1
    )


def _months_before(day: date, months: int) -> date:
    month_index = day.year * 12 + day.month - 1 - months
    return date(month_index // 12, month_index % 12 + 1, 1)


__all__ = [
    "ROLLUP_1H_RETENTION_MONTHS",
    "ROLLUP_1M_RETENTION_DAYS",
    "SAMPLE_RETENTION_DAYS",
    "MaintenanceReport",
    "MaintenanceService",
]
