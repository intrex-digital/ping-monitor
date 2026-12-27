"""MAC Lookup: runner outcomes, limits, audit and the session-protected API route."""

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.network.fake import FakePinger
from app.network.lookup.oui import OuiRegistry
from app.services.lookup_tools import MacLookupRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator

ENTRIES = {"001122": "MA-L vendor", "001122334": "MA-S vendor"}


class Collector:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def publish_tool(self, event: dict[str, Any]) -> None:
        self.events.append(event)


def make_runner(
    *,
    settings: Settings | None = None,
    max_calls: int = 10,
    entries: dict[str, str] | None = None,
) -> MacLookupRunner:
    return MacLookupRunner(
        LookupPolicy(settings if settings is not None else Settings()),
        LookupRateLimiter(max_calls=max_calls),
        OuiRegistry(entries=ENTRIES if entries is None else entries),
    )


async def events_for(
    mac: str,
    *,
    settings: Settings | None = None,
    max_calls: int = 10,
    entries: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    runner = make_runner(settings=settings, max_calls=max_calls, entries=entries)
    await runner.run("run-1", mac, "1.2.3.4", events.append)
    return events


def result_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "result")


def finished_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "finished")


async def test_a_registered_mac_reports_vendor_and_assignment() -> None:
    events = await events_for("00:11:22:33:44:55")
    assert events[0]["event"] == "started"
    result = result_of(events)
    assert result["classification"] == "registered"
    assert result["vendor"] == "MA-S vendor"
    assert result["prefix"] == "001122334"
    assert result["bits"] == 36
    assert finished_of(events)["ok"] is True


async def test_a_locally_administered_mac_has_no_vendor() -> None:
    events = await events_for("02:00:00:00:00:00")
    result = result_of(events)
    assert result["classification"] == "locally-administered"
    assert result["vendor"] is None
    assert "Locally administered" in result["detail"]


async def test_an_unassigned_mac_is_not_found_without_an_error() -> None:
    events = await events_for("11:22:33:44:55:66")
    result = result_of(events)
    assert result["classification"] == "not-found"
    assert result.get("error") is None
    assert finished_of(events)["ok"] is True


async def test_a_disabled_source_returns_a_readable_refusal() -> None:
    events = await events_for("00:11:22:33:44:55", settings=Settings(oui_db=None))
    result = result_of(events)
    assert result["error"] is not None
    assert "OUI registry" in result["error"]
    assert finished_of(events)["ok"] is False


async def test_the_rate_limit_refuses_the_second_lookup() -> None:
    runner = make_runner(max_calls=1)
    first: list[dict[str, Any]] = []
    second: list[dict[str, Any]] = []
    await runner.run("run-1", "00:11:22:33:44:55", "1.2.3.4", first.append)
    await runner.run("run-2", "00:11:22:33:44:55", "1.2.3.4", second.append)
    assert finished_of(first)["ok"] is True
    assert "too many" in result_of(second)["error"]


async def test_the_run_is_audited(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
        await events_for("00:11:22:33:44:55")
    records = [record.message for record in caplog.records if "tool.mac_lookup" in record.message]
    assert any("outcome='registered'" in record for record in records)
    assert any("1.2.3.4" in record for record in records)


def test_the_api_route_starts_a_session_protected_run() -> None:
    tools = ToolService(FakePinger(), oui_registry=OuiRegistry(entries=ENTRIES))
    app = create_app(authenticator=FakeAuthenticator(), tools=tools)
    client = TestClient(app)
    assert client.post("/api/tools/mac-lookup", json={"address": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    response = client.post("/api/tools/mac-lookup", json={"address": "00:11:22:33:44:55"})
    assert response.status_code == 202
    assert response.json()["run_id"]


def test_the_api_route_refuses_an_invalid_mac_and_a_guest() -> None:
    tools = ToolService(FakePinger(), oui_registry=OuiRegistry(entries=ENTRIES))
    app = create_app(authenticator=FakeAuthenticator(), tools=tools)
    client = TestClient(app)
    assert client.post("/api/tools/mac-lookup", json={"address": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    response = client.post("/api/tools/mac-lookup", json={"address": "nope"})
    assert response.status_code == 422
