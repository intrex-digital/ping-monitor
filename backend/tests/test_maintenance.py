"""Retention and partition-maintenance tests."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.models import AlertIncident, ProbeLease, Target, TargetHealthEvent
from app.services.maintenance import MaintenanceService

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


async def test_maintenance_keeps_an_unrolled_raw_day_and_drops_it_after_rollup(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    old_day = datetime(2020, 1, 1, tzinfo=UTC).date()
    now = datetime(2026, 12, 12, tzinfo=UTC)
    async with session_scope(factory) as session:
        target = Target(name="retention-target", host_or_ip="10.111.0.1")
        session.add(target)
        await session.flush()
        target_id = target.id
        await session.execute(text("SELECT create_probe_samples_partition(:day)"), {"day": old_day})
        await session.execute(
            text("SELECT create_probe_rollups_1m_partition(:day)"), {"day": old_day}
        )
        await session.execute(
            text("SELECT create_probe_rollups_1h_partition(:day)"), {"day": old_day}
        )
        await session.execute(
            text(
                "INSERT INTO probe_samples (target_id, worker_id, ts, status, rtt_us) "
                "VALUES (:target, 1, :ts, 0, 1000)"
            ),
            {"target": target_id, "ts": datetime(2020, 1, 1, 12, tzinfo=UTC)},
        )

    service = MaintenanceService(factory)
    first = await service.run(now=now)
    assert "probe_samples_20200101" in first.skipped
    assert "probe_samples_20200101" not in first.dropped

    async with session_scope(factory) as session:
        await session.execute(
            text(
                "INSERT INTO probe_rollups_1m "
                "(target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct, "
                "rtt_min_us, rtt_avg_us, rtt_max_us, consecutive_loss_max) "
                "VALUES (:target, 1, :bucket, 0, 0, 0, NULL, NULL, NULL, 0)"
            ),
            {"target": target_id, "bucket": datetime(2020, 1, 1, 12, tzinfo=UTC)},
        )

    second = await service.run(now=now)
    assert "probe_samples_20200101" in second.skipped
    assert "probe_samples_20200101" not in second.dropped

    async with session_scope(factory) as session:
        await session.execute(
            text(
                "UPDATE probe_rollups_1m SET sent_count = 1, ok_count = 1, loss_pct = 0, "
                "rtt_min_us = 1000, rtt_avg_us = 1000, rtt_max_us = 1000 "
                "WHERE target_id = :target AND worker_id = 1 "
                "AND bucket_start = :bucket"
            ),
            {"target": target_id, "bucket": datetime(2020, 1, 1, 12, tzinfo=UTC)},
        )

    third = await service.run(now=now)
    assert "probe_samples_20200101" in third.dropped
    assert "probe_rollups_1m_20200101" in third.dropped
    assert "probe_rollups_1h_202001" in third.dropped
    async with session_scope(factory) as session:
        assert await session.scalar(text("SELECT to_regclass('probe_samples_20200101')")) is None
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})


async def test_maintenance_deletes_old_health_incidents_and_leases(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 12, 12, tzinfo=UTC)
    async with session_scope(factory) as session:
        target = Target(name="retention-rows", host_or_ip="10.111.0.2")
        session.add(target)
        await session.flush()
        target_id = target.id
        session.add(
            TargetHealthEvent(
                target_id=target_id,
                worker_id=1,
                from_state="up",
                to_state="down",
                at=datetime(2020, 1, 1, tzinfo=UTC),
            )
        )
        session.add(
            AlertIncident(
                rule_id=1,
                target_id=target_id,
                worker_id=1,
                state="resolved",
                opened_at=datetime(2020, 1, 1, tzinfo=UTC),
                resolved_at=datetime(2020, 1, 1, 1, tzinfo=UTC),
                last_value=Decimal("1"),
                dedup_key=f"1:{target_id}:1",
                last_seen_at=datetime(2020, 1, 1, tzinfo=UTC),
            )
        )
        session.add(
            ProbeLease(
                target_id=target_id,
                worker_id=1,
                lease_until=datetime(2020, 1, 1, tzinfo=UTC),
                owner_token=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            )
        )

    report = await MaintenanceService(factory).run(now=now)

    assert report.health_events_deleted == 1
    assert report.incidents_deleted == 1
    assert report.leases_deleted == 1
    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})
