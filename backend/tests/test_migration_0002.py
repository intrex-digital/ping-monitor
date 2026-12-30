"""Smoke tests for the version 2 schema migration and its seed data."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.integration


async def test_the_version_two_tables_exist(session: AsyncSession) -> None:
    expected = {
        "targets",
        "probe_workers",
        "probe_samples",
        "probe_rollups_1m",
        "probe_rollups_1h",
        "target_states",
        "target_health_events",
        "alert_rules",
        "alert_incidents",
        "alert_rule_states",
        "maintenance_windows",
        "target_dependencies",
        "target_baselines",
        "probe_leases",
    }
    rows = await session.execute(
        text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename IN ("
            "'targets','probe_workers','probe_samples','probe_rollups_1m',"
            "'probe_rollups_1h','target_states','target_health_events',"
            "'alert_rules','alert_incidents','alert_rule_states',"
            "'maintenance_windows','target_dependencies','target_baselines','probe_leases')"
        )
    )
    present = {row[0] for row in rows}
    assert present == expected

    relkind = await session.scalar(
        text("SELECT relkind FROM pg_class WHERE relname = 'probe_samples'")
    )
    assert relkind in ("p", b"p"), "probe_samples must be a partitioned table"
    partitions = await session.scalar(
        text("SELECT count(*) FROM pg_inherits WHERE inhparent = 'probe_samples'::regclass")
    )
    assert partitions is not None
    assert partitions > 0


async def test_the_local_worker_and_six_rules_are_seeded(session: AsyncSession) -> None:
    worker = (
        await session.execute(text("SELECT id, name, status FROM probe_workers ORDER BY id"))
    ).one()
    assert worker == (1, "local", "active")

    names = [
        row[0] for row in await session.execute(text("SELECT name FROM alert_rules ORDER BY id"))
    ]
    assert names == [
        "Host / Link Down",
        "Link Loss Warning",
        "Link Loss Critical",
        "Latency Degradation",
        "High Jitter",
        "Route Flapping",
    ]

    next_id = await session.scalar(
        text("INSERT INTO probe_workers (name) VALUES ('second-worker') RETURNING id")
    )
    assert next_id == 2, "the seed must advance the identity sequence"


async def test_a_sample_is_idempotent_and_rollups_accept_the_bucket(
    session: AsyncSession,
) -> None:
    target_id = await session.scalar(
        text(
            "INSERT INTO targets (name, host_or_ip) "
            "VALUES ('schema-check', '192.0.2.1') RETURNING id"
        )
    )
    sent_at = datetime.now(UTC).replace(second=0, microsecond=0)
    statement = text(
        "INSERT INTO probe_samples (target_id, worker_id, ts, status, rtt_us) "
        "VALUES (:target_id, 1, :ts, 0, 1500) ON CONFLICT DO NOTHING"
    )
    await session.execute(statement, {"target_id": target_id, "ts": sent_at})
    await session.execute(statement, {"target_id": target_id, "ts": sent_at})

    stored = await session.scalar(
        text("SELECT count(*) FROM probe_samples WHERE target_id = :target_id"),
        {"target_id": target_id},
    )
    assert stored == 1, "the natural key must make a retried batch idempotent"

    bucket = sent_at.replace(second=0, microsecond=0)
    await session.execute(
        text(
            "INSERT INTO probe_rollups_1m "
            "(target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct, rtt_avg_us) "
            "VALUES (:target_id, 1, :bucket, 1, 1, 0, 1.5)"
        ),
        {"target_id": target_id, "bucket": bucket},
    )
    assert (
        await session.scalar(
            text("SELECT count(*) FROM probe_rollups_1m WHERE target_id = :target_id"),
            {"target_id": target_id},
        )
        == 1
    )


async def test_an_icmp_target_cannot_be_duplicated(session: AsyncSession) -> None:
    await session.execute(text("INSERT INTO targets (name, host_or_ip) VALUES ('one', '10.0.0.1')"))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(
                text("INSERT INTO targets (name, host_or_ip) VALUES ('two', '10.0.0.1')")
            )
