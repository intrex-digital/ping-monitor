"""Scoped API tokens, metrics and bounded exports."""

from __future__ import annotations

import csv
import hashlib
import io
import secrets
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import (
    AlertIncident,
    ApiToken,
    ProbeWorker,
    Target,
    TargetState,
)
from app.schemas.phase10 import ApiTokenWrite
from app.services.pdf_export import build_pdf

AVAILABLE_SCOPES = frozenset(
    {"read", "targets:write", "alerts:write", "metrics:read", "export"}
)


class Phase10Error(Exception):
    pass


class Phase10NotFoundError(Phase10Error):
    pass


class Phase10InvalidError(Phase10Error):
    pass


class Phase10Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_tokens(self) -> list[ApiToken]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(ApiToken).order_by(ApiToken.created_at.desc())
                    )
                ).scalars()
            )

    async def create_token(
        self, payload: ApiTokenWrite
    ) -> tuple[ApiToken, str]:
        token = "pm_" + secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            row = ApiToken(
                name=payload.name,
                token_hash=digest,
                prefix=token[:12],
                scopes_json=payload.scopes,
                enabled=True,
                expires_at=payload.expires_at,
                last_used_at=None,
                revoked_at=None,
                created_at=now,
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            audit("api_token.created", token_id=row.id, name=row.name, scopes=row.scopes_json)
            return row, token

    async def revoke_token(self, token_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ApiToken, token_id)
            if row is None:
                raise Phase10NotFoundError("API token does not exist")
            row.enabled = False
            row.revoked_at = datetime.now(UTC)
            audit("api_token.revoked", token_id=row.id, name=row.name)

    async def rotate_token(
        self, token_id: int
    ) -> tuple[ApiToken, str]:
        async with session_scope(self._session_factory) as session:
            old = await session.get(ApiToken, token_id)
            if old is None:
                raise Phase10NotFoundError("API token does not exist")
            old.enabled = False
            old.revoked_at = datetime.now(UTC)
            token = "pm_" + secrets.token_urlsafe(32)
            row = ApiToken(
                name=old.name,
                token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
                prefix=token[:12],
                scopes_json=list(old.scopes_json),
                enabled=True,
                expires_at=old.expires_at,
                last_used_at=None,
                revoked_at=None,
                created_at=datetime.now(UTC),
            )
            session.add(row)
            await session.flush()
            await session.refresh(row)
            audit("api_token.rotated", old_token_id=old.id, token_id=row.id)
            return row, token

    async def authenticate(
        self,
        request: Request,
        required_scope: str,
    ) -> ApiToken | None:
        authorization = request.headers.get("Authorization")
        if not authorization:
            return None
        scheme, _, presented = authorization.partition(" ")
        if scheme.lower() != "bearer" or not presented:
            raise Phase10InvalidError("Authorization must use a Bearer token")
        digest = hashlib.sha256(presented.encode("ascii")).hexdigest()
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(
                select(ApiToken).where(ApiToken.token_hash == digest)
            )
            if row is None:
                raise Phase10InvalidError("API token is invalid")
            now = datetime.now(UTC)
            if not row.enabled or row.revoked_at is not None:
                raise Phase10InvalidError("API token is revoked")
            if row.expires_at is not None and row.expires_at <= now:
                raise Phase10InvalidError("API token has expired")
            scopes = set(row.scopes_json)
            if required_scope not in scopes and "read" not in scopes:
                raise Phase10InvalidError(
                    f"API token lacks required scope: {required_scope}"
                )
            row.last_used_at = now
            return row

    async def metrics(self) -> str:
        async with session_scope(self._session_factory) as session:
            targets = int(
                await session.scalar(select(func.count()).select_from(Target))
                or 0
            )
            incidents = int(
                await session.scalar(
                    select(func.count())
                    .select_from(AlertIncident)
                    .where(AlertIncident.state == "firing")
                )
                or 0
            )
            workers = list(
                (
                    await session.execute(
                        select(ProbeWorker.status, ProbeWorker.id)
                    )
                ).all()
            )
            states = list(
                (
                    await session.execute(
                        select(TargetState.health_state, func.count())
                        .group_by(TargetState.health_state)
                    )
                ).all()
            )
        lines = [
            "# HELP pingmonitor_targets_total Configured monitored targets.",
            "# TYPE pingmonitor_targets_total gauge",
            f"pingmonitor_targets_total {targets}",
            "# HELP pingmonitor_firing_incidents_total Current firing incidents.",
            "# TYPE pingmonitor_firing_incidents_total gauge",
            f"pingmonitor_firing_incidents_total {incidents}",
        ]
        for state, count in states:
            lines.append(
                f'pingmonitor_target_state{{state="{_metric_label(state)}"}} {int(count)}'
            )
        for status in ("active", "draining", "offline"):
            count = sum(1 for worker_status, _worker_id in workers if worker_status == status)
            lines.append(
                f'pingmonitor_probe_workers{{status="{status}"}} {count}'
            )
        return "\n".join(lines) + "\n"

    async def export_csv(self, scope: str) -> bytes:
        async with session_scope(self._session_factory) as session:
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            if scope == "targets":
                rows = list(
                    (await session.execute(select(Target).order_by(Target.id))).scalars()
                )
                writer.writerow(
                    ["id", "name", "host", "protocol", "port", "enabled", "site"]
                )
                for row in rows:
                    writer.writerow(
                        [
                            row.id,
                            row.name,
                            row.host_or_ip,
                            row.protocol,
                            row.port or "",
                            row.enabled,
                            row.site or "",
                        ]
                    )
            elif scope == "incidents":
                rows = list(
                    (
                        await session.execute(
                            select(AlertIncident).order_by(
                                AlertIncident.opened_at.desc()
                            ).limit(1000)
                        )
                    ).scalars()
                )
                writer.writerow(
                    ["id", "target_id", "state", "severity", "opened_at", "resolved_at"]
                )
                for row in rows:
                    writer.writerow(
                        [
                            row.id,
                            row.target_id,
                            row.state,
                            row.notification_state,
                            row.opened_at.isoformat(),
                            row.resolved_at.isoformat() if row.resolved_at else "",
                        ]
                    )
            elif scope == "telemetry":
                writer.writerow(["scope", "message"])
                writer.writerow(
                    ["telemetry", "Use the monitoring API for bounded telemetry samples"]
                )
            else:
                writer.writerow(["scope", "message"])
                writer.writerow(["topology", "Use the topology API for bounded graph export"])
            parsed = list(csv.reader(io.StringIO(output.getvalue())))
            return build_pdf(
                f"API Export - {scope.title()}",
                subtitle="Scoped API export",
                columns=parsed[0] if parsed else (),
                rows=parsed[1:] if parsed else [],
            )


def _metric_label(value: str) -> str:
    return str(value).replace("\\", "_").replace('"', "_").replace("\n", "_")


__all__ = [
    "AVAILABLE_SCOPES",
    "Phase10Error",
    "Phase10InvalidError",
    "Phase10NotFoundError",
    "Phase10Service",
]
