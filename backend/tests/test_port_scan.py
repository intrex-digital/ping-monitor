"""The Port Scan runner: policy, rate limit, results, and the API route."""

import logging
from collections.abc import Callable
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.network.fake import FakePinger
from app.network.results import PingOutcome, PingResult
from app.network.tcp import TcpProbe
from app.services.lookup_tools import PortScanRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator


def mock_result(
    outcome: PingOutcome,
    rtt_ms: float | None = None,
    error: str | None = None,
) -> PingResult:
    return PingResult(outcome=outcome, rtt_ms=rtt_ms, error=error)


def open_result() -> PingResult:
    return mock_result(PingOutcome.REPLY, rtt_ms=1.5)


def closed_result() -> PingResult:
    return mock_result(PingOutcome.ERROR, error="Connection refused")


def filtered_result() -> PingResult:
    return mock_result(PingOutcome.TIMEOUT)


class FakeTcpProbe:
    def __init__(self, results: dict[int, PingResult]) -> None:
        self._results = results
        self.called: list[int] = []

    def probe(self, address: str, *, port: int, timeout_ms: int = 800) -> PingResult:
        self.called.append(port)
        return self._results.get(port, closed_result())


async def events_for(runner: PortScanRunner) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    await runner.run(
        "run-1",
        target="10.0.0.1",
        ports=(22, 80, 443),
        client="c1",
        emit=events.append,
    )
    return events


def result_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "result")


def finished_of(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(event for event in events if event["event"] == "finished")


def test_a_scan_reports_open_closed_and_filtered_states() -> None:
    import asyncio

    probe = FakeTcpProbe({22: open_result(), 80: closed_result(), 443: filtered_result()})
    runner = PortScanRunner(
        LookupPolicy(Settings()),
        LookupRateLimiter(),
        tcp=cast(TcpProbe, probe),
    )
    events = asyncio.run(events_for(runner))
    result = result_of(events)
    finished = finished_of(events)
    assert result["address"] == "10.0.0.1"
    assert result["scanned"] == 3
    assert finished["ok"] is True
    assert finished["open"] == 1
    assert finished["closed"] == 1
    assert finished["filtered"] == 1


async def test_an_unresolved_hostname_is_refused_before_any_query() -> None:
    calls: list[int] = []

    class ProbeStub:
        def probe(self, address: str, *, port: int, timeout_ms: int = 800) -> PingResult:
            calls.append(port)
            return mock_result(PingOutcome.ERROR, error="nope")

    runner = PortScanRunner(
        LookupPolicy(Settings()),
        LookupRateLimiter(),
        tcp=cast(TcpProbe, ProbeStub()),
    )
    emitted: list[dict[str, Any]] = []
    await runner.run("run-1", "not-a-host", ports=(22,), client="c1", emit=emitted.append)
    assert len(emitted) >= 2
    assert calls == []


async def test_rate_limit_refuses_a_second_run() -> None:
    probe = FakeTcpProbe({22: open_result()})
    runner = PortScanRunner(
        LookupPolicy(Settings()),
        LookupRateLimiter(max_calls=1),
        tcp=cast(TcpProbe, probe),
    )
    await runner.run("run-1", target="10.0.0.1", ports=(22,), client="c1", emit=lambda _e: None)
    events: list[dict[str, Any]] = []
    await runner.run("run-2", target="10.0.0.1", ports=(22,), client="c1", emit=events.append)
    assert result_of(events)["error"] is not None


async def test_the_run_is_audited(caplog: pytest.LogCaptureFixture) -> None:
    probe = FakeTcpProbe({22: open_result()})
    runner = PortScanRunner(
        LookupPolicy(Settings()),
        LookupRateLimiter(),
        tcp=cast(TcpProbe, probe),
    )
    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
        await runner.run("run-1", target="10.0.0.1", ports=(22,), client="c1", emit=lambda _e: None)
    messages = [record.message for record in caplog.records if "tool.port_scan" in record.message]
    assert any("outcome='ok'" in message for message in messages)


def test_the_api_route_starts_a_session_protected_run() -> None:
    class FakeRunner:
        def run(
            self,
            run_id: str,
            target: str,
            ports: tuple[int, ...],
            client: str,
            emit: Callable[[dict[str, Any]], None],
        ) -> None:
            emit(
                {
                    "run_id": run_id,
                    "tool": "port_scan",
                    "event": "started",
                    "address": target,
                    "ports": len(ports),
                    "at": "",
                }
            )

    _ = FakeRunner
    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=ToolService(FakePinger()),
    )
    client = TestClient(app)
    assert client.post("/api/tools/port-scan", json={"target": "10.0.0.1"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    response = client.post("/api/tools/port-scan", json={"target": "10.0.0.1", "ports": "22,80"})
    assert response.status_code == 202
    assert response.json()["run_id"]
