"""Incident acknowledgement, escalation and outbox reads."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    NotificationOutbox,
    Target,
)
from app.services.notifications import incident_payload


class IncidentError(RuntimeError):
    pass


class IncidentNotFoundError(IncidentError):
    pass


class IncidentClosedError(IncidentError):
    pass


class IncidentService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def acknowledge(
        self, incident_id: int, by: str, *, now: datetime | None = None
    ) -> AlertIncident:
        moment = now or datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            incident = await session.get(AlertIncident, incident_id)
            if incident is None:
                raise IncidentNotFoundError("incident not found")
            if incident.state != "firing":
                raise IncidentClosedError("a resolved incident cannot be acknowledged")
            incident.acknowledged_at = moment
            incident.acknowledged_by = by
            incident.next_escalation_at = None
            return incident

    async def outbox(self, incident_id: int) -> list[NotificationOutbox]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(NotificationOutbox)
                        .where(NotificationOutbox.incident_id == incident_id)
                        .order_by(NotificationOutbox.created_at)
                    )
                ).scalars()
            )

    async def process_escalations(self, *, now: datetime | None = None) -> int:
        """Advance durable escalation timers for firing, unacknowledged incidents."""
        moment = now or datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            rows = list(
                (
                    await session.execute(
                        select(AlertIncident, AlertRule, Target)
                        .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
                        .join(Target, Target.id == AlertIncident.target_id)
                        .where(
                            AlertIncident.state == "firing",
                            AlertIncident.acknowledged_at.is_(None),
                            AlertIncident.next_escalation_at.is_not(None),
                            AlertIncident.next_escalation_at <= moment,
                            AlertIncident.escalation_tier < 2,
                            AlertIncident.suppressed.is_(False),
                        )
                        .order_by(AlertIncident.next_escalation_at)
                    )
                ).all()
            )
            for incident, rule, target in rows:
                incident.escalation_tier = min(incident.escalation_tier + 1, 2)
                incident.next_escalation_at = (
                    moment + timedelta(minutes=15) if incident.escalation_tier < 2 else None
                )
                incident.notification_state = "pending"
                payload = incident_payload(
                    incident,
                    rule,
                    target,
                    value=float(incident.last_value) if incident.last_value is not None else None,
                    threshold=float(rule.threshold_value),
                )
                for channel in ("page", "chat"):
                    session.add(
                        NotificationOutbox(
                            incident_id=incident.id,
                            channel=channel,
                            urgency="critical" if rule.severity == "critical" else "warning",
                            status="pending",
                            dedup_key=f"incident:{incident.id}:tier:{incident.escalation_tier}:{channel}",
                            payload_json=payload,
                        )
                    )
            return len(rows)


__all__ = [
    "IncidentClosedError",
    "IncidentError",
    "IncidentNotFoundError",
    "IncidentService",
]
