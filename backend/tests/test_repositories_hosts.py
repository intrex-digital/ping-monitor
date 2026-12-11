"""Integration tests for the host repository."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import HostRepository

pytestmark = pytest.mark.integration


async def test_add_stores_the_host_and_gives_it_an_id(session: AsyncSession) -> None:
    hosts = HostRepository(session)

    host = await hosts.add(name="core-1", address="10.0.0.1", group_name="core", notes="rack 3")

    assert host.id is not None
    stored = await hosts.get(host.id)
    assert stored is not None
    assert stored.name == "core-1"
    assert stored.group_name == "core"
    assert stored.enabled is True


async def test_two_hosts_cannot_share_an_address(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    await hosts.add(name="core-1", address="10.0.0.1")

    # The savepoint keeps the outer transaction usable after the expected failure.
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await hosts.add(name="core-2", address="10.0.0.1")


async def test_the_list_is_ordered_by_name(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    for name, address in (("zeta", "10.0.0.3"), ("alpha", "10.0.0.1"), ("mike", "10.0.0.2")):
        await hosts.add(name=name, address=address)

    assert [host.name for host in await hosts.list_all()] == ["alpha", "mike", "zeta"]


async def test_the_list_can_hold_only_enabled_hosts(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    keep = await hosts.add(name="up", address="10.0.0.1")
    pause = await hosts.add(name="paused", address="10.0.0.2")
    await hosts.set_enabled(pause.id, enabled=False)

    enabled = await hosts.list_all(enabled_only=True)

    assert [host.id for host in enabled] == [keep.id]


async def test_pausing_and_resuming_a_host(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1")

    assert await hosts.set_enabled(host.id, enabled=False) is True
    await session.refresh(host)
    assert host.enabled is False

    assert await hosts.set_enabled(host.id, enabled=True) is True
    await session.refresh(host)
    assert host.enabled is True


async def test_pausing_an_unknown_host_reports_that_nothing_changed(
    session: AsyncSession,
) -> None:
    assert await HostRepository(session).set_enabled(999_999, enabled=False) is False


async def test_update_changes_only_the_fields_it_is_given(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1", notes="keep me")

    updated = await hosts.update(host.id, name="core-1 renamed")

    assert updated is not None
    assert updated.name == "core-1 renamed"
    assert updated.notes == "keep me"


async def test_update_of_a_missing_host_returns_none(session: AsyncSession) -> None:
    assert await HostRepository(session).update(999_999, name="nope") is None


async def test_delete_removes_the_host(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1")

    assert await hosts.delete(host.id) is True
    assert await hosts.get(host.id) is None
    assert await hosts.delete(host.id) is False


async def test_find_by_address(session: AsyncSession) -> None:
    hosts = HostRepository(session)
    host = await hosts.add(name="core-1", address="10.0.0.1")

    found = await hosts.get_by_address("10.0.0.1")

    assert found is not None
    assert found.id == host.id
    assert await hosts.get_by_address("10.0.0.99") is None
