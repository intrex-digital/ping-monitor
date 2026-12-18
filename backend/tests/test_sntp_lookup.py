"""SNTP Lookup: the runner, its policy and audit, and the API route."""

import logging
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import SNTP_SERVER_ENV, Settings
from app.main import create_app
from app.network.fake import FakePinger
from app.network.lookup.sntp import SntpLookup
from app.services.lookup_tools import SntpLookupRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator


def successful_query(server: str) -> SntpLookup:
    return SntpLookup(
        server=server,
        stratum=2,
        reference="GPS",
        offset_ms=-1.5,
        delay_ms=2.25,
        server_time="2026-12-18T10:00:00+00:00",
        duration_ms=12.0,
    )


def failing_query(server: str) -> SntpLookup:
    return SntpLookup(server=server, error="No reply before the timeout", duration_ms=12.0)


def make_runner(
    *,
    settings: Settings | None = None,
    query: Callable[[str], SntpLookup] = successful_query,
    server: str | None = "10.0.0.1",
) -> SntpLookupRunner:
    chosen = settings if settings is not None else Settings.from_environment(
        {SNTP_SERVER_ENV: "10.0.0.1"}
    )
    return SntpLookupRunner(
        LookupPolicy(chosen),
        LookupRateLimiter(),
        query=query,
        server=server,
    )


async def events_for(runner: SntpLookupRunner) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    await runner.run("run-1", "1.2.3.4", events.append)
    return events


def result_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "result")


def finished_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "finished")


async def test_a_time_check_reports_offset_delay_and_a_read_only_note() -> None:
    events = await events_for(make_runner())
    result = result_of(events)
    assert result["address"] == "10.0.0.1"
    assert result["stratum"] == 2
    assert result["offset_ms"] == -1.5
    assert result["delay_ms"] == 2.25
    assert "read-only" in result["detail"]
    assert finished_of(events)["ok"] is True


async def test_a_server_failure_is_a_readable_result() -> None:
    events = await events_for(make_runner(query=failing_query))
    assert result_of(events)["error"] == "No reply before the timeout"
    assert finished_of(events)["ok"] is False


async def test_a_missing_server_is_refused_before_any_query() -> None:
    calls: list[str] = []

    def forbidden(server: str) -> SntpLookup:
        calls.append(server)
        return successful_query(server)

    runner = make_runner(settings=Settings(), query=forbidden, server=None)
    events = await events_for(runner)
    assert result_of(events)["error"] is not None
    assert calls == []


async def test_the_run_is_audited(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="pingmonitor.audit"):
        await events_for(make_runner())
    messages = [record.message for record in caplog.records if "tool.sntp_lookup" in record.message]
    assert any("outcome='ok'" in message for message in messages)
    assert any("1.2.3.4" in message for message in messages)


def test_the_api_route_starts_a_session_protected_run() -> None:
    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=ToolService(FakePinger(), sntp_lookup=make_runner()),
    )
    client = TestClient(app)
    assert client.post("/api/tools/sntp-lookup").status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    response = client.post("/api/tools/sntp-lookup")
    assert response.status_code == 202
    assert response.json()["run_id"]
