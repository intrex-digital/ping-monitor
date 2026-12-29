"""Tests for the on-demand ping and traceroute."""

import asyncio
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.network.dns_lookup import NameLookup
from app.network.ip_status import IP_SUCCESS, IP_TTL_EXPIRED_TRANSIT
from app.network.results import PingResult
from app.services.tools import (
    MAX_HOPS,
    MAX_PING_COUNT,
    PATHING_PROBES,
    InvalidTargetError,
    ToolBusyError,
    ToolRunHistory,
    ToolService,
    validate_count,
    validate_target,
)
from tests.fakes import PASSWORD, FakeAuthenticator


class ScriptedPinger:
    """Answers with a result chosen by hop limit, and records what it was asked."""

    def __init__(
        self, answers: dict[int | None, PingResult] | None = None, default: PingResult | None = None
    ) -> None:
        self.answers = answers or {}
        self.default = default if default is not None else PingResult.reply(1.0, address="10.0.0.1")
        self.calls: list[tuple[str, int | None]] = []

    def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None) -> PingResult:
        self.calls.append((address, ttl))
        return self.answers.get(ttl, self.default)


class Collector:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def publish_tool(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def kinds(self) -> list[str]:
        return [str(event["event"]) for event in self.events]


def run(coroutine: Any) -> Any:
    return asyncio.run(coroutine)


def test_a_literal_address_is_normalised() -> None:
    assert validate_target("  10.0.0.1 ") == "10.0.0.1"


def test_a_hostname_is_accepted() -> None:
    assert validate_target("Router.LAN") == "Router.LAN"


@pytest.mark.parametrize("address", ["", "   ", "not an address", "a" * 300])
def test_an_unusable_target_is_refused(address: str) -> None:
    with pytest.raises(InvalidTargetError):
        validate_target(address)


@pytest.mark.parametrize("count", [0, -1, MAX_PING_COUNT + 1])
def test_a_packet_count_outside_the_limit_is_refused(count: int) -> None:
    with pytest.raises(InvalidTargetError, match="between"):
        validate_count(count)


def test_a_ping_streams_one_line_per_packet() -> None:
    pinger = ScriptedPinger(default=PingResult.reply(12.0, address="10.0.0.1"))
    service = ToolService(pinger, interval_seconds=0)
    collector = Collector()

    run(service.run_ping("run-1", "10.0.0.1", 3, collector.publish_tool))

    assert collector.kinds() == ["started", "line", "line", "line", "finished"]
    lines = [event for event in collector.events if event["event"] == "line"]
    assert [line["sequence"] for line in lines] == [1, 2, 3]
    assert all(line["outcome"] == "reply" and line["rtt_ms"] == 12.0 for line in lines)


def test_a_ping_reports_a_timeout_as_a_line() -> None:
    service = ToolService(ScriptedPinger(default=PingResult.timeout()), interval_seconds=0)
    collector = Collector()

    run(service.run_ping("run-1", "10.0.0.1", 2, collector.publish_tool))

    lines = [event for event in collector.events if event["event"] == "line"]
    assert [line["outcome"] for line in lines] == ["timeout", "timeout"]


def test_a_traceroute_walks_the_hops_until_the_destination_answers() -> None:
    pinger = ScriptedPinger(
        answers={
            1: PingResult.failed(
                "IP_TTL_EXPIRED_TRANSIT", address="10.0.0.254", status=IP_TTL_EXPIRED_TRANSIT
            ),
            2: PingResult.failed(
                "IP_TTL_EXPIRED_TRANSIT", address="10.0.1.1", status=IP_TTL_EXPIRED_TRANSIT
            ),
            3: PingResult.reply(9.0, address="8.8.8.8", status=IP_SUCCESS),
        }
    )
    service = ToolService(pinger)
    collector = Collector()

    run(service.run_traceroute("run-1", "8.8.8.8", collector.publish_tool))

    hops = [event for event in collector.events if event["event"] == "hop"]
    assert [(hop["hop"], hop["outcome"], hop["address"]) for hop in hops] == [
        (1, "hop", "10.0.0.254"),
        (2, "hop", "10.0.1.1"),
        (3, "reply", "8.8.8.8"),
    ]
    assert collector.events[-1]["event"] == "finished"
    assert collector.events[-1]["reached"] is True
    # The hop limit is what makes a router answer, so it must be set on every probe.
    assert [ttl for _address, ttl in pinger.calls] == [1, 2, 3]


def test_a_traceroute_gives_up_after_the_last_hop() -> None:
    service = ToolService(ScriptedPinger(default=PingResult.timeout()))
    collector = Collector()

    run(service.run_traceroute("run-1", "10.0.0.1", collector.publish_tool))

    hops = [event for event in collector.events if event["event"] == "hop"]
    assert len(hops) == MAX_HOPS
    assert collector.events[-1]["event"] == "finished"
    assert collector.events[-1]["reached"] is False


def test_a_traceroute_stops_when_a_hop_reports_an_error_with_no_responder() -> None:
    service = ToolService(ScriptedPinger(default=PingResult.failed("Access is denied.")))
    collector = Collector()

    run(service.run_traceroute("run-1", "10.0.0.1", collector.publish_tool))

    hops = [event for event in collector.events if event["event"] == "hop"]
    assert len(hops) == 1
    assert hops[0]["outcome"] == "error"


def test_a_pathping_reports_sent_received_loss_and_latency() -> None:
    service = ToolService(
        ScriptedPinger(default=PingResult.reply(12.0, address="10.0.0.1")),
        interval_seconds=0,
    )
    collector = Collector()

    run(service.run_pathping("run-1", "10.0.0.1", collector.publish_tool))

    hops = [event for event in collector.events if event["event"] == "hop"]
    assert len(hops) == 1
    assert hops[0]["sent"] == PATHING_PROBES
    assert hops[0]["received"] == PATHING_PROBES
    assert hops[0]["loss_pct"] == 0
    assert hops[0]["avg_rtt_ms"] == 12.0
    assert hops[0]["min_rtt_ms"] == 12.0
    assert hops[0]["max_rtt_ms"] == 12.0
    assert collector.events[-1]["event"] == "finished"
    assert collector.events[-1]["reached"] is True


def test_a_pathping_counts_partial_loss() -> None:
    class CyclingPinger:
        def __init__(self) -> None:
            self.answers = [
                PingResult.reply(10.0, address="10.0.0.1"),
                PingResult.timeout(),
                PingResult.reply(30.0, address="10.0.0.1"),
                PingResult.timeout(),
            ]
            self.calls: list[tuple[str, int | None]] = []

        def ping(
            self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None
        ) -> PingResult:
            self.calls.append((address, ttl))
            return self.answers.pop(0)

    service = ToolService(CyclingPinger(), interval_seconds=0)
    collector = Collector()

    run(service.run_pathping("run-1", "10.0.0.1", collector.publish_tool))

    hop = next(event for event in collector.events if event["event"] == "hop")
    assert hop["sent"] == 4
    assert hop["received"] == 2
    assert hop["loss_pct"] == 50
    assert hop["min_rtt_ms"] == 10.0
    assert hop["max_rtt_ms"] == 30.0
    assert hop["avg_rtt_ms"] == 20.0


def test_an_nslookup_reports_every_address_and_the_lookup_time() -> None:
    def lookup(_host: str) -> NameLookup:
        return NameLookup(
            query="example.test",
            addresses=("10.0.0.1", "10.0.0.2"),
            duration_ms=4.5,
        )

    service = ToolService(ScriptedPinger(), lookup=lookup)
    collector = Collector()

    run(service.run_nslookup("run-1", "example.test", collector.publish_tool))

    results = [event for event in collector.events if event["event"] == "result"]
    assert results == [
        {
            "run_id": "run-1",
            "tool": "nslookup",
            "event": "result",
            "query": "example.test",
            "addresses": ["10.0.0.1", "10.0.0.2"],
            "error": None,
            "lookup_ms": 4.5,
            "at": results[0]["at"],
            "detail": "resolved 2 address(es)",
        }
    ]
    assert collector.events[-1]["event"] == "finished"
    assert collector.events[-1]["found"] == 2


def test_an_nslookup_failure_reports_the_reason() -> None:
    def lookup(_host: str) -> NameLookup:
        return NameLookup(
            query="nowhere.invalid",
            addresses=(),
            duration_ms=2.25,
            error="Name or service not known",
        )

    service = ToolService(ScriptedPinger(), lookup=lookup)
    collector = Collector()

    run(service.run_nslookup("run-1", "nowhere.invalid", collector.publish_tool))

    result = next(event for event in collector.events if event["event"] == "result")
    finished = next(event for event in collector.events if event["event"] == "finished")
    assert result["addresses"] == []
    assert result["error"] == "Name or service not known"
    assert finished["ok"] is False
    assert finished["found"] == 0


def test_start_ping_returns_an_id_and_streams_to_the_hub() -> None:
    hub = Collector()
    service = ToolService(ScriptedPinger(), hub=hub, interval_seconds=0)

    async def scenario() -> str:
        run_id = await service.start_ping("10.0.0.1", 1, owner_id=7)
        for _ in range(200):
            if hub.events and hub.events[-1]["event"] == "finished":
                break
            await asyncio.sleep(0.01)
        return run_id

    run_id = asyncio.run(scenario())

    assert run_id
    assert hub.events[-1]["event"] == "finished"
    assert all(event["run_id"] == run_id for event in hub.events)
    snapshot = service.get_run(run_id)
    assert snapshot is not None
    owner_snapshot = service.get_run(run_id, owner_id=7)
    assert owner_snapshot is not None
    assert owner_snapshot.run_id == run_id
    assert service.get_run(run_id, owner_id=2) is None
    assert snapshot.status == "finished"
    assert snapshot.events[-1]["event"] == "finished"
    assert all(event["type"] == "tool" for event in snapshot.events)


def test_tool_run_history_is_bounded_and_returns_copies() -> None:
    history = ToolRunHistory(max_runs=1, max_events_per_run=2)
    history.begin("run-1", "ping", owner_id=7)
    history.record({"run_id": "run-1", "tool": "ping", "event": "line", "sequence": 1})
    history.record({"run_id": "run-1", "tool": "ping", "event": "finished", "ok": True})

    snapshot = history.get("run-1")
    assert snapshot is not None
    assert history.get("run-1", owner_id=8) is None
    assert history.owns("run-1", owner_id=7)
    assert not history.owns("run-1", owner_id=8)
    assert snapshot.status == "finished"
    assert len(snapshot.events) == 2
    snapshot.events[0]["event"] = "changed"
    restored = history.get("run-1")
    assert restored is not None
    assert restored.events[0]["event"] == "line"

    history.begin("run-2", "ping")
    assert history.get("run-1") is None


def test_run_snapshot_endpoint_requires_a_session_and_returns_events() -> None:
    service = ToolService(ScriptedPinger(), interval_seconds=0)
    app = create_app(authenticator=FakeAuthenticator(), tools=service)

    with TestClient(app) as client:
        assert client.get("/api/tools/runs/unknown").status_code == 401
        assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200

        started = client.post("/api/tools/ping", json={"address": "10.0.0.1", "count": 1})
        assert started.status_code == 202
        run_id = started.json()["run_id"]
        assert service.owns_run(run_id, owner_id=1)

        response = client.get(f"/api/tools/runs/{run_id}")
        for _ in range(100):
            assert response.status_code == 200
            if response.json()["status"] == "finished":
                break
            time.sleep(0.01)
            response = client.get(f"/api/tools/runs/{run_id}")

        body = response.json()
        assert body["status"] == "finished"
        assert body["events"][-1]["event"] == "finished"
        assert body["events"][-1]["type"] == "tool"


def test_run_snapshot_endpoint_reports_an_expired_run() -> None:
    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=ToolService(ScriptedPinger(), interval_seconds=0),
    )
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"password": PASSWORD})
        response = client.get("/api/tools/runs/not-retained")

    assert response.status_code == 404
    assert "start a new run" in response.json()["detail"]


