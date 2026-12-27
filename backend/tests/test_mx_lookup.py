"""MX Lookup: records, TTL cache, readable failures, audit and the API route."""

import logging
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import DNS_RESOLVER_ENV, Settings
from app.main import create_app
from app.network.fake import FakePinger
from app.network.lookup.dns_rr import MxLookup, MxRecord
from app.services.lookup_tools import MxLookupRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator

RECORDS = (MxRecord(10, "mail.example.com", 300), MxRecord(20, "backup.example.com", 300))


def successful_query(domain: str, resolver: str | None) -> MxLookup:
    return MxLookup(domain, resolver or "system", RECORDS, 1.5)


def failing_query(domain: str, resolver: str | None) -> MxLookup:
    return MxLookup(domain, resolver or "system", (), 2.0, "the resolver failed")


def make_runner(
    *,
    settings: Settings | None = None,
    query: Callable[[str, str | None], MxLookup] = successful_query,
    resolver: str | None = "192.168.1.1",
) -> MxLookupRunner:
    chosen = (
        settings
        if settings is not None
        else Settings.from_environment({DNS_RESOLVER_ENV: "192.168.1.1"})
    )
    return MxLookupRunner(
        LookupPolicy(chosen),
        LookupRateLimiter(),
        query=query,
        resolver=resolver,
    )


async def events_for(runner: MxLookupRunner) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    await runner.run("run-1", "example.com", "1.2.3.4", events.append)
    return events


def result_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "result")


def finished_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "finished")


async def test_records_and_timing_are_streamed() -> None:
    events = await events_for(make_runner())
    result = result_of(events)
    assert result["query"] == "example.com"
    assert result["resolver"] == "192.168.1.1"
    assert result["records"] == [
        {"preference": 10, "exchange": "mail.example.com", "ttl": 300},
        {"preference": 20, "exchange": "backup.example.com", "ttl": 300},
    ]
    assert result["lookup_ms"] == 1.5
    assert result["cached"] is False
    assert finished_of(events)["ok"] is True
    assert finished_of(events)["found"] == 2


async def test_a_second_lookup_is_served_from_the_cache() -> None:
    calls: list[str] = []

    def counting(domain: str, resolver: str | None) -> MxLookup:
        calls.append(domain)
        return successful_query(domain, resolver)

    runner = make_runner(query=counting)
    assert result_of(await events_for(runner))["cached"] is False
    second = await events_for(runner)
    assert result_of(second)["cached"] is True
    assert calls == ["example.com"]


async def test_a_resolver_error_is_a_readable_partial_result() -> None:
    events = await events_for(make_runner(query=failing_query))
    result = result_of(events)
    assert result["error"] == "the resolver failed"
    assert result["records"] == []
    assert finished_of(events)["ok"] is False


async def test_an_external_resolver_needs_the_master_switch() -> None:
    runner = make_runner(settings=Settings(), resolver=None)
    events = await events_for(runner)
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in result_of(events)["error"]
    assert finished_of(events)["ok"] is False


async def test_the_run_is_audited(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
        await events_for(make_runner())
    messages = [record.message for record in caplog.records if "tool.mx_lookup" in record.message]
    assert any("outcome='ok'" in message for message in messages)
    assert any("1.2.3.4" in message for message in messages)


def test_the_api_route_starts_a_session_protected_run() -> None:
    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=ToolService(FakePinger(), mx_lookup=make_runner()),
    )
    client = TestClient(app)
    assert client.post("/api/tools/mx-lookup", json={"domain": "example.com"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    response = client.post("/api/tools/mx-lookup", json={"domain": "example.com"})
    assert response.status_code == 202
    assert response.json()["run_id"]
    assert client.post("/api/tools/mx-lookup", json={"domain": "bad url"}).status_code == 422
