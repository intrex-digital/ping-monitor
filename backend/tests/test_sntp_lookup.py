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
    chosen = (
        settings
        if settings is not None
        else Settings.from_environment({SNTP_SERVER_ENV: "10.0.0.1"})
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
    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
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


async def test_tool_service_dispatches_sntp_and_dns_without_crashing() -> None:
    import asyncio

    from app.core.config import DNS_RESOLVER_ENV, EXTERNAL_LOOKUPS_ENV
    from app.network.lookup.dns_rr import DnsLookup, DnsRecord
    from app.services.lookup_tools import DnsLookupRunner

    emitted: list[dict[str, Any]] = []

    class RecordingHub:
        def publish_tool(self, event: dict[str, Any]) -> None:
            emitted.append(event)

    settings = Settings.from_environment(
        {
            EXTERNAL_LOOKUPS_ENV: "1",
            SNTP_SERVER_ENV: "10.0.0.1",
            DNS_RESOLVER_ENV: "1.1.1.1",
        }
    )
    policy = LookupPolicy(settings)
    limiter = LookupRateLimiter()

    sntp_runner = SntpLookupRunner(
        policy,
        limiter,
        query=successful_query,
        pool_query=lambda _org: [successful_query("0.pool.ntp.org")],
        server="10.0.0.1",
    )
    dns_runner = DnsLookupRunner(
        policy,
        limiter,
        query=lambda target, rtype, resolver, **_kw: DnsLookup(
            query=target,
            record_type=rtype,
            resolver=resolver or "1.1.1.1",
            records=(DnsRecord("A", target, "93.184.216.34", 300),),
            duration_ms=4.2,
        ),
        resolver="1.1.1.1",
    )
    service = ToolService(
        FakePinger(),
        hub=RecordingHub(),
        lookup_policy=policy,
        lookup_limiter=limiter,
        sntp_lookup=sntp_runner,
        dns_lookup=dns_runner,
    )

    sntp_pool_id = await service.start_sntp_lookup(organization="pool.ntp.org", client="1.2.3.4")
    sntp_cfg_id = await service.start_sntp_lookup(client="1.2.3.4")
    dns_id = await service.start_dns_lookup(
        "example.com", "A", resolver="1.1.1.1", client="1.2.3.4"
    )
    dns_default_id = await service.start_dns_lookup("example.com", "ALL", client="1.2.3.4")

    await asyncio.sleep(0.05)
    for task in list(service._tasks.values()):
        await task

    for run_id in (sntp_pool_id, sntp_cfg_id, dns_id, dns_default_id):
        run_events = [item for item in emitted if item.get("run_id") == run_id]
        assert not any(item["event"] == "failed" for item in run_events), run_events
        finished = next(item for item in run_events if item["event"] == "finished")
        assert finished["ok"] is True, run_events
