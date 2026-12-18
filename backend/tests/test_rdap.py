"""RDAP bootstrap, domain/IP/ASN extraction, port-43 fallback and redaction tests."""

from __future__ import annotations

import json
from typing import Any

from app.network.lookup.cache import TtlCache
from app.network.lookup.client import TextResponse
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.rdap import (
    SNAPSHOT_DATE,
    discover_domain_rdap,
    lookup_asn_rdap,
    lookup_domain_rdap,
    lookup_ip_rdap,
)


def _json_response(endpoint: str, payload: dict[str, Any], status_code: int = 200) -> TextResponse:
    return TextResponse(
        source="http",
        endpoint=endpoint,
        body=json.dumps(payload).encode("utf-8"),
        status_code=status_code,
    )


def test_domain_bootstrap_uses_iana_and_falls_back_to_snapshot() -> None:
    iana_dns = {
        "publication": "2026-12-02T00:00:00Z",
        "services": [[["example"], ["https://rdap.example.test/"]]],
    }
    calls: list[str] = []

    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        calls.append(url)
        return _json_response(url, iana_dns)

    cache: TtlCache[object] = TtlCache()
    entry = discover_domain_rdap("demo.example", fetch=fake_fetch, cache=cache)
    assert entry.base_url == "https://rdap.example.test/"
    assert "live" in entry.bootstrap_status

    def failing_fetch(url: str, **_kwargs: Any) -> TextResponse:
        raise LookupTransportError("offline")

    fallback = discover_domain_rdap("demo.com", fetch=failing_fetch, cache=TtlCache())
    assert fallback.base_url is not None
    assert "verisign.com" in fallback.base_url
    assert fallback.bootstrap_status == f"cached, {SNAPSHOT_DATE}"


def test_domain_whois_parses_rdap_and_labels_redacted_registrant() -> None:
    rdap_domain = {
        "ldhName": "example.com",
        "status": ["client transfer prohibited"],
        "events": [
            {"eventAction": "registration", "eventDate": "1995-08-14T04:00:00Z"},
            {"eventAction": "expiration", "eventDate": "2027-08-13T04:00:00Z"},
            {"eventAction": "last changed", "eventDate": "2026-08-14T07:01:00Z"},
        ],
        "nameservers": [{"ldhName": "A.IANA-SERVERS.NET"}, {"ldhName": "B.IANA-SERVERS.NET"}],
        "redacted": [{"name": {"description": "Registrant Name"}}],
        "entities": [
            {
                "roles": ["registrar"],
                "vcardArray": ["vcard", [["fn", {}, "text", "Example Registrar LLC"]]],
                "entities": [
                    {
                        "roles": ["abuse"],
                        "vcardArray": ["vcard", [["email", {}, "text", "abuse@example.net"]]],
                    }
                ],
            },
            {
                "roles": ["registrant"],
                "vcardArray": ["vcard", [["fn", {}, "text", "REDACTED FOR PRIVACY"]]],
            },
        ],
    }

    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "data.iana.org" in url:
            raise LookupTransportError("iana unreachable")
        return _json_response(url, rdap_domain)

    cache: TtlCache[object] = TtlCache()
    result = lookup_domain_rdap("Example.COM", fetch=fake_fetch, cache=cache)
    assert result.domain == "example.com"
    assert result.registrar == "Example Registrar LLC"
    assert result.creation_date == "1995-08-14T04:00:00Z"
    assert result.expiration_date == "2027-08-13T04:00:00Z"
    assert result.name_servers == ("a.iana-servers.net", "b.iana-servers.net")
    assert result.abuse_contact == "abuse@example.net"
    assert result.registrant == "redacted"
    assert result.source == "rdap"
    assert result.cached is False

    cached = lookup_domain_rdap("example.com", fetch=fake_fetch, cache=cache)
    assert cached.cached is True


def test_domain_whois_falls_back_to_port_43_when_rdap_fails() -> None:
    def fail_rdap(_url: str, **_kwargs: Any) -> TextResponse:
        raise LookupResponseError("Response is too large")

    whois_reply = (
        "Domain Name: EXAMPLE.COM\r\n"
        "Registrar: Fallback Registrar Inc.\r\n"
        "Creation Date: 2020-01-01T00:00:00Z\r\n"
        "Registry Expiry Date: 2028-01-01T00:00:00Z\r\n"
        "Name Server: NS1.EXAMPLE.COM\r\n"
        "Registrar Abuse Contact Email: abuse@fallback.example\r\n"
        "Registrant Organization: Redacted for Privacy\r\n"
    )

    def fake_whois(server: str, query: str) -> TextResponse:
        return TextResponse(source="whois", endpoint=server, body=whois_reply.encode("utf-8"))

    result = lookup_domain_rdap(
        "example.com",
        fetch=fail_rdap,
        whois_fetch=fake_whois,
        cache=TtlCache(),
    )
    assert result.source == "whois43"
    assert result.registrar == "Fallback Registrar Inc."
    assert result.name_servers == ("ns1.example.com",)
    assert result.abuse_contact == "abuse@fallback.example"
    assert result.registrant == "redacted"


def test_ip_rdap_returns_error_when_oversized_and_whois_unavailable() -> None:
    def fail_http(_url: str, **_kwargs: Any) -> TextResponse:
        raise LookupResponseError("Response is too large")

    result = lookup_ip_rdap(
        "8.8.8.8",
        fetch=fail_http,
        allow_whois43=False,
        cache=TtlCache(),
    )
    assert result.error is not None
    assert "too large" in result.error


def test_asn_rdap_extracts_holders_and_abuse_contact() -> None:
    payload = {
        "handle": "AS15169",
        "name": "GOOGLE",
        "country": "US",
        "status": ["active"],
        "events": [{"eventAction": "registration", "eventDate": "2000-03-30T00:00:00Z"}],
        "entities": [
            {
                "roles": ["registrant"],
                "vcardArray": ["vcard", [["fn", {}, "text", "Google LLC"]]],
            },
            {
                "roles": ["abuse"],
                "vcardArray": ["vcard", [["email", {}, "text", "network-abuse@google.com"]]],
            },
        ],
    }

    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "data.iana.org" in url:
            raise LookupTransportError("skip")
        return _json_response(url, payload)

    result = lookup_asn_rdap("AS15169", fetch=fake_fetch, cache=TtlCache())
    assert result.asn == 15169
    assert result.name == "GOOGLE"
    assert result.country == "US"
    assert result.holders == ("Google LLC",)
    assert result.abuse_contact == "network-abuse@google.com"
