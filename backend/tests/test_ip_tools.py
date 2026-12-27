from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import EXTERNAL_LOOKUPS_ENV, Settings
from app.main import create_app
from app.network.fake import FakePinger
from app.network.lookup.dns_rr import DnsLookup, DnsRecord
from app.network.lookup.dnsbl import reverse_query_name
from app.network.lookup.errors import LookupDisabledError
from app.network.lookup.public_ip import PublicIpObservation, query_public_ip
from app.services.lookup_tools import IpBlacklistRunner, WhatIsMyIpRunner
from app.services.lookups import LookupPolicy, LookupRateLimiter
from app.services.tools import ToolService
from tests.fakes import PASSWORD, FakeAuthenticator


def _result_event(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(item for item in events if item["event"] == "result")


def _finished_event(events: list[dict[str, Any]]) -> dict[str, Any]:
    return next(item for item in events if item["event"] == "finished")


def test_public_ip_query_validates_address_family_and_provider_response() -> None:
    def fetch(endpoint: str, **_kwargs: object) -> Any:
        return type("Response", (), {"body": b"203.0.113.10\n"})()

    result = query_public_ip("IPv4", fetch=fetch)
    assert result.address == "203.0.113.10"
    assert result.status == "available"

    wrong_family = query_public_ip(
        "IPv6",
        fetch=lambda _endpoint, **_kwargs: type("Response", (), {"body": b"203.0.113.10"})(),
    )
    assert wrong_family.address is None
    assert wrong_family.status == "unavailable"
    assert wrong_family.error == "ipify returned an address that is not IPv6"


async def test_whatismyip_keeps_ipv4_when_ipv6_egress_is_unavailable() -> None:
    calls: list[str] = []

    def lookup(family: str) -> PublicIpObservation:
        calls.append(family)
        if family == "IPv4":
            return PublicIpObservation(family, "203.0.113.10", "available")
        return PublicIpObservation(family, None, "unavailable", error="IPv6 is unavailable")

    events: list[dict[str, Any]] = []
    runner = WhatIsMyIpRunner(
        LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})),
        LookupRateLimiter(),
        lookup=lookup,
    )
    await runner.run("run-ip", "192.0.2.50", events.append)

    result = _result_event(events)
    finished = _finished_event(events)
    assert calls == ["IPv4", "IPv6"]
    assert result["addresses"] == ["203.0.113.10"]
    assert result["partial"] is True
    assert finished["ok"] is True


async def test_ip_blacklist_reverses_ipv4_and_reports_each_source() -> None:
    queried: list[str] = []

    def query(target: str, record_type: str, resolver: str | None, **_kwargs: object) -> DnsLookup:
        queried.append(target)
        assert record_type == "A"
        assert resolver is None
        if target.endswith("bl.spamcop.net"):
            return DnsLookup(
                query=target,
                record_type="A",
                resolver="192.0.2.1",
                records=(DnsRecord("A", target, "127.0.0.2", 60),),
            )
        return DnsLookup(
            query=target,
            record_type="A",
            resolver="192.0.2.1",
            records=(),
            error="the domain does not exist",
        )

    runner = IpBlacklistRunner(
        LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})),
        LookupRateLimiter(),
        query=query,
    )
    events: list[dict[str, Any]] = []
    await runner.run("run-bl", "8.8.8.8", "192.0.2.50", events.append)

    result = _result_event(events)
    finished = _finished_event(events)
    assert set(queried) == {
        "8.8.8.8.in-addr.arpa.bl.spamcop.net",
        "8.8.8.8.in-addr.arpa.psbl.surriel.com",
    }
    assert [row["status"] for row in result["rows"]] == ["listed", "clear"]
    assert result["found"] == 1
    assert finished["ok"] is True


