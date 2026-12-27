"""Incident acknowledgement, escalation and outbox tests."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.models import AlertIncident, AlertRule, NotificationOutbox, Target
from app.services.incidents import IncidentService

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


async def _incident(
    factory: async_sessionmaker[AsyncSession],
    *,
    next_escalation_at: datetime | None = None,
) -> tuple[int, int]:
    async with session_scope(factory) as session:
        target = Target(name="incident-target", host_or_ip="10.210.0.1")
        session.add(target)
        await session.flush()
        rule = await session.scalar(select(AlertRule).order_by(AlertRule.id).limit(1))
        assert rule is not None
        incident = AlertIncident(
            rule_id=rule.id,
            target_id=target.id,
            worker_id=1,
            state="firing",
            opened_at=datetime.now(UTC),
            last_seen_at=datetime.now(UTC),
            dedup_key=f"{rule.id}:{target.id}:1",
            peak_value=Decimal("25"),
            last_value=Decimal("20"),
            sample_count=10,
            next_escalation_at=next_escalation_at,
        )
        session.add(incident)
        await session.flush()
        return target.id, incident.id


async def test_acknowledgement_pauses_escalation(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    target_id, incident_id = await _incident(
        factory, next_escalation_at=datetime.now(UTC) + timedelta(minutes=10)
    )
    service = IncidentService(factory)

    result = await service.acknowledge(incident_id, "alice")

    assert result.acknowledged_by == "alice"
    assert result.acknowledged_at is not None
    assert result.next_escalation_at is None

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})


async def test_unacknowledged_incident_advances_tier_and_emits_outbox(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    target_id, incident_id = await _incident(factory, next_escalation_at=now - timedelta(seconds=1))
    service = IncidentService(factory)

    advanced = await service.process_escalations(now=now)

    assert advanced == 1
    async with session_scope(factory) as session:
        incident = await session.get(AlertIncident, incident_id)
        assert incident is not None
        assert incident.escalation_tier == 1
        assert incident.next_escalation_at is not None
        outbox = list(
            (
                await session.execute(
                    select(NotificationOutbox).where(NotificationOutbox.incident_id == incident_id)
                )
            ).scalars()
        )
        assert {row.channel for row in outbox} == {"page", "chat"}
        assert all(row.urgency in {"critical", "warning"} for row in outbox)
    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})
