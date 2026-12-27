"""Read-only alert rule and incident queries for the API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import AlertIncident, AlertRule, Target


@dataclass(frozen=True, slots=True)
class IncidentRow:
    incident: AlertIncident
    rule: AlertRule
    target: Target


class AlertQueryService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def rules(self) -> list[AlertRule]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(AlertRule)
                        .where(~AlertRule.name.like("service-check:%"))
                        .order_by(AlertRule.id)
                    )
                ).scalars()
            )

    async def incidents(
        self,
        *,
        state: str | None = None,
        severity: str | None = None,
        target_id: int | None = None,
        site: str | None = None,
        limit: int = 200,
    ) -> list[IncidentRow]:
        async with session_scope(self._session_factory) as session:
            statement = (
                select(AlertIncident, AlertRule, Target)
                .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
                .join(Target, Target.id == AlertIncident.target_id)
                .order_by(AlertIncident.opened_at.desc())
                .limit(limit)
            )
            if state is not None:
                statement = statement.where(AlertIncident.state == state)
            if severity is not None:
                statement = statement.where(AlertRule.severity == severity)
            if target_id is not None:
                statement = statement.where(AlertIncident.target_id == target_id)
            if site is not None:
                statement = statement.where(Target.site == site)
            rows = (await session.execute(statement)).all()
            return [IncidentRow(incident=row[0], rule=row[1], target=row[2]) for row in rows]


@dataclass(frozen=True, slots=True)
class IncidentState:
    state: str
    opened_at: datetime
    resolved_at: datetime | None


__all__ = ["AlertQueryService", "IncidentRow"]
