"""Database-backed tests for durable notification delivery."""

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
from app.services.alert_delivery import AlertDeliveryError, AlertDeliveryService

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


async def _delivery_fixture(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[int, int, int, AlertDeliveryService]:
    service = AlertDeliveryService(
        factory,
        encrypt=lambda value: f"encrypted:{value}",
        decrypt=lambda value: value.removeprefix("encrypted:"),
    )
    await service.save_channel(
        route="page",
        name="delivery integration channel",
        provider="webhook",
        config={"url": "https://hooks.example.com/alerts"},
    )
    async with session_scope(factory) as session:
        target = Target(name="delivery-integration-target", host_or_ip="10.211.0.1")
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
            dedup_key=f"delivery:{target.id}",
            peak_value=Decimal("25"),
            last_value=Decimal("20"),
            sample_count=10,
        )
        session.add(incident)
        await session.flush()
        outbox = NotificationOutbox(
            incident_id=incident.id,
            channel="page",
            urgency="critical",
            status="pending",
            dedup_key=f"delivery:{incident.id}",
            payload_json={"title": "Test", "message": "Delivery"},
        )
        session.add(outbox)
        await session.flush()
        return target.id, incident.id, outbox.id, service


async def _cleanup(
    factory: async_sessionmaker[AsyncSession],
    target_id: int,
    service: AlertDeliveryService,
) -> None:
    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})
    await service.delete_channel("page")


async def test_successful_delivery_records_outbox_and_incident_state(
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_id, incident_id, outbox_id, service = await _delivery_fixture(factory)
    delivered: list[dict[str, object]] = []
    monkeypatch.setattr(
        "app.services.alert_delivery.deliver_notification",
        lambda _provider, _config, payload: delivered.append(payload),
    )
    try:
        assert await service.deliver_once(now=datetime.now(UTC))
        async with session_scope(factory) as session:
            outbox = await session.get(NotificationOutbox, outbox_id)
            incident = await session.get(AlertIncident, incident_id)
            assert outbox is not None
            assert outbox.status == "sent"
            assert outbox.attempt_count == 1
            assert incident is not None
            assert incident.notification_state == "sent"
        assert delivered == [{"title": "Test", "message": "Delivery"}]
    finally:
        await _cleanup(factory, target_id, service)


async def test_delivery_retries_with_backoff_and_stops_at_the_ceiling(
    factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target_id, incident_id, outbox_id, service = await _delivery_fixture(factory)

    def fail_delivery(*_args: object) -> None:
        raise AlertDeliveryError("provider rejected message")

    monkeypatch.setattr("app.services.alert_delivery.deliver_notification", fail_delivery)
    now = datetime.now(UTC)
    try:
        assert await service.deliver_once(now=now)
        async with session_scope(factory) as session:
            outbox = await session.get(NotificationOutbox, outbox_id)
            incident = await session.get(AlertIncident, incident_id)
            assert outbox is not None
            assert outbox.status == "pending"
            assert outbox.next_attempt_at == now + timedelta(seconds=15)
            assert incident is not None
            assert incident.notification_state == "pending"
            outbox.attempt_count = 7
            outbox.next_attempt_at = None

        assert await service.deliver_once(now=now + timedelta(minutes=5))
        async with session_scope(factory) as session:
            outbox = await session.get(NotificationOutbox, outbox_id)
            incident = await session.get(AlertIncident, incident_id)
            assert outbox is not None
            assert outbox.status == "failed"
            assert outbox.attempt_count == 8
            assert outbox.next_attempt_at is None
            assert incident is not None
            assert incident.notification_state == "failed"
    finally:
        await _cleanup(factory, target_id, service)
