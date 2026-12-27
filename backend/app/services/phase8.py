"""Configuration backups and lightweight server agent ingestion."""

from __future__ import annotations

import asyncio
import contextlib
import difflib
import hashlib
import json
import secrets
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.credentials import protect, unprotect
from app.core.database import session_scope
from app.models import (
    AgentSample,
    ConfigBackupProfile,
    ConfigSnapshot,
    ServerAgent,
    Target,
)
from app.schemas.phase8 import (
    AgentHeartbeatWrite,
    ConfigBackupProfileWrite,
    ServerAgentEnrollWrite,
)

CONFIG_MAX_BYTES = 8_000_000
AGENT_SAMPLES_PER_AGENT = 1000
VENDOR_COMMANDS = {
    "cisco_ios": "show running-config",
    "cisco_nxos": "show running-config",
    "juniper_junos": "show configuration",
    "generic": "show running-config",
}


class Phase8Error(Exception):
    pass


class Phase8NotFoundError(Phase8Error):
    pass


class Phase8ConflictError(Phase8Error):
    pass


class Phase8InvalidError(Phase8Error):
    pass


class Phase8Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def backup_profiles(self) -> list[ConfigBackupProfile]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(ConfigBackupProfile).order_by(
                            ConfigBackupProfile.name, ConfigBackupProfile.id
                        )
                    )
                ).scalars()
            )

    async def save_backup_profile(
        self, payload: ConfigBackupProfileWrite
    ) -> ConfigBackupProfile:
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, payload.target_id)
            if target is None:
                raise Phase8NotFoundError("target does not exist")
            secret = protect(
                json.dumps(
                    {
                        "username": payload.username,
                        "password": payload.password,
                    },
                    separators=(",", ":"),
                )
            )
            row = ConfigBackupProfile(
                target_id=payload.target_id,
                name=payload.name,
                protocol=payload.protocol,
                vendor=payload.vendor,
                port=payload.port,
                encrypted_credentials=secret,
                host_key=payload.host_key.strip(),
                interval_seconds=payload.interval_seconds,
                enabled=payload.enabled,
                next_run_at=now,
                last_run_at=None,
                last_error=None,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            return row

    async def delete_backup_profile(self, profile_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ConfigBackupProfile, profile_id)
            if row is None:
                raise Phase8NotFoundError("backup profile does not exist")
            await session.delete(row)

    async def run_backup(self, profile_id: int) -> ConfigSnapshot:
        async with session_scope(self._session_factory) as session:
            profile = await session.get(ConfigBackupProfile, profile_id)
            if profile is None:
                raise Phase8NotFoundError("backup profile does not exist")
            if not profile.enabled:
                raise Phase8InvalidError("enable the backup profile before running it")
            target = await session.get(Target, profile.target_id)
            if target is None:
                raise Phase8NotFoundError("target does not exist")
        try:
            content = await asyncio.wait_for(
                _ssh_backup(profile, target.host_or_ip),
                timeout=30,
            )
        except Exception as error:
            content = None
            error_detail = type(error).__name__
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            profile = await session.get(ConfigBackupProfile, profile_id)
            previous = await session.scalar(
                select(ConfigSnapshot)
                .where(
                    ConfigSnapshot.profile_id == profile_id,
                    ConfigSnapshot.status == "complete",
                )
                .order_by(ConfigSnapshot.captured_at.desc())
                .limit(1)
            )
            if content is None:
                snapshot = ConfigSnapshot(
                    profile_id=profile_id,
                    target_id=profile.target_id,
                    status="failed",
                    sha256=hashlib.sha256(b"").hexdigest(),
                    content_hash=hashlib.sha256(b"").hexdigest(),
                    content=None,
                    diff_from_previous=None,
                    error_detail=error_detail,
                    captured_at=now,
                )
            else:
                raw = content.encode("utf-8")
                sha = hashlib.sha256(raw).hexdigest()
                diff = None
                if previous is not None and previous.content is not None:
                    diff = "".join(
                        difflib.unified_diff(
                            previous.content.splitlines(keepends=True),
                            content.splitlines(keepends=True),
                            fromfile="previous",
                            tofile="current",
                            n=3,
                        )
                    )[:200_000]
                snapshot = ConfigSnapshot(
                    profile_id=profile_id,
                    target_id=profile.target_id,
                    status="complete",
                    sha256=sha,
                    content_hash=sha,
                    content=content[:CONFIG_MAX_BYTES],
                    diff_from_previous=diff,
                    error_detail=None,
                    captured_at=now,
                )
            profile.last_run_at = now
            profile.last_error = snapshot.error_detail
            profile.next_run_at = now + timedelta(seconds=profile.interval_seconds)
            profile.updated_at = now
            session.add(snapshot)
            await session.flush()
            await session.refresh(snapshot)
            return snapshot

    async def snapshots(
        self, target_id: int | None = None, limit: int = 200
    ) -> list[ConfigSnapshot]:
        async with session_scope(self._session_factory) as session:
            statement = (
                select(ConfigSnapshot)
                .order_by(ConfigSnapshot.captured_at.desc(), ConfigSnapshot.id.desc())
                .limit(min(limit, 1000))
            )
            if target_id is not None:
                statement = statement.where(ConfigSnapshot.target_id == target_id)
            return list((await session.execute(statement)).scalars())

    async def enroll_agent(
        self, payload: ServerAgentEnrollWrite
    ) -> tuple[ServerAgent, str]:
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, payload.target_id)
            if target is None:
                raise Phase8NotFoundError("target does not exist")
            existing = await session.scalar(
                select(ServerAgent.id).where(ServerAgent.target_id == payload.target_id)
            )
            if existing is not None:
                raise Phase8ConflictError("A server agent is already enrolled for this target")
            row = ServerAgent(
                target_id=payload.target_id,
                name=payload.name,
                platform=payload.platform,
                agent_version=payload.agent_version,
                token_hash=token_hash,
                status="pending",
                last_heartbeat_at=None,
                last_error=None,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            return row, token

    async def agents(self) -> list[ServerAgent]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(ServerAgent).order_by(ServerAgent.name, ServerAgent.id)
                    )
                ).scalars()
            )

    async def revoke_agent(self, agent_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ServerAgent, agent_id)
            if row is None:
                raise Phase8NotFoundError("server agent does not exist")
            row.status = "revoked"
            row.updated_at = datetime.now(UTC)

    async def heartbeat(
        self,
        agent_id: int,
        payload: AgentHeartbeatWrite,
    ) -> AgentSample:
        supplied_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            agent = await session.get(ServerAgent, agent_id)
            if agent is None or agent.status == "revoked":
                raise Phase8NotFoundError("server agent does not exist or is revoked")
            if not secrets.compare_digest(agent.token_hash, supplied_hash):
                raise Phase8InvalidError("invalid agent enrollment token")
            agent.status = "active"
            agent.agent_version = payload.agent_version
            agent.last_heartbeat_at = now
            agent.last_error = None
            agent.updated_at = now
            sample = AgentSample(
                agent_id=agent.id,
                target_id=agent.target_id,
                sampled_at=now,
                cpu_pct=payload.cpu_pct,
                memory_pct=payload.memory_pct,
                disk_pct=payload.disk_pct,
                os_name=_bounded(payload.os_name, 200),
                process_json=payload.process_json,
                service_json=payload.service_json,
            )
            session.add(sample)
            await session.flush()
            await session.refresh(sample)
            return sample

    async def agent_samples(
        self, agent_id: int, limit: int = 200
    ) -> list[AgentSample]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(AgentSample)
                        .where(AgentSample.agent_id == agent_id)
                        .order_by(AgentSample.sampled_at.desc())
                        .limit(min(limit, AGENT_SAMPLES_PER_AGENT))
                    )
                ).scalars()
            )

    async def run_forever(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.run_due_backups()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=300)

    async def run_due_backups(self) -> int:
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            profiles = list(
                (
                    await session.execute(
                        select(ConfigBackupProfile)
                        .where(
                            ConfigBackupProfile.enabled.is_(True),
                            ConfigBackupProfile.next_run_at <= now,
                        )
                        .limit(20)
                    )
                ).scalars()
            )
        for profile in profiles:
            with contextlib.suppress(Exception):
                await self.run_backup(profile.id)
        return len(profiles)


