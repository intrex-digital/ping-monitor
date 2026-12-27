"""Runner and API route coverage for IP Lookup, Domain Whois, BGP Info and Port Scan."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    BGP_SOURCE_ENV,
    EXTERNAL_LOOKUPS_ENV,
    GEOIP_DB_ENV,
    PORT_SCAN_REMOTE_ENV,
    RDAP_LOOKUPS_ENV,
    Settings,
)
from app.main import create_app
from app.network.dns import Resolution
from app.network.fake import FakePinger
from app.network.lookup.bgp import BgpInfoResult
from app.network.lookup.geolocation import GeoIpRecord, GeoIpRegistry
from app.network.lookup.ipinfo import IpInfoResult
from app.network.lookup.rdap import DomainWhoisResult, RdapIpResult
from app.services.lookup_tools import BgpInfoRunner, DomainWhoisRunner, IpLookupRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator


def _result_event(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(item for item in events if item["event"] == "result")


def _finished_event(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(item for item in events if item["event"] == "finished")


async def test_ip_lookup_classifies_private_host_locally_without_external_call() -> None:
    rdap_calls: list[str] = []

    class FakeResolver:
        def resolve(self, target: str) -> Resolution:
            return Resolution(address="10.20.30.40")

    def forbidden_rdap(address: str, **_kwargs: Any) -> RdapIpResult:
        rdap_calls.append(address)
        return RdapIpResult(address=address)

    runner = IpLookupRunner(
        LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1", RDAP_LOOKUPS_ENV: "1"})),
        LookupRateLimiter(),
        resolver=FakeResolver(),
        rdap_lookup=forbidden_rdap,
    )
    events: list[dict[str, Any]] = []
    await runner.run("run-1", "internal.example", "1.2.3.4", events.append)
    assert rdap_calls == []
    assert _result_event(events)["scope"] == "private"
    assert _finished_event(events)["ok"] is True


async def test_ip_lookup_returns_partial_result_when_rdap_fails_but_geoip_succeeds() -> None:
    geo = GeoIpRegistry(
        records=[
            GeoIpRecord(
                4, 0x08080800, 0x080808FF, "US", "California", "Mountain View", "AS15169", "Google"
            )
        ]
    )

    def failing_rdap(address: str, **_kwargs: Any) -> RdapIpResult:
        return RdapIpResult(address=address, error="RDAP reply was too large")

    def failing_ipinfo(address: str, **_kwargs: Any) -> IpInfoResult:
        return IpInfoResult(address=address, error="IPinfo offline")

    runner = IpLookupRunner(
        LookupPolicy(
            Settings.from_environment(
                {EXTERNAL_LOOKUPS_ENV: "1", RDAP_LOOKUPS_ENV: "1", GEOIP_DB_ENV: "geoip.tsv"}
            )
        ),
        LookupRateLimiter(),
        geo_registry=geo,
        rdap_lookup=failing_rdap,
        ipinfo_lookup=failing_ipinfo,
    )
    events: list[dict[str, Any]] = []
    await runner.run("run-1", "8.8.8.8", "1.2.3.4", events.append)
    res = _result_event(events)
    fin = _finished_event(events)
    assert res["country"] == "US"
    assert res["city"] == "Mountain View"
    assert fin["ok"] is True
    assert fin["partial"] is True


async def test_ip_lookup_populates_asn_and_geolocation_from_ipinfo() -> None:
    def fake_ipinfo(address: str, *, token: str | None = None, **_kwargs: Any) -> IpInfoResult:
        assert token == "my-token"
        return IpInfoResult(
            address=address,
            country="United States",
            country_code="US",
            continent="North America (NA)",
            region="California",
            city="Mountain View",
            postal="94043",
            coordinates="38.0088,-122.1175",
            timezone="America/Los_Angeles",
            hostname="dns.google",
            anycast=True,
            asn="AS15169",
            org="Google LLC",
            as_domain="google.com",
            sources=("ipinfo_free", "ipinfo_lite"),
        )

    runner = IpLookupRunner(
        LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})),
        LookupRateLimiter(),
        ipinfo_lookup=fake_ipinfo,
        ipinfo_token="my-token",
    )
    events: list[dict[str, Any]] = []
    await runner.run("run-ip", "8.8.8.8", "1.2.3.4", events.append)
    res = _result_event(events)
    fin = _finished_event(events)
    assert res["asn"] == "AS15169"
    assert res["org"] == "Google LLC"
    assert res["as_domain"] == "google.com"
    assert res["country"] == "United States"
    assert res["country_code"] == "US"
    assert res["city"] == "Mountain View"
    assert res["region"] == "California"
    assert res["coordinates"] == "38.0088,-122.1175"
    assert "ipinfo.io" in res["attribution"]
    assert fin["ok"] is True


async def test_domain_whois_and_bgp_runners_stream_and_audit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1", RDAP_LOOKUPS_ENV: "1"})
    whois_runner = DomainWhoisRunner(
        LookupPolicy(settings),
        LookupRateLimiter(),
        lookup=lambda domain, **_kw: DomainWhoisResult(
            domain=domain,
            registrar="Example Registrar",
            registrant="redacted",
            name_servers=("ns1.example.com",),
        ),
    )
    bgp_runner = BgpInfoRunner(
        LookupPolicy(settings),
        LookupRateLimiter(),
        query=lambda asn, view, **_kw: BgpInfoResult(
            asn=asn,
            view=view,
            rows=({"prefix": "8.8.8.0/24", "af": "IPv4"},),
            note="1 prefix(es)",
        ),
    )

    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
        whois_events: list[dict[str, Any]] = []
        await whois_runner.run("run-w", "example.com", "9.9.9.9", whois_events.append)
        bgp_events: list[dict[str, Any]] = []
        await bgp_runner.run("run-b", "AS15169", "prefix4", "9.9.9.9", bgp_events.append)

    assert _result_event(whois_events)["registrar"] == "Example Registrar"
    assert _result_event(whois_events)["registrant"] == "redacted"
    assert _finished_event(whois_events)["ok"] is True
    assert _result_event(bgp_events)["rows"][0]["prefix"] == "8.8.8.0/24"
    assert _finished_event(bgp_events)["ok"] is True

    messages = [record.message for record in caplog.records]
    assert any("tool.domain_whois" in msg and "9.9.9.9" in msg for msg in messages)
    assert any("tool.bgp_info" in msg and "9.9.9.9" in msg for msg in messages)


def test_disabled_flags_and_invalid_inputs_return_422_and_status_requires_session() -> None:
    tools = ToolService(
        FakePinger(),
        lookup_policy=LookupPolicy(Settings.from_environment({})),
    )
    app = create_app(authenticator=FakeAuthenticator(), tools=tools)
    client = TestClient(app)

    assert client.get("/api/tools/status").status_code == 401
    assert client.post("/api/tools/ip-lookup", json={"address": "8.8.8.8"}).status_code == 401
    assert client.post("/api/tools/domain-whois", json={"domain": "example.com"}).status_code == 401
    assert (
        client.post("/api/tools/bgp-info", json={"asn": "AS15169", "view": "info"}).status_code
        == 401
    )

    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200

    status_resp = client.get("/api/tools/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["external_lookups"] is False

    # Disabled flag paths -> explicit 422 with readable reason
    ip_resp = client.post("/api/tools/ip-lookup", json={"address": "8.8.8.8"})
    assert ip_resp.status_code == 422
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in ip_resp.json()["detail"]

    whois_resp = client.post("/api/tools/domain-whois", json={"domain": "example.com"})
    assert whois_resp.status_code == 422
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in whois_resp.json()["detail"]

    bgp_resp = client.post("/api/tools/bgp-info", json={"asn": "AS15169", "view": "prefix4"})
    assert bgp_resp.status_code == 422
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in bgp_resp.json()["detail"]

    scan_resp = client.post("/api/tools/port-scan", json={"target": "8.8.8.8", "ports": "80"})
    assert scan_resp.status_code == 422
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in scan_resp.json()["detail"]

    # Local IP lookup and HE.net graph link still work when external flags are off
    local_ip = client.post("/api/tools/ip-lookup", json={"address": "127.0.0.1"})
    assert local_ip.status_code == 202
    graph = client.post("/api/tools/bgp-info", json={"asn": "AS15169", "view": "graph4"})
    assert graph.status_code == 202

    # Invalid / oversized inputs -> 422
    assert (
        client.post("/api/tools/domain-whois", json={"domain": "https://example.com"}).status_code
        == 422
    )
    assert client.post("/api/tools/domain-whois", json={"domain": "a" * 254}).status_code == 422
    assert client.post("/api/tools/bgp-info", json={"asn": "0", "view": "info"}).status_code == 422
    assert (
        client.post("/api/tools/bgp-info", json={"asn": "AS15169", "view": "bad"}).status_code
        == 422
    )
    too_many_ports = ",".join(str(p) for p in range(1, 102))
    assert (
        client.post(
            "/api/tools/port-scan", json={"target": "127.0.0.1", "ports": too_many_ports}
        ).status_code
        == 422
    )


def test_port_scan_remote_requires_opt_in_and_bgp_off_flag_is_enforced() -> None:
    policy = LookupPolicy(
        Settings.from_environment(
            {
                EXTERNAL_LOOKUPS_ENV: "1",
                PORT_SCAN_REMOTE_ENV: "0",
                BGP_SOURCE_ENV: "off",
            }
        )
    )
    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=ToolService(FakePinger(), lookup_policy=policy),
    )
    client = TestClient(app)
    client.post("/api/auth/login", json={"password": PASSWORD})

    scan = client.post("/api/tools/port-scan", json={"target": "8.8.8.8", "ports": "80"})
    assert scan.status_code == 422
    assert "PINGMONITOR_PORT_SCAN_REMOTE=1" in scan.json()["detail"]

    bgp = client.post("/api/tools/bgp-info", json={"asn": "AS15169", "view": "prefix4"})
    assert bgp.status_code == 422
    assert "PINGMONITOR_BGP_SOURCE=routeviews" in bgp.json()["detail"]


def test_fifth_concurrent_lookup_returns_429_with_retry_after() -> None:
    import asyncio

    class BlockingRunner:
        def check_policy(self) -> None:
            return None

        async def run(self, *_args: object, **_kwargs: object) -> None:
            await asyncio.sleep(1.0)

    service = ToolService(
        FakePinger(),
        max_concurrent=1,
        lookup_policy=LookupPolicy(
            Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1", RDAP_LOOKUPS_ENV: "1"})
        ),
        domain_whois=BlockingRunner(),  # type: ignore[arg-type]
    )
    app = create_app(authenticator=FakeAuthenticator(), tools=service)
    client = TestClient(app)
    client.post("/api/auth/login", json={"password": PASSWORD})

    with client:
        first = client.post("/api/tools/domain-whois", json={"domain": "example.com"})
        assert first.status_code == 202
        second = client.post("/api/tools/domain-whois", json={"domain": "example.org"})
        assert second.status_code == 429
        assert second.headers.get("Retry-After") == "5"


def test_updating_settings_enables_external_lookups_immediately() -> None:
    from app.services.settings import Settings as RuntimeSettings

    tools = ToolService(FakePinger())

    class InMemorySettingsService:
        def __init__(self) -> None:
            self.current = RuntimeSettings(
                interval_seconds=5.0,
                retry_seconds=2.0,
                timeout_ms=1000,
                failure_threshold=3,
                warning_latency_ms=150,
                warning_loss_percent=2.0,
            )

        async def read(self) -> RuntimeSettings:
            return self.current

        async def update(self, changes: RuntimeSettings) -> RuntimeSettings:
            self.current = changes
            tools.apply_lookup_settings(
                external_lookups=changes.external_lookups,
                rdap_lookups=changes.rdap_lookups,
                port_scan_remote=changes.port_scan_remote,
                sntp_server=changes.sntp_server,
                dns_resolver=changes.dns_resolver,
            )
            return changes

    app = create_app(
        authenticator=FakeAuthenticator(),
        tools=tools,
        settings_service=InMemorySettingsService(),  # type: ignore[arg-type]
    )
    client = TestClient(app)
    client.post("/api/auth/login", json={"password": PASSWORD})

    before = client.get("/api/tools/status").json()
    assert before["external_lookups"] is False
    assert before["sources"]["domain_whois"]["enabled"] is False

    updated = client.put(
        "/api/settings",
        json={
            "interval_seconds": 5,
            "retry_seconds": 2,
            "timeout_ms": 1000,
            "failure_threshold": 3,
            "warning_latency_ms": 150,
            "warning_loss_percent": 2,
            "external_lookups": True,
            "rdap_lookups": True,
            "port_scan_remote": True,
            "sntp_server": "pool.ntp.org",
            "dns_resolver": "192.168.1.1",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["external_lookups"] is True

    after = client.get("/api/tools/status").json()
    assert after["external_lookups"] is True
    for name in (
        "ip_lookup",
        "domain_whois",
        "bgp_info",
        "mx_lookup",
        "sntp_lookup",
        "port_scan_remote",
    ):
        assert after["sources"][name]["enabled"] is True, name
