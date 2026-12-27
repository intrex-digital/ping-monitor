"""Shadow comparison and legacy-retirement readiness tests."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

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
from app.services.retirement import LegacyRetirementService, RetirementError
from app.services.shadow import ShadowComparisonService

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


async def test_shadow_comparison_counts_both_histories(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    async with session_scope(factory) as session:
        host = (
            await session.execute(
                text(
                    "INSERT INTO hosts (name, address) "
                    "VALUES ('shadow-host', '10.222.0.1') RETURNING id"
                )
            )
        ).scalar_one()
        target_id = host + 987_654_321
        target = (
            await session.execute(
                text(
                    "INSERT INTO targets (id, name, host_or_ip, legacy_host_id) "
                    "OVERRIDING SYSTEM VALUE "
                    "VALUES (:id, 'shadow-host', '10.222.0.1', :host_id) RETURNING id"
                ),
                {"id": target_id, "host_id": host},
            )
        ).scalar_one()
        await session.execute(
            text(
                "INSERT INTO status_events (host_id, down_at, up_at) VALUES "
                "(:host, :prior_down, :prior_up), (:host, :down, :up)"
            ),
            {
                "host": host,
                "prior_down": now - timedelta(days=2),
                "prior_up": now - timedelta(hours=12),
                "down": now - timedelta(hours=2),
                "up": now - timedelta(hours=1),
            },
        )
        await session.execute(
            text(
                "INSERT INTO target_health_events "
                "(target_id, worker_id, from_state, to_state, at) VALUES "
                "(:target, 1, 'up', 'down', :prior_down), "
                "(:target, 1, 'down', 'up', :prior_up), "
                "(:target, 1, 'up', 'down', :down), "
                "(:target, 1, 'down', 'up', :up)"
            ),
            {
                "target": target,
                "prior_down": now - timedelta(days=2),
                "prior_up": now - timedelta(hours=12),
                "down": now - timedelta(hours=2),
                "up": now - timedelta(hours=1),
            },
        )

    report = await ShadowComparisonService(factory).compare(days=1, now=now)

    row = next(row for row in report.rows if row.target_id == target)
    assert row.legacy_outages == 2
    assert row.v2_outages == 2
    assert row.legacy_down_seconds == pytest.approx(46800, abs=5)
    assert row.v2_down_seconds == pytest.approx(46800, abs=5)
    assert report.mismatches == 0

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target})
        await session.execute(text("DELETE FROM hosts WHERE id = :id"), {"id": host})


async def test_retirement_refuses_without_a_v2_runtime(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    service = LegacyRetirementService(factory)

    readiness = await service.readiness()
    assert readiness.ready is False

    with pytest.raises(RetirementError, match="--confirm"):
        await service.archive(confirmed=False)

    with pytest.raises(RetirementError, match="PINGMONITOR_V2_RUNTIME"):
        await service.archive(confirmed=True)