async def _ssh_backup(profile: ConfigBackupProfile, address: str) -> str:
    if profile.protocol != "ssh":
        raise Phase8InvalidError("only SSH configuration backup is enabled")
    import asyncssh

    credentials = json.loads(unprotect(profile.encrypted_credentials))
    username = credentials["username"]
    password = credentials["password"]
    host_key = profile.host_key or ""
    if not host_key.startswith(("ssh-", "ecdsa-", "SHA256:", "MD5:")):
        raise Phase8InvalidError("host key has an unsupported format")
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        delete=False,
    ) as known_hosts:
        known_hosts.write(host_key + "\n")
        known_hosts_path = known_hosts.name
    try:
        async with asyncssh.connect(
            address,
            port=profile.port,
            username=username,
            password=password,
            known_hosts=known_hosts_path,
            connect_timeout=10,
        ) as connection:
            command = VENDOR_COMMANDS[profile.vendor]
            result = await connection.run(command, check=True)
            output = result.stdout
            if not isinstance(output, str):
                raise Phase8InvalidError("SSH backup returned invalid output")
            if len(output.encode("utf-8")) > CONFIG_MAX_BYTES:
                raise Phase8InvalidError("configuration snapshot is too large")
            return output
    finally:
        await asyncio.to_thread(Path(known_hosts_path).unlink, missing_ok=True)


def _bounded(value: str | None, limit: int) -> str | None:
    return None if value is None else value[:limit]


__all__ = [
    "Phase8ConflictError",
    "Phase8Error",
    "Phase8InvalidError",
    "Phase8NotFoundError",
    "Phase8Service",
]
