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

LEGACY_TABLES = ("hosts", "ping_results", "ping_hourly", "status_events")
V2_RUNTIME_FLAG = "PINGMONITOR_V2_RUNTIME"


class RetirementError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Readiness:
    ready: bool
    hosts: int
    targets: int
    missing_targets: int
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
            targets = int(await session.scalar(text("SELECT count(*) FROM targets")) or 0)
            missing = int(
                await session.scalar(
                    text(
                        "SELECT count(*) FROM hosts h "
                        "WHERE NOT EXISTS (SELECT 1 FROM targets t WHERE t.id = h.id)"
                    )
                )
                or 0
            )
            samples = int(await session.scalar(text("SELECT count(*) FROM probe_samples")) or 0)
        reasons: list[str] = []
        if targets == 0:
            reasons.append("no version 2 targets exist")
        if missing:
            reasons.append(f"{missing} legacy hosts have no target with the same id")
        if samples == 0:
            reasons.append("no version 2 samples exist; run --backfill-v2 first")
        return Readiness(
            ready=not reasons,
            hosts=hosts,
            targets=targets,
            missing_targets=missing,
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
