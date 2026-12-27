"""Flags, rate limiting and audit for the lookup tools."""

import logging
from pathlib import Path

import pytest

from app.core.config import (
    BGP_SOURCE_ENV,
    DEFAULT_BGP_SOURCE,
    DEFAULT_LOOKUP_CACHE_TTL,
    EXTERNAL_LOOKUPS_ENV,
    GEOIP_DB_ENV,
    IPINFO_TOKEN_ENV,
    LOOKUP_CACHE_TTL_ENV,
    OUI_DB_ENV,
    PORT_SCAN_REMOTE_ENV,
    RDAP_LOOKUPS_ENV,
    SNTP_SERVER_ENV,
    Settings,
)
from app.network.lookup.errors import LookupDisabledError, LookupRateLimitError
from app.services.lookups import (
    DEFAULT_RATE_LIMIT,
    LookupPolicy,
    LookupRateLimiter,
    LookupRuntime,
    audit_lookup,
)


def test_lookup_flags_default_to_off() -> None:
    settings = Settings.from_environment({})
    assert settings.external_lookups is False
    assert settings.rdap_lookups is False
    assert settings.port_scan_remote is False
    assert settings.bgp_source == DEFAULT_BGP_SOURCE
    assert settings.lookup_cache_ttl == DEFAULT_LOOKUP_CACHE_TTL


def test_lookup_flags_are_read_from_the_environment() -> None:
    settings = Settings.from_environment(
        {
            EXTERNAL_LOOKUPS_ENV: "1",
            RDAP_LOOKUPS_ENV: "true",
            PORT_SCAN_REMOTE_ENV: "on",
            IPINFO_TOKEN_ENV: " demo-tok ",
            SNTP_SERVER_ENV: " 192.168.1.1 ",
            GEOIP_DB_ENV: " C:\\data\\geo.mmdb ",
            OUI_DB_ENV: "C:\\data\\oui.txt",
            BGP_SOURCE_ENV: "scrape",
            LOOKUP_CACHE_TTL_ENV: "99999999",
        }
    )
    assert settings.external_lookups is True
    assert settings.rdap_lookups is True
    assert settings.port_scan_remote is True
    assert settings.ipinfo_token == "demo-tok"
    assert settings.sntp_server == "192.168.1.1"
    assert settings.geoip_db is not None
    assert settings.oui_db is not None
    assert settings.bgp_source == DEFAULT_BGP_SOURCE
    assert settings.lookup_cache_ttl == DEFAULT_LOOKUP_CACHE_TTL


def test_an_external_source_needs_the_master_switch() -> None:
    policy = LookupPolicy(Settings.from_environment({}))
    assert "PINGMONITOR_EXTERNAL_LOOKUPS=1" in (policy.reason("rdap") or "")
    with pytest.raises(LookupDisabledError):
        policy.allow("rdap")


def test_a_local_port_scan_is_available_by_default() -> None:
    policy = LookupPolicy(Settings.from_environment({}))
    assert policy.available("port-scan", scope="local")
    assert not policy.available("port-scan", scope="external")


def test_offline_sources_work_without_the_egress_flag() -> None:
    policy = LookupPolicy(Settings.from_environment({}))
    assert policy.available("oui", scope="local")
    assert policy.available("oui", scope="external")
    assert not policy.available("geoip", scope="local")

    configured = LookupPolicy(Settings(geoip_db=Path("C:/data/geo.mmdb")))
    assert configured.available("geoip", scope="local")


def test_enabled_sources_are_allowed() -> None:
    settings = Settings.from_environment(
        {
            EXTERNAL_LOOKUPS_ENV: "1",
            RDAP_LOOKUPS_ENV: "1",
            SNTP_SERVER_ENV: "10.0.0.1",
            PORT_SCAN_REMOTE_ENV: "1",
            OUI_DB_ENV: "C:\\data\\oui.txt",
        }
    )
    policy = LookupPolicy(settings)
    for source in ("rdap", "whois43", "ipinfo", "bgp", "mx", "sntp", "port-scan", "oui"):
        assert policy.available(source), source
        assert policy.reason(source) is None


def test_a_bad_scope_is_refused() -> None:
    with pytest.raises(ValueError, match="scope"):
        LookupPolicy(Settings()).reason("rdap", scope="elsewhere")


def test_the_rate_limiter_allows_ten_calls_then_refuses() -> None:
    now = [100.0]
    limiter = LookupRateLimiter(clock=lambda: now[0])

    for _ in range(DEFAULT_RATE_LIMIT):
        limiter.check("ip_lookup:1.2.3.4")
    with pytest.raises(LookupRateLimitError):
        limiter.check("ip_lookup:1.2.3.4")

    now[0] += 61
    limiter.check("ip_lookup:1.2.3.4")


def test_keys_are_limited_independently_and_can_be_reset() -> None:
    limiter = LookupRateLimiter(max_calls=1)
    limiter.check("mx:1.2.3.4")
    limiter.check("bgp:1.2.3.4")
    with pytest.raises(LookupRateLimitError):
        limiter.check("mx:1.2.3.4")
    limiter.reset()
    limiter.check("mx:1.2.3.4")


def test_a_lookup_audit_record_is_written(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="pulsemonitor.audit"):
        audit_lookup(
            "ip_lookup",
            client="1.2.3.4",
            target="8.8.8.8",
            outcome="ok",
            sources="rdap,geoip",
        )
    record = caplog.records[0]
    assert "tool.ip_lookup" in record.message
    assert "client=1.2.3.4" in record.message
    assert "8.8.8.8" in record.message
    assert "outcome='ok'" in record.message
    assert "sources='rdap,geoip'" in record.message


def test_the_runtime_bundles_the_shared_objects() -> None:
    runtime = LookupRuntime()
    assert runtime.policy is not None
    assert runtime.limiter is not None
    assert runtime.cache.size == 0
