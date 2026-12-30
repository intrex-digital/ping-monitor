"""Tests for the host API and the import endpoints.

These need PostgreSQL: they run against the test database, with a recording monitor standing in for
the engine so the reload can be observed without sending a packet.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.main import create_app
from app.monitor.runner import EngineRunner
from app.services.hosts import HostService
from app.services.importing import HostImportService
from tests.fakes import PASSWORD, FakeAuthenticator

pytestmark = pytest.mark.integration


class RecordingMonitor:
    """Stands in for the running engine and records reloads."""

    def __init__(self) -> None:
        self.reloads = 0

    async def reload(self) -> int:
        self.reloads += 1
        return self.reloads


def make_engine(url: str) -> AsyncEngine:
    """An engine with no pool.

    TestClient runs the application in its own event loop, and a pooled asyncpg connection
    the loop that opened it, so a pool would be reused across loops and fail at teardown.
    """
    return create_async_engine(url, poolclass=NullPool)


@dataclass
class Api:
    client: TestClient
    monitor: RecordingMonitor
    factory: async_sessionmaker[AsyncSession]


@pytest.fixture
async def api(database_url: str) -> AsyncIterator[Api]:
    engine: AsyncEngine = make_engine(database_url)
    factory = create_session_factory(engine)
    monitor = RecordingMonitor()

    application = create_app(
        FakeAuthenticator(),
        host_service=HostService(factory, monitor=monitor),
        import_service=HostImportService(factory, monitor=monitor),
    )
    client = TestClient(application)
    client.post("/api/auth/login", json={"password": PASSWORD})

    try:
        yield Api(client=client, monitor=monitor, factory=factory)
    finally:
        async with session_scope(factory) as session:
            await session.execute(
                text("DELETE FROM targets WHERE legacy_host_id IN (SELECT id FROM hosts)")
            )
            await session.execute(text("DELETE FROM hosts"))
        await engine.dispose()


def make_host(name: str = "core-1", address: str | None = None) -> dict[str, object]:
    return {
        "name": name,
        "address": address if address is not None else f"10.0.{uuid.uuid4().int % 250}.1",
    }


async def test_the_host_list_starts_empty(api: Api) -> None:
    response = api.client.get("/api/hosts")

    assert response.status_code == 200
    assert response.json() == []


async def test_a_host_can_be_added_and_then_listed(api: Api) -> None:
    created = api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "core-1"
    assert body["address"] == "10.0.0.1"
    assert body["enabled"] is True

    listed = api.client.get("/api/hosts").json()
    assert [host["address"] for host in listed] == ["10.0.0.1"]


async def test_host_crud_manages_one_linked_target(api: Api) -> None:
    created = api.client.post(
        "/api/hosts",
        json={
            "name": "web-1",
            "address": "10.0.0.10",
            "protocol": "tcp",
            "port": 443,
            "interval_ms": 7000,
            "timeout_ms": 900,
            "payload_bytes": 32,
            "df_flag": True,
            "dscp": 12,
            "dns_check_enabled": True,
        },
    )
    assert created.status_code == 201
    host = created.json()
    assert host["target_id"] is not None
    assert (host["protocol"], host["port"], host["interval_ms"]) == ("tcp", 443, 7000)

    async with session_scope(api.factory) as session:
        target = await session.execute(
            text(
                "SELECT protocol, port, interval_ms, timeout_ms, legacy_host_id, "
                "show_in_target_list "
                "FROM targets WHERE id = :target_id"
            ),
            {"target_id": host["target_id"]},
        )
        assert tuple(target.one()) == ("tcp", 443, 7000, 900, host["id"], False)

    updated = api.client.patch(
        f"/api/hosts/{host['id']}",
        json={"protocol": "udp", "port": 53, "enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    assert (updated.json()["protocol"], updated.json()["port"]) == ("udp", 53)

    assert api.client.delete(f"/api/hosts/{host['id']}").status_code == 204
    async with session_scope(api.factory) as session:
        remaining = await session.scalar(
            text("SELECT count(*) FROM targets WHERE id = :target_id"),
            {"target_id": host["target_id"]},
        )
        assert remaining == 0


async def test_adding_a_host_tells_the_engine(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})

    assert api.monitor.reloads == 1


async def test_an_invalid_address_is_refused(api: Api) -> None:
    response = api.client.post("/api/hosts", json={"name": "bad", "address": "not an address"})

    assert response.status_code == 422
    assert response.json()["detail"] == "Enter a valid IPv4 address or hostname"


async def test_a_hostname_is_accepted(api: Api) -> None:
    response = api.client.post("/api/hosts", json={"name": "router", "address": "Router.LAN"})

    assert response.status_code == 201
    assert response.json()["address"] == "router.lan"


async def test_a_duplicate_address_is_refused(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})

    response = api.client.post("/api/hosts", json={"name": "core-2", "address": "10.0.0.1"})

    assert response.status_code == 409
    assert "already monitored" in response.json()["detail"]


async def test_spacing_in_an_address_is_normalised(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})

    response = api.client.post("/api/hosts", json={"name": "core-2", "address": " 10.0.0.1 "})

    # Normalising the address is what stops the same host appearing twice.
    assert response.status_code == 409
    assert len(api.client.get("/api/hosts").json()) == 1


async def test_a_host_can_be_edited(api: Api) -> None:
    created = api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"}).json()

    response = api.client.patch(
        f"/api/hosts/{created['id']}", json={"name": "core-1 renamed", "notes": "rack 4"}
    )

    assert response.status_code == 200
    assert response.json()["name"] == "core-1 renamed"
    assert response.json()["notes"] == "rack 4"
    assert api.monitor.reloads == 2


async def test_a_host_can_be_paused_and_resumed(api: Api) -> None:
    created = api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"}).json()

    paused = api.client.patch(f"/api/hosts/{created['id']}", json={"enabled": False})
    assert paused.status_code == 200
    assert paused.json()["enabled"] is False

    resumed = api.client.patch(f"/api/hosts/{created['id']}", json={"enabled": True})
    assert resumed.json()["enabled"] is True


async def test_editing_an_unknown_host_is_a_404(api: Api) -> None:
    assert api.client.patch("/api/hosts/999999", json={"name": "x"}).status_code == 404


async def test_editing_to_an_address_another_host_uses_is_refused(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})
    second = api.client.post("/api/hosts", json={"name": "core-2", "address": "10.0.0.2"}).json()

    response = api.client.patch(f"/api/hosts/{second['id']}", json={"address": "10.0.0.1"})

    assert response.status_code == 409


async def test_a_host_can_be_removed(api: Api) -> None:
    created = api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"}).json()

    assert api.client.delete(f"/api/hosts/{created['id']}").status_code == 204
    assert api.client.get("/api/hosts").json() == []
    assert api.client.delete(f"/api/hosts/{created['id']}").status_code == 404


async def test_the_host_routes_need_a_session(api: Api) -> None:
    api.client.post("/api/auth/logout")

    assert api.client.get("/api/hosts").status_code == 401
    assert api.client.post("/api/hosts", json=make_host()).status_code == 401


async def test_the_sample_file_can_be_downloaded(api: Api) -> None:
    response = api.client.get("/api/hosts/import/sample")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text.splitlines()[0] == "name,address,group,notes"
    assert "attachment" in response.headers["content-disposition"]


async def test_a_preview_classifies_the_rows(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})
    content = (
        "name,address,group,notes\n"
        "new-host,10.0.0.2,core,second\n"
        "existing,10.0.0.1,core,duplicate\n"
        "broken,10.0.0.256,,\n"
        "again,10.0.0.2,,repeated inside the file\n"
    )

    response = api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["valid_count"], body["duplicate_count"], body["invalid_count"]) == (1, 2, 1)
    assert body["had_header"] is True
    assert [row["status"] for row in body["rows"]] == [
        "valid",
        "duplicate",
        "invalid",
        "duplicate",
    ]
    assert "Enter a valid IPv4 address or hostname" in body["rows"][2]["reason"]


async def test_a_preview_writes_nothing(api: Api) -> None:
    content = "name,address\nnew-host,10.0.0.9\n"

    api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    assert api.client.get("/api/hosts").json() == []


async def test_an_import_adds_one_hundred_hosts(api: Api) -> None:
    lines = ["name,address"] + [
        f"host-{index},10.1.{index // 250}.{index % 250 + 1}" for index in range(100)
    ]
    content = "\n".join(lines) + "\n"

    response = api.client.post(
        "/api/hosts/import",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    assert response.status_code == 200
    assert response.json()["imported"] == 100
    assert len(api.client.get("/api/hosts").json()) == 100
    async with session_scope(api.factory) as session:
        visible_targets = await session.scalar(
            text(
                "SELECT count(*) FROM targets "
                "WHERE show_in_target_list AND host_or_ip LIKE '10.1.%'"
            )
        )
    assert visible_targets == 0


async def test_an_import_skips_duplicates_and_invalid_rows(api: Api) -> None:
    api.client.post("/api/hosts", json={"name": "core-1", "address": "10.0.0.1"})
    content = "name,address\nexisting,10.0.0.1\nnew,10.0.0.2\nbroken,10.0.0.256\n"

    response = api.client.post(
        "/api/hosts/import",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    body = response.json()
    assert (body["imported"], body["duplicates"], body["invalid"]) == (1, 1, 1)
    assert len(api.client.get("/api/hosts").json()) == 2


async def test_a_tab_separated_file_is_understood(api: Api) -> None:
    content = "name\taddress\ncore-1\t10.0.0.1\n"

    response = api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.tsv", content.encode("utf-8"), "text/plain")},
    )

    body = response.json()
    assert body["valid_count"] == 1
    assert body["delimiter"] == "\t"


async def test_a_file_saved_in_windows_1252_is_understood(api: Api) -> None:
    content = "name,address\ncafé,10.0.0.1\n".encode("cp1252")

    response = api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.csv", content, "text/csv")},
    )

    body = response.json()
    assert body["encoding"] == "cp1252"
    assert body["rows"][0]["name"] == "café"


async def test_a_file_without_a_header_is_read_as_name_then_address(api: Api) -> None:
    content = "core-1,10.0.0.1\ncore-2,10.0.0.2\n"

    response = api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    body = response.json()
    assert body["had_header"] is False
    assert body["valid_count"] == 2


async def test_an_empty_file_is_refused(api: Api) -> None:
    response = api.client.post(
        "/api/hosts/import/preview",
        files={"file": ("hosts.csv", b"", "text/csv")},
    )

    assert response.status_code == 422
    assert "empty" in response.json()["detail"]


async def test_an_import_tells_the_engine(api: Api) -> None:
    content = "name,address\ncore-1,10.0.0.1\n"

    api.client.post(
        "/api/hosts/import",
        files={"file": ("hosts.csv", content.encode("utf-8"), "text/csv")},
    )

    assert api.monitor.reloads == 1


async def test_the_engine_reloads_hosts_without_a_restart(database_url: str) -> None:
    """The engine the API starts picks up a host added through the API."""
    from app.monitor.engine import EngineConfig
    from app.network.results import PingResult

    class QuietPinger:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def ping(
            self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None
        ) -> PingResult:
            self.calls.append(address)
            return PingResult.reply(1.0)

    engine = make_engine(database_url)
    factory = create_session_factory(engine)
    pinger = QuietPinger()
    runner = EngineRunner(
        factory,
        config=EngineConfig(interval_seconds=0.05, retry_seconds=0.05, tick_seconds=0.01),
        pinger=pinger,
        run_maintenance=False,
    )

    try:
        async with session_scope(factory) as session:
            await session.execute(text("DELETE FROM hosts"))

        application = create_app(
            FakeAuthenticator(),
            runner=runner,
            host_service=HostService(factory, monitor=runner),
            import_service=HostImportService(factory, monitor=runner),
        )

        with TestClient(application) as client:
            client.post("/api/auth/login", json={"password": PASSWORD})
            assert runner.engine is not None
            assert runner.engine.scheduled_hosts == 0

            created = client.post("/api/hosts", json={"name": "live", "address": "127.0.0.1"})
            assert created.status_code == 201

            # The engine was told without being restarted, and starts pinging the new host.
            assert runner.engine.scheduled_hosts == 1
            for _ in range(100):
                if pinger.calls:
                    break
                await asyncio.sleep(0.02)
            assert pinger.calls
    finally:
        async with session_scope(factory) as session:
            await session.execute(text("DELETE FROM hosts"))
        await engine.dispose()
