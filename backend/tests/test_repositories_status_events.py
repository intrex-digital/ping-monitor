"""Integration tests for the status event repository."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import HostRepository, StatusEventRepository

pytestmark = pytest.mark.integration


async def test_an_outage_is_opened_with_no_recovery(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    events = StatusEventRepository(session)
    down_at = datetime.now(UTC) - timedelta(minutes=3)

    event = await events.open(host.id, down_at=down_at)

    assert event.id is not None
    assert event.up_at is None
    open_event = await events.get_open(host.id)
    assert open_event is not None
    assert open_event.id == event.id


async def test_closing_an_outage_records_the_recovery(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    events = StatusEventRepository(session)
    down_at = datetime.now(UTC) - timedelta(minutes=3)
    await events.open(host.id, down_at=down_at)

    closed = await events.close_open(host.id, up_at=datetime.now(UTC))

    assert closed == 1
    assert await events.get_open(host.id) is None
    history = await events.list_for_host(host.id)
    assert history[0].up_at is not None


async def test_closing_when_nothing_is_open_changes_nothing(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")

    closed = await StatusEventRepository(session).close_open(host.id, up_at=datetime.now(UTC))

    assert closed == 0


async def test_the_open_list_is_what_a_restart_has_to_reconcile(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    events = StatusEventRepository(session)
    still_down = await hosts.add(name="down", address="10.0.0.1")
    recovered = await hosts.add(name="recovered", address="10.0.0.2")
    now = datetime.now(UTC)

    await events.open(still_down.id, down_at=now - timedelta(minutes=5))
    await events.open(recovered.id, down_at=now - timedelta(minutes=4))
    await events.close_open(recovered.id, up_at=now)

    open_events = await events.list_open()

    assert [event.host_id for event in open_events] == [still_down.id]


async def test_history_is_newest_first(session: AsyncSession) -> None:
    host = await HostRepository(session).add(name="core-1", address="10.0.0.1")
    events = StatusEventRepository(session)
    now = datetime.now(UTC)
    await events.open(host.id, down_at=now - timedelta(hours=2))
    await events.close_open(host.id, up_at=now - timedelta(hours=1))
    await events.open(host.id, down_at=now - timedelta(minutes=10))

    history = await events.list_for_host(host.id)

    assert len(history) == 2
    assert history[0].down_at > history[1].down_at


async def test_deleting_a_host_takes_its_events_with_it(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1")
    events = StatusEventRepository(session)
    await events.open(host.id, down_at=datetime.now(UTC))

    await hosts.delete(host.id)

    assert list(await events.list_for_host(host.id)) == []
