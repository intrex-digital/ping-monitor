"""Integration tests for the ping result repository."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import HostRepository, NewPingResult, PingResultRepository

pytestmark = pytest.mark.integration


async def test_a_batch_is_written_and_counted(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    results = PingResultRepository(session)
    now = datetime.now(UTC)

    written = await results.add_many(
        [
            NewPingResult(host.id, now, "reply", rtt_ms=12.0),
            NewPingResult(host.id, now + timedelta(seconds=5), "timeout"),
            NewPingResult(host.id, now + timedelta(seconds=10), "error", error="access denied"),
        ]
    )

    assert written == 3
    sent, received = await results.count_between(
        host.id, start=now - timedelta(minutes=1), end=now + timedelta(minutes=1)
    )
    assert (sent, received) == (3, 1)


async def test_an_empty_batch_writes_nothing(session: AsyncSession) -> None:
    assert await PingResultRepository(session).add_many([]) == 0


async def test_the_window_excludes_results_outside_it(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    results = PingResultRepository(session)
    now = datetime.now(UTC)
    await results.add_many([NewPingResult(host.id, now - timedelta(hours=2), "reply", 5.0)])

    sent, received = await results.count_between(host.id, start=now - timedelta(minutes=5), end=now)

    assert (sent, received) == (0, 0)


async def test_an_unknown_outcome_is_rejected_by_the_database(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")

    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await PingResultRepository(session).add_many(
                [NewPingResult(host.id, datetime.now(UTC), "maybe")]
            )


async def test_recent_returns_the_newest_first(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    results = PingResultRepository(session)
    now = datetime.now(UTC)
    await results.add_many(
        [
            NewPingResult(host.id, now - timedelta(seconds=10), "reply", 40.0),
            NewPingResult(host.id, now, "reply", 10.0),
        ]
    )

    rows = await results.recent(host.id, limit=10)

    assert [row.rtt_ms for row in rows] == [10.0, 40.0]


async def test_deleting_a_host_takes_its_results_with_it(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1")
    now = datetime.now(UTC)
    await PingResultRepository(session).add_many([NewPingResult(host.id, now, "reply", 1.0)])

    await hosts.delete(host.id)

    sent, _ = await PingResultRepository(session).count_between(
        host.id, start=now - timedelta(minutes=1), end=now + timedelta(minutes=1)
    )
    assert sent == 0
