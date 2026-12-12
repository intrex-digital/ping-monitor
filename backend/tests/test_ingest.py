"""Integration tests for ingestion idempotency and exact rollups."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Target
from app.monitor.ingest import IngestedSample, IngestionService
from app.monitor.rollups import RollupBuilder, hour_bucket, minute_bucket

pytestmark = pytest.mark.integration


async def _target(session: AsyncSession) -> Target:
    target = Target(name="rollup-target", host_or_ip="10.77.0.1", interval_ms=5000)
    session.add(target)
    await session.flush()
    return target


def _sample(
    target_id: int,
    ts: datetime,
    status: int,
    rtt_us: int | None = None,
) -> IngestedSample:
    return IngestedSample(
        target_id=target_id,
        worker_id=1,
        ts=ts,
        status=status,
        rtt_us=rtt_us,
        error_detail="timeout" if status == 1 else None,
    )


async def test_one_minute_rollup_has_exact_percentiles_jitter_and_streak(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    bucket = minute_bucket(datetime.now(UTC) - timedelta(minutes=5))
    samples = [
        _sample(target.id, bucket + timedelta(seconds=0), 0, 10_000),
        _sample(target.id, bucket + timedelta(seconds=5), 0, 20_000),
        _sample(target.id, bucket + timedelta(seconds=10), 1),
        _sample(target.id, bucket + timedelta(seconds=15), 0, 30_000),
        _sample(target.id, bucket + timedelta(seconds=20), 0, 40_000),
    ]

    result = await IngestionService().ingest(
        session,
        samples,
        now=bucket + timedelta(minutes=1),
    )

    assert result.inserted == 5
    rollup = (
        await session.execute(
            text(
                "SELECT sent_count, ok_count, loss_pct, rtt_min_us, rtt_avg_us, "
                "rtt_p95_us, rtt_p99_us, rtt_max_us, jitter_us, consecutive_loss_max "
                "FROM probe_rollups_1m WHERE target_id = :id AND bucket_start = :bucket"
            ),
            {"id": target.id, "bucket": bucket},
        )
    ).one()
    assert rollup.sent_count == 5
    assert rollup.ok_count == 4
    assert rollup.loss_pct == 20
    assert rollup.rtt_min_us == 10_000
    assert rollup.rtt_max_us == 40_000
    assert rollup.rtt_p95_us == 38_500
    assert rollup.rtt_p99_us == 39_700
    assert rollup.jitter_us == 10_000
    assert rollup.consecutive_loss_max == 1


async def test_ingestion_is_idempotent_and_a_late_sample_rebuilds_the_minute(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    bucket = minute_bucket(datetime.now(UTC) - timedelta(minutes=5))
    first = [
        _sample(target.id, bucket + timedelta(seconds=0), 0, 10_000),
        _sample(target.id, bucket + timedelta(seconds=5), 0, 20_000),
    ]
    service = IngestionService()
    first_result = await service.ingest(session, first, now=bucket + timedelta(minutes=1))
    duplicate_result = await service.ingest(session, first, now=bucket + timedelta(minutes=1))

    assert first_result.inserted == 2
    assert duplicate_result.inserted == 0
    assert (
        await session.scalar(
            text("SELECT count(*) FROM probe_samples WHERE target_id = :id"),
            {"id": target.id},
        )
        == 2
    )

    late = await service.ingest(
        session,
        [_sample(target.id, bucket + timedelta(seconds=10), 0, 30_000)],
        now=bucket + timedelta(minutes=2),
    )
    assert late.inserted == 1
    rollup = (
        await session.execute(
            text(
                "SELECT sent_count, ok_count, rtt_p95_us, jitter_us "
                "FROM probe_rollups_1m WHERE target_id = :id AND bucket_start = :bucket"
            ),
            {"id": target.id, "bucket": bucket},
        )
    ).one()
    assert (rollup.sent_count, rollup.ok_count) == (3, 3)
    assert rollup.rtt_p95_us == 29_000
    assert rollup.jitter_us == 10_000


async def test_hour_is_recomputed_exactly_then_sealed_and_not_rewritten(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    bucket = hour_bucket(datetime.now(UTC) - timedelta(hours=3))
    samples = [
        _sample(target.id, bucket + timedelta(seconds=0), 0, 10_000),
        _sample(target.id, bucket + timedelta(seconds=5), 0, 20_000),
        _sample(target.id, bucket + timedelta(seconds=10), 0, 30_000),
    ]
    service = IngestionService()
    await service.ingest(session, samples, now=bucket + timedelta(minutes=1))

    hour = (
        await session.execute(
            text(
                "SELECT sent_count, rtt_p95_us, jitter_us, sealed_at "
                "FROM probe_rollups_1h WHERE target_id = :id AND bucket_start = :bucket"
            ),
            {"id": target.id, "bucket": bucket},
        )
    ).one()
    assert (hour.sent_count, hour.rtt_p95_us, hour.jitter_us) == (3, 29_000, 10_000)
    assert hour.sealed_at is None

    sealed = await RollupBuilder(session).seal_due(now=bucket + timedelta(hours=1, minutes=2))
    assert len(sealed) == 1
    sealed_row = (
        await session.execute(
            text(
                "SELECT sent_count, rtt_p95_us, sealed_at FROM probe_rollups_1h "
                "WHERE target_id = :id AND bucket_start = :bucket"
            ),
            {"id": target.id, "bucket": bucket},
        )
    ).one()
    assert sealed_row.sealed_at is not None

    # A late sample after sealing still corrects the minute, but the hour is frozen.
    await service.ingest(
        session,
        [_sample(target.id, bucket + timedelta(seconds=20), 0, 60_000)],
        now=bucket + timedelta(hours=2),
    )
    late_hour = (
        await session.execute(
            text(
                "SELECT sent_count, rtt_p95_us, sealed_at FROM probe_rollups_1h "
                "WHERE target_id = :id AND bucket_start = :bucket"
            ),
            {"id": target.id, "bucket": bucket},
        )
    ).one()
    assert late_hour.sent_count == 3
    assert late_hour.rtt_p95_us == 29_000
    assert late_hour.sealed_at == sealed_row.sealed_at

    late_minute = await session.scalar(
        text(
            "SELECT sent_count FROM probe_rollups_1m "
            "WHERE target_id = :id AND bucket_start = :bucket"
        ),
        {"id": target.id, "bucket": bucket},
    )
    assert late_minute == 4
