"""Integration tests for the v1-to-v2 backfill."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import HostRepository
from app.services.backfill import BackfillService

pytestmark = pytest.mark.integration


async def _seed_legacy(session: AsyncSession) -> int:
    host = await HostRepository(session).add(name="legacy-backfill", address="10.20.30.40")
    now = datetime.now(UTC)
    await session.execute(
        text(
            "INSERT INTO ping_results (host_id, sent_at, outcome, rtt_ms, error) VALUES "
            "(:host_id, :reply, 'reply', 5.5, NULL), "
            "(:host_id, :timeout, 'timeout', NULL, NULL), "
            "(:host_id, :error, 'error', NULL, :detail)"
        ),
        {
            "host_id": host.id,
            "reply": now - timedelta(minutes=2),
            "timeout": now - timedelta(minutes=1),
            "error": now,
            "detail": "network unreachable",
        },
    )
    await session.execute(
        text(
            "INSERT INTO ping_hourly "
            "(host_id, bucket_start, sent, received, min_rtt_ms, sum_rtt_ms, max_rtt_ms) "
            "VALUES (:host_id, date_trunc('hour', CAST(:now AS timestamptz)), 3, 1, 5.5, 5.5, 5.5)"
        ),
        {"host_id": host.id, "now": now},
    )
    await session.execute(
        text(
            "INSERT INTO status_events (host_id, down_at, up_at) "
            "VALUES (:host_id, :down_at, :up_at)"
        ),
        {
            "host_id": host.id,
            "down_at": now - timedelta(hours=1),
            "up_at": now - timedelta(minutes=50),
        },
    )
    return host.id


async def test_backfill_maps_rows_and_verifies(session: AsyncSession) -> None:
    host_id = await _seed_legacy(session)

    report = await BackfillService(session).run(freeze=True)

    assert report["ok"] is True
    assert report["counts"]["targets"] == {"legacy": 1, "v2": 1}
    assert report["counts"]["samples"] == {"legacy": 3, "v2": 3}
    assert report["checksums"]["samples"]["legacy"] == report["checksums"]["samples"]["v2"]

    target = (
        await session.execute(
            text("SELECT id, name, host_or_ip, protocol FROM targets WHERE id = :id"),
            {"id": host_id},
        )
    ).one()
    assert target == (host_id, "legacy-backfill", "10.20.30.40", "icmp")

    samples = (
        await session.execute(
            text(
                "SELECT status, rtt_us, error_detail FROM probe_samples "
                "WHERE target_id = :id ORDER BY ts"
            ),
            {"id": host_id},
        )
    ).all()
    assert [row.status for row in samples] == [0, 1, 2]
    assert samples[0].rtt_us == 5500
    assert samples[2].error_detail == "network unreachable"

    rollup = (
        await session.execute(
            text(
                "SELECT sent_count, ok_count FROM probe_rollups_1m "
                "WHERE target_id = :id ORDER BY bucket_start LIMIT 1"
            ),
            {"id": host_id},
        )
    ).one()
    assert tuple(rollup) == (1, 1)

    events = (
        await session.execute(
            text(
                "SELECT from_state, to_state FROM target_health_events "
                "WHERE target_id = :id ORDER BY at"
            ),
            {"id": host_id},
        )
    ).all()
    assert [tuple(event) for event in events] == [("up", "down"), ("down", "up")]
    assert (
        await session.scalar(
            text("SELECT health_state FROM target_states WHERE target_id = :id"),
            {"id": host_id},
        )
        == "up"
    )


async def test_backfill_is_idempotent_and_can_verify_only(session: AsyncSession) -> None:
    await _seed_legacy(session)

    first = await BackfillService(session).run(freeze=False)
    second = await BackfillService(session).run(freeze=False)
    verified = await BackfillService(session).run(freeze=False, verify_only=True)

    assert first["ok"] is True
    assert second["ok"] is True
    assert verified["ok"] is True
    assert await session.scalar(text("SELECT count(*) FROM probe_samples")) == 3
    assert await session.scalar(text("SELECT count(*) FROM target_health_events")) == 2
    assert await session.scalar(text("SELECT count(*) FROM targets")) == 1
