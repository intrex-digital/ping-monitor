"""Guarded retirement of the 1.1.x tables.

Renaming the legacy tables is destructive for the old runtime, so the command is refused unless both
`--confirm` and an explicit v2-runtime environment flag are present. Readiness can be inspected at
any time without changing anything.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.services.shadow import ShadowComparisonService

# `hosts` remains the stable ID table for `/api/hosts` and migrated history.
LEGACY_TABLES = ("ping_results", "ping_hourly", "status_events")
V2_RUNTIME_FLAG = "PINGMONITOR_V2_RUNTIME"


class RetirementError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Readiness:
    ready: bool
    hosts: int
    targets: int
    missing_targets: int
    address_mismatches: int
    settings_mismatches: int
    state_mismatches: int
    shadow_mismatches: int
    samples: int
    reasons: list[str]


@dataclass(frozen=True, slots=True)
class ArchiveResult:
    archive_names: dict[str, str]


class LegacyRetirementService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def readiness(self) -> Readiness:
        async with session_scope(self._session_factory) as session:
            hosts = int(await session.scalar(text("SELECT count(*) FROM hosts")) or 0)
            targets = int(
                await session.scalar(
                    text("SELECT count(*) FROM targets WHERE legacy_host_id IS NOT NULL")
                )
                or 0
            )
            missing = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM hosts h "
                        "WHERE NOT EXISTS "
                        "(SELECT 1 FROM targets t WHERE t.legacy_host_id = h.id)"
                    )
                )
                or 0
            )
            address_mismatches = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM hosts h JOIN targets t "
                        "ON t.legacy_host_id = h.id WHERE t.host_or_ip <> h.address"
                    )
                )
                or 0
            )
            settings_mismatches = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM hosts h JOIN targets t "
                        "ON t.legacy_host_id = h.id WHERE "
                        "t.name <> h.name OR t.site IS DISTINCT FROM h.group_name OR "
                        "t.notes IS DISTINCT FROM h.notes OR t.enabled <> h.enabled"
                    )
                )
                or 0
            )
            state_mismatches = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM hosts h "
                        "JOIN targets t ON t.legacy_host_id = h.id "
                        "LEFT JOIN target_states s ON s.target_id = t.id AND s.worker_id = 1 "
                        "WHERE h.enabled AND (s.target_id IS NULL OR "
                        "(EXISTS (SELECT 1 FROM status_events e "
                        "WHERE e.host_id = h.id AND e.up_at IS NULL) "
                        "AND s.health_state <> 'down') OR "
                        "(NOT EXISTS (SELECT 1 FROM status_events e "
                        "WHERE e.host_id = h.id AND e.up_at IS NULL) "
                        "AND s.health_state NOT IN ('up','degraded')))"
                    )
                )
                or 0
            )
            samples = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM probe_samples s JOIN targets t "
                        "ON t.id = s.target_id WHERE t.legacy_host_id IS NOT NULL"
                    )
                )
                or 0
            )
        shadow = await ShadowComparisonService(self._session_factory).compare(days=7)
        shadow_mismatches = shadow.mismatches
        reasons: list[str] = []
        if targets == 0:
            reasons.append("no version 2 targets exist")
        if missing:
            reasons.append(f"{missing} legacy hosts have no linked target")
        if address_mismatches:
            reasons.append(f"{address_mismatches} host-target addresses differ")
        if settings_mismatches:
            reasons.append(f"{settings_mismatches} host-target settings differ")
        if state_mismatches:
            reasons.append(f"{state_mismatches} host-target states differ")
        if shadow_mismatches:
            reasons.append(f"shadow comparison found {shadow_mismatches} mismatch(es)")
        if samples == 0:
            reasons.append("no version 2 samples exist; run --backfill-v2 first")
        return Readiness(
            ready=not reasons,
            hosts=hosts,
            targets=targets,
            missing_targets=missing,
            address_mismatches=address_mismatches,
            settings_mismatches=settings_mismatches,
            state_mismatches=state_mismatches,
            shadow_mismatches=shadow_mismatches,
            samples=samples,
            reasons=reasons,
        )

    async def archive(self, *, confirmed: bool) -> ArchiveResult:
        if not confirmed:
            raise RetirementError("pass --confirm to archive the legacy tables")
        if os.environ.get(V2_RUNTIME_FLAG) != "1":
            raise RetirementError(
                f"refusing: set {V2_RUNTIME_FLAG}=1 only after the v2 writer is active"
            )
        readiness = await self.readiness()
        if not readiness.ready:
            raise RetirementError("refusing: " + "; ".join(readiness.reasons))

        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        names = {table: f"{table}_legacy_{stamp}" for table in LEGACY_TABLES}
        async with session_scope(self._session_factory) as session:
            for table, archive_name in names.items():
                exists = await session.scalar(
                    text("SELECT to_regclass(:name) IS NOT NULL"),
                    {"name": f"public.{archive_name}"},
                )
                if exists:
                    raise RetirementError(f"archive table {archive_name} already exists")
                await session.execute(text(f'ALTER TABLE "{table}" RENAME TO "{archive_name}"'))
        return ArchiveResult(archive_names=names)


__all__ = [
    "LEGACY_TABLES",
    "V2_RUNTIME_FLAG",
    "ArchiveResult",
    "LegacyRetirementService",
    "Readiness",
    "RetirementError",
]