async def test_ip_blacklist_never_queries_private_or_unsupported_ipv6_targets() -> None:
    queries: list[str] = []
    runner = IpBlacklistRunner(
        LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})),
        LookupRateLimiter(),
        query=lambda target, *_args, **_kwargs: (
            queries.append(target)
            or DnsLookup(query=target, record_type="A", resolver="192.0.2.1", records=())
        ),
    )

    with pytest.raises(ValueError, match="Only public IP addresses"):
        runner.check_policy("192.168.1.10")

    disabled_policy = IpBlacklistRunner(
        LookupPolicy(Settings.from_environment({})),
        LookupRateLimiter(),
        query=lambda target, *_args, **_kwargs: (
            queries.append(target)
            or DnsLookup(query=target, record_type="A", resolver="192.0.2.1", records=())
        ),
    )
    disabled_events: list[dict[str, Any]] = []
    await disabled_policy.run("run-off", "8.8.8.8", "192.0.2.50", disabled_events.append)
    assert queries == []
    assert _finished_event(disabled_events)["ok"] is False

    events: list[dict[str, Any]] = []
    await runner.run("run-v6", "2606:4700:4700::1111", "192.0.2.50", events.append)
    result = _result_event(events)
    assert queries == []
    assert {row["status"] for row in result["rows"]} == {"unsupported"}
    assert _finished_event(events)["ok"] is False
    assert reverse_query_name("2001:4860:4860::8888", "psbl.surriel.com").endswith(
        ".ip6.arpa.psbl.surriel.com"
    )


def test_ip_lookup_tools_require_authentication_and_external_lookup_opt_in() -> None:
    policy = LookupPolicy(Settings.from_environment({}))
    client = TestClient(
        create_app(
            authenticator=FakeAuthenticator(),
            tools=ToolService(FakePinger(), lookup_policy=policy),
        )
    )

    assert client.post("/api/tools/whatismyip").status_code == 401
    assert client.post("/api/tools/ip-blacklist", json={"address": "8.8.8.8"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200

    public_ip = client.post("/api/tools/whatismyip")
    blacklist = client.post("/api/tools/ip-blacklist", json={"address": "8.8.8.8"})
    assert public_ip.status_code == 422
    assert blacklist.status_code == 422
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in public_ip.json()["detail"]
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in blacklist.json()["detail"]


def test_ip_lookup_tools_accept_authorized_requests_without_real_network_lookups() -> None:
    settings = Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})
    policy = LookupPolicy(settings)
    whatismyip = WhatIsMyIpRunner(
        policy,
        LookupRateLimiter(),
        lookup=lambda family: PublicIpObservation(family, None, "unavailable"),
    )
    ip_blacklist = IpBlacklistRunner(
        policy,
        LookupRateLimiter(),
        query=lambda target, record_type, *_args, **_kwargs: DnsLookup(
            query=target,
            record_type=record_type,
            resolver="192.0.2.1",
            records=(),
            error="the domain does not exist",
        ),
    )
    tools = ToolService(
        FakePinger(),
        lookup_policy=policy,
        whatismyip=whatismyip,
        ip_blacklist=ip_blacklist,
    )
    client = TestClient(create_app(authenticator=FakeAuthenticator(), tools=tools))
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200

    with client:
        public_ip = client.post("/api/tools/whatismyip")
        blacklist = client.post("/api/tools/ip-blacklist", json={"address": "8.8.8.8"})

    assert public_ip.status_code == 202
    assert blacklist.status_code == 202


def test_ip_blacklist_api_rejects_private_and_malformed_addresses() -> None:
    client = TestClient(
        create_app(
            authenticator=FakeAuthenticator(),
            tools=ToolService(
                FakePinger(),
                lookup_policy=LookupPolicy(Settings.from_environment({EXTERNAL_LOOKUPS_ENV: "1"})),
            ),
        )
    )
    client.post("/api/auth/login", json={"password": PASSWORD})

    private = client.post("/api/tools/ip-blacklist", json={"address": "10.0.0.1"})
    malformed = client.post("/api/tools/ip-blacklist", json={"address": "example.com"})
    assert private.status_code == 422
    assert "Only public IP addresses" in private.json()["detail"]
    assert malformed.status_code == 422


def test_whatismyip_policy_refuses_without_external_lookups() -> None:
    runner = WhatIsMyIpRunner(
        LookupPolicy(Settings.from_environment({})),
        LookupRateLimiter(),
    )
    with pytest.raises(LookupDisabledError, match="PINGMONITOR_EXTERNAL_LOOKUPS=1"):
        runner.check_policy()
