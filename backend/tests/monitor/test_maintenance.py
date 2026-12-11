"""Tests for the hourly summaries and retention.

The policy is checked on its own, and the work itself runs against PostgreSQL because that is where
the partitions and the `INSERT ... SELECT` live.
"""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import text

from app.core.database import create_engine, create_session_factory, session_scope
from app.monitor.maintenance import MaintenanceService, RetentionPolicy
from app.repositories import HostRepository, NewPingResult, PingResultRepository
from app.repositories.maintenance import MaintenanceRepository

pytestmark = pytest.mark.integration


def midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def test_the_raw_cutoff_is_seven_days_back_by_default() -> None:
    policy = RetentionPolicy()

    assert policy.raw_cutoff(date(2026, 12, 11)) == date(2026, 12, 4)


def test_the_policy_defaults_match_the_architecture() -> None:
    policy = RetentionPolicy()

    assert policy.raw_days == 7
    assert policy.hourly_days == 365
    assert policy.events_days == 365


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"raw_days": 0}, "raw results"),
        ({"hourly_days": 0}, "summaries and events"),
        ({"events_days": 0}, "summaries and events"),
        ({"partition_days_ahead": 0}, "partitions"),
        ({"run_interval_seconds": 0}, "run interval"),
    ],
)
def test_an_unsafe_policy_is_refused(kwargs: dict[str, int], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        RetentionPolicy(**kwargs)


class Database:
    """A factory and engine for one test, disposed afterwards."""

    def __init__(self, url: str) -> None:
        self.engine = create_engine(url)
        self.factory = create_session_factory(self.engine)

    async def close(self) -> None:
        await self.engine.dispose()


async def test_a_partition_past_retention_is_summarised_and_dropped(
    database_url: str,
) -> None:
    database = Database(database_url)
    today = datetime.now(UTC).date()
    old_day = today - timedelta(days=10)
    partition = f"ping_results_{old_day:%Y%m%d}"

    try:
        async with session_scope(database.factory) as session:
            repository = MaintenanceRepository(session)
            await repository.ensure_partition(old_day)
            host = await HostRepository(session).add(name="retention", address="10.9.9.7")
            await PingResultRepository(session).add_many(
                [
                    NewPingResult(host.id, midnight(old_day).replace(hour=3), "reply", 10.0),
                    NewPingResult(host.id, midnight(old_day).replace(hour=3, minute=5), "timeout"),
                ]
            )
            host_id = host.id

        service = MaintenanceService(database.factory)
        report = await service.run_once()

        assert partition in report.dropped_partitions
        assert report.partitions_dropped >= 1

        async with session_scope(database.factory) as session:
            partitions = await MaintenanceRepository(session).partitions()
            assert partition not in {info.name for info in partitions}

            hourly = (
                await session.execute(
                    text(
                        "SELECT sent, received, min_rtt_ms, sum_rtt_ms, max_rtt_ms "
                        "FROM ping_hourly WHERE host_id = :host_id AND bucket_start = :bucket"
                    ),
                    {"host_id": host_id, "bucket": midnight(old_day).replace(hour=3)},
                )
            ).one()
            assert hourly.sent == 2
            assert hourly.received == 1
            assert hourly.min_rtt_ms == 10.0
            assert hourly.max_rtt_ms == 10.0

            await HostRepository(session).delete(host_id)
    finally:
        await database.close()


async def test_the_partition_window_is_kept_ahead_of_today(database_url: str) -> None:
    database = Database(database_url)
    today = datetime.now(UTC).date()
    policy = RetentionPolicy(partition_days_ahead=3)

    try:
        report = await MaintenanceService(database.factory, policy=policy).run_once()

        async with session_scope(database.factory) as session:
            partitions = {info.day for info in await MaintenanceRepository(session).partitions()}

        assert report.partitions_ensured >= 5
        for offset in range(-1, policy.partition_days_ahead + 1):
            assert today + timedelta(days=offset) in partitions
    finally:
        await database.close()


async def test_hourly_summaries_past_retention_are_deleted(database_url: str) -> None:
    database = Database(database_url)
    today = datetime.now(UTC).date()
    old_hour = midnight(today - timedelta(days=400))
    recent_hour = midnight(today - timedelta(days=1))

    try:
        async with session_scope(database.factory) as session:
            host = await HostRepository(session).add(name="hourly", address="10.9.9.6")
            for bucket in (old_hour, recent_hour):
                await session.execute(
                    text(
                        "INSERT INTO ping_hourly (host_id, bucket_start, sent, received) "
                        "VALUES (:host_id, :bucket, 10, 10)"
                    ),
                    {"host_id": host.id, "bucket": bucket},
                )
            host_id = host.id

        report = await MaintenanceService(database.factory).run_once()

        assert report.hourly_deleted >= 1

        async with session_scope(database.factory) as session:
            remaining = (
                await session.execute(
                    text("SELECT count(*) FROM ping_hourly WHERE host_id = :host_id"),
                    {"host_id": host_id},
                )
            ).scalar_one()
            assert remaining == 1, "the recent hour must survive"
            await HostRepository(session).delete(host_id)
    finally:
        await database.close()


async def test_events_past_retention_are_deleted(database_url: str) -> None:
    database = Database(database_url)
    today = datetime.now(UTC).date()

    try:
        async with session_scope(database.factory) as session:
            host = await HostRepository(session).add(name="events", address="10.9.9.5")
            await session.execute(
                text(
                    "INSERT INTO status_events (host_id, down_at, up_at) "
                    "VALUES (:host_id, :old, :old), (:host_id, :recent, NULL)"
                ),
                {
                    "host_id": host.id,
                    "old": midnight(today - timedelta(days=400)),
                    "recent": midnight(today - timedelta(days=2)),
                },
            )
            host_id = host.id

        report = await MaintenanceService(database.factory).run_once()

        assert report.events_deleted == 1

        async with session_scope(database.factory) as session:
            remaining = (
                await session.execute(
                    text("SELECT count(*) FROM status_events WHERE host_id = :host_id"),
                    {"host_id": host_id},
                )
            ).scalar_one()
            assert remaining == 1
            await HostRepository(session).delete(host_id)
    finally:
        await database.close()


async def test_expired_sessions_are_deleted(database_url: str) -> None:
    database = Database(database_url)
    now = datetime.now(UTC)

    try:
        async with session_scope(database.factory) as session:
            await session.execute(
                text(
                    "INSERT INTO users (username, password_hash) "
                    "VALUES ('retention-user', 'not-a-real-hash')"
                )
            )
            user_id = (
                await session.execute(
                    text("SELECT id FROM users WHERE username = 'retention-user'")
                )
            ).scalar_one()

            await session.execute(
                text(
                    "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES "
                    "(:expired, :user, :past), (:live, :user, :future)"
                ),
                {
                    "expired": "a" * 64,
                    "live": "b" * 64,
                    "user": user_id,
                    "past": now - timedelta(hours=1),
                    "future": now + timedelta(hours=1),
                },
            )

        report = await MaintenanceService(database.factory).run_once()

        assert report.sessions_deleted == 1

        async with session_scope(database.factory) as session:
            remaining = (
                await session.execute(
                    text("SELECT count(*) FROM sessions WHERE user_id = :user_id"),
                    {"user_id": user_id},
                )
            ).scalar_one()
            assert remaining == 1
            await session.execute(
                text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id}
            )
    finally:
        await database.close()


async def test_a_dropped_partition_name_is_validated(database_url: str) -> None:
    database = Database(database_url)
    try:
        async with session_scope(database.factory) as session:
            with pytest.raises(ValueError, match="not a ping_results partition"):
                await MaintenanceRepository(session).drop_partition("hosts")
    finally:
        await database.close()