def test_an_invalid_target_is_refused_before_a_run_starts() -> None:
    service = ToolService(ScriptedPinger())

    with pytest.raises(InvalidTargetError):
        asyncio.run(service.start_ping("not an address", 1))

    assert service.running == 0


class StubResolver:
    """Resolves one name and refuses another, recording what it was asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def resolve(self, host: str) -> object:
        from app.network.dns import Resolution

        self.asked.append(host)
        if host == "router.lan":
            return Resolution(address="10.0.0.1")
        return Resolution(error=f"could not resolve {host}")


def test_a_hostname_is_resolved_before_the_ping_runs() -> None:
    resolver = StubResolver()
    pinger = ScriptedPinger()
    service = ToolService(pinger, resolver=resolver)  # type: ignore[arg-type]

    async def scenario() -> None:
        await service.start_ping("router.lan", 1)
        for _ in range(100):
            if service.running == 0:
                return
            await asyncio.sleep(0.01)

    asyncio.run(scenario())

    assert resolver.asked == ["router.lan"]
    assert pinger.calls
    assert pinger.calls[0][0] == "10.0.0.1"


def test_a_hostname_that_does_not_resolve_is_refused() -> None:
    service = ToolService(ScriptedPinger(), resolver=StubResolver())  # type: ignore[arg-type]

    with pytest.raises(InvalidTargetError, match="could not resolve"):
        asyncio.run(service.start_ping("nowhere.invalid", 1))


def test_too_many_runs_at_once_are_refused() -> None:
    class SlowPinger(ScriptedPinger):
        def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None):  # type: ignore[no-untyped-def]
            import time

            time.sleep(0.2)
            return super().ping(address, timeout_ms=timeout_ms, ttl=ttl)

    service = ToolService(SlowPinger(), interval_seconds=0, max_concurrent=2)

    async def scenario() -> None:
        await service.start_ping("10.0.0.1", 1)
        await service.start_ping("10.0.0.2", 1)
        with pytest.raises(ToolBusyError):
            await service.start_ping("10.0.0.3", 1)
        await service.stop()

    asyncio.run(scenario())
