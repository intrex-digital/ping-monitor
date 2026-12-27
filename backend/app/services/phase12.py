"""Public access, update hardening, logging and database backup service."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.config import get_settings
from app.core.credentials import protect, unprotect
from app.core.database import session_scope
from app.core.logging import LOG_BACKUP_COUNT, LOG_MAX_BYTES
from app.models import BackupRecord, Setting
from app.repositories import SettingRepository
from app.schemas.phase12 import HardeningStatus, HardeningUpdate

BACKUP_DIR_ENV = "PINGMONITOR_BACKUP_DIR"


class Phase12Error(Exception):
    pass


class Phase12NotFoundError(Phase12Error):
    pass


class Phase12InvalidError(Phase12Error):
    pass


class Phase12Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def public_status_enabled(self) -> bool:
        async with session_scope(self._session_factory) as session:
            row = await session.get(Setting, "public_status_enabled")
            if row is None:
                return True
            return bool(row.value)

    async def status(self) -> HardeningStatus:
        async with session_scope(self._session_factory) as session:
            stored = await SettingRepository(session).all()
        return HardeningStatus(
            public_status_enabled=bool(stored.get("public_status_enabled", True)),
            public_profile_firewall_explicit=bool(
                stored.get("public_profile_firewall_explicit", False)
            ),
            backup_enabled=bool(stored.get("backup_enabled", False)),
            backup_interval_hours=int(stored.get("backup_interval_hours", 24)),
            backup_retention_count=int(stored.get("backup_retention_count", 30)),
            log_max_bytes=int(stored.get("log_max_bytes", LOG_MAX_BYTES)),
            log_backup_count=int(stored.get("log_backup_count", LOG_BACKUP_COUNT)),
        )

    async def update(self, payload: HardeningUpdate) -> HardeningStatus:
        async with session_scope(self._session_factory) as session:
            repository = SettingRepository(session)
            values = {
                "public_status_enabled": payload.public_status_enabled,
                "public_profile_firewall_explicit": (
                    payload.public_profile_firewall_explicit
                ),
                "backup_enabled": payload.backup_enabled,
                "backup_interval_hours": payload.backup_interval_hours,
                "backup_retention_count": payload.backup_retention_count,
                "log_max_bytes": payload.log_max_bytes,
                "log_backup_count": payload.log_backup_count,
            }
            for key, value in values.items():
                await repository.set(key, value)
            audit(
                "hardening.updated",
                public_status=payload.public_status_enabled,
                public_firewall=payload.public_profile_firewall_explicit,
                backup_enabled=payload.backup_enabled,
                backup_interval_hours=payload.backup_interval_hours,
                backup_retention_count=payload.backup_retention_count,
            )
        return await self.status()

    async def records(self) -> list[BackupRecord]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(BackupRecord)
                        .order_by(BackupRecord.created_at.desc())
                        .limit(365)
                    )
                ).scalars()
            )

    async def create_backup(self) -> BackupRecord:
        backup_dir = _backup_directory()
        now = datetime.now(UTC)
        file_name = f"pingmonitor-{now.strftime('%Y%m%d-%H%M%S')}.dump"
        plain_path = backup_dir / file_name
        encrypted_path = backup_dir / f"{file_name}.enc"
        pg_dump = _find_pg_dump()
        error_detail: str | None = None
        sha = hashlib.sha256(b"").hexdigest()
        size = 0
        verified = False
        if pg_dump is None:
            error_detail = "pg_dump executable was not found"
            status = "failed"
        else:
            try:
                await asyncio.to_thread(
                    _run_pg_dump,
                    pg_dump,
                    plain_path,
                )
                raw = plain_path.read_bytes()
                sha = hashlib.sha256(raw).hexdigest()
                size = len(raw)
                encoded = base64.b64encode(raw).decode("ascii")
                encrypted_path.write_text(protect(encoded), encoding="utf-8")
                plain_path.unlink(missing_ok=True)
                encrypted_raw = encrypted_path.read_text(encoding="utf-8")
                plain_roundtrip = base64.b64decode(unprotect(encrypted_raw), validate=True)
                verified = hashlib.sha256(plain_roundtrip).hexdigest() == sha
                status = "complete" if verified else "failed"
                if not verified:
                    error_detail = "encrypted backup verification failed"
            except Exception as error:
                status = "failed"
                error_detail = type(error).__name__
                size = 0
                plain_path.unlink(missing_ok=True)
                encrypted_path.unlink(missing_ok=True)
        async with session_scope(self._session_factory) as session:
            row = BackupRecord(
                kind="database",
                status=status,
                sha256=sha,
                size_bytes=size,
                encrypted=status == "complete",
                verified=verified,
                file_name=(encrypted_path.name if status == "complete" else file_name),
                error_detail=error_detail,
                created_at=now,
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            audit(
                "database.backup.created",
                status=status,
                sha256=sha,
                size_bytes=size,
                verified=verified,
            )
            await self._apply_retention(session)
            return row

    async def restore_backup(self, backup_id: int, confirmation: str) -> None:
        if confirmation != "RESTORE":
            raise Phase12InvalidError("Type RESTORE to confirm database restore")
        async with session_scope(self._session_factory) as session:
            row = await session.get(BackupRecord, backup_id)
            if row is None:
                raise Phase12NotFoundError("backup does not exist")
            if row.status != "complete" or not row.verified:
                raise Phase12InvalidError("only verified complete backups can be restored")
        backup_dir = _backup_directory()
        encrypted_path = backup_dir / row.file_name
        if not encrypted_path.is_file():
            raise Phase12NotFoundError("encrypted backup file is missing")
        pg_restore = _find_pg_restore()
        if pg_restore is None:
            raise Phase12InvalidError("pg_restore executable was not found")
        temp_path = backup_dir / f"{row.file_name}.restore.dump"
        try:
            plain = base64.b64decode(unprotect(encrypted_path.read_text(encoding="utf-8")))
            temp_path.write_bytes(plain)
            await asyncio.to_thread(_run_pg_restore, pg_restore, temp_path)
        finally:
            temp_path.unlink(missing_ok=True)
        audit("database.backup.restored", backup_id=backup_id, sha256=row.sha256)

    async def run_forever(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.run_due_backup()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            with __import__("contextlib").suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=15 * 60)

    async def run_due_backup(self) -> bool:
        async with session_scope(self._session_factory) as session:
            stored = await SettingRepository(session).all()
        if not bool(stored.get("backup_enabled", False)):
            return False
        interval = int(stored.get("backup_interval_hours", 24))
        async with session_scope(self._session_factory) as session:
            latest = await session.scalar(
                select(BackupRecord.created_at)
                .order_by(BackupRecord.created_at.desc())
                .limit(1)
            )
        if latest is not None and datetime.now(UTC) - latest < timedelta(hours=interval):
            return False
        await self.create_backup()
        return True

    async def _apply_retention(self, session: AsyncSession) -> None:
        stored = await SettingRepository(session).all()
        retention = int(stored.get("backup_retention_count", 30))
        rows = list(
            (
                await session.execute(
                    select(BackupRecord)
                    .order_by(BackupRecord.created_at.desc())
                    .offset(retention)
                )
            ).scalars()
        )
        backup_dir = _backup_directory()
        for row in rows:
            (backup_dir / row.file_name).unlink(missing_ok=True)
            await session.delete(row)


def _backup_directory() -> Path:
    override = os.environ.get(BACKUP_DIR_ENV)
    path = (
        Path(override)
        if override
        else Path.home() / "PulseMonitor" / "backups"
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def _find_pg_dump() -> str | None:
    candidates = [
        os.environ.get("PINGMONITOR_PG_DUMP"),
        r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe",
        r"C:\Program Files\PostgreSQL\16\bin\pg_dump.exe",
        "pg_dump",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        if candidate == "pg_dump":
            return candidate
        if Path(candidate).is_file():
            return candidate
    return None


def _find_pg_restore() -> str | None:
    candidates = [
        os.environ.get("PINGMONITOR_PG_RESTORE"),
        r"C:\Program Files\PostgreSQL\17\bin\pg_restore.exe",
        r"C:\Program Files\PostgreSQL\16\bin\pg_restore.exe",
        "pg_restore",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        if candidate == "pg_restore":
            return candidate
        if Path(candidate).is_file():
            return candidate
    return None


def _run_pg_dump(pg_dump: str, output: Path) -> None:
    url = make_url(get_settings().database_url)
    environment = {**os.environ, "PGPASSWORD": url.password or ""}
    completed = subprocess.run(
        [
            pg_dump,
            "--host",
            url.host or "127.0.0.1",
            "--port",
            str(url.port or 5432),
            "--username",
            url.username or "pingmonitor",
            "--format=custom",
            "--file",
            str(output),
            url.database or "pingmonitor",
        ],
        capture_output=True,
        text=True,
        env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if completed.returncode != 0:
        reason = (completed.stderr or completed.stdout).strip()
        raise Phase12InvalidError(reason or "pg_dump failed")


def _run_pg_restore(pg_restore: str, dump: Path) -> None:
    url = make_url(get_settings().database_url)
    environment = {**os.environ, "PGPASSWORD": url.password or ""}
    completed = subprocess.run(
        [
            pg_restore,
            "--clean",
            "--if-exists",
            "--host",
            url.host or "127.0.0.1",
            "--port",
            str(url.port or 5432),
            "--username",
            url.username or "pingmonitor",
            "--dbname",
            url.database or "pingmonitor",
            str(dump),
        ],
        capture_output=True,
        text=True,
        env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if completed.returncode != 0:
        reason = (completed.stderr or completed.stdout).strip()
        raise Phase12InvalidError(reason or "pg_restore failed")


__all__ = [
    "Phase12Error",
    "Phase12InvalidError",
    "Phase12NotFoundError",
    "Phase12Service",
]
