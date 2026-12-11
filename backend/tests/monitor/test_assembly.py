"""Integration tests for assembling the engine from the database."""

from datetime import UTC, datetime

import pytest

from app.core.database import create_engine, create_session_factory, session_scope
from app.monitor.assembly import build_engine, load_targets
from app.repositories import HostRepository, StatusEventRepository

pytestmark = pytest.mark.integration


async def test_targets_are_loaded_from_the_hosts_table(database_url: str) -> None:
    # Set up in one committed transaction, because load_targets opens its own session and would
    # not see rows that are still uncommitted.
    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as session:
            hosts = HostRepository(session)
            await hosts.add(name="core-1", address="10.8.0.1")
            paused = await hosts.add(name="core-2", address="10.8.0.2")
            await hosts.set_enabled(paused.id, enabled=False)

        targets = await load_targets(factory)

        assert {target.name for target in targets} == {"core-1", "core-2"}
        assert next(target for target in targets if target.name == "core-2").enabled is False

        async with session_scope(factory) as cleanup:
            for target in targets:
                await HostRepository(cleanup).delete(target.id)
    finally:
        await engine.dispose()


async def test_an_engine_built_after_a_restart_resumes_the_open_outage(
    database_url: str,
) -> None:
    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as session:
            host = await HostRepository(session).add(name="down-host", address="10.8.0.3")
            await StatusEventRepository(session).open(host.id, down_at=datetime.now(UTC))
            host_id = host.id

        monitor = await build_engine(factory)

        assert host_id in monitor.open_outages

        async with session_scope(factory) as cleanup:
            await HostRepository(cleanup).delete(host_id)
    finally:
        await engine.dispose()
