"""Tests for the IPinfo.io Lite & Free adapter and redirect header sanitisation."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Mapping
from typing import Any

from app.network.lookup.cache import TtlCache
from app.network.lookup.client import TextResponse, _BoundedRedirect
from app.network.lookup.errors import LookupTransportError
from app.network.lookup.ipinfo import IPINFO_FREE_URL, IPINFO_LITE_URL, lookup_ipinfo


def test_lookup_ipinfo_merges_free_and_lite_responses_and_caches() -> None:
    calls: list[tuple[str, Mapping[str, str] | None]] = []

    def fake_fetch(
        endpoint: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = 5.0,
        max_bytes: int = 16384,
    ) -> TextResponse:
        _ = (timeout, max_bytes)
        calls.append((endpoint, headers))
        if endpoint == IPINFO_FREE_URL.format(ip="8.8.8.8"):
            body = json.dumps(
                {
                    "ip": "8.8.8.8",
                    "hostname": "dns.google",
                    "city": "Mountain View",
                    "region": "California",
                    "country": "US",
                    "loc": "38.0088,-122.1175",
                    "org": "AS15169 Google LLC",
                    "postal": "94043",
                    "timezone": "America/Los_Angeles",
                    "anycast": True,
                }
            ).encode()
            return TextResponse(source="http", endpoint=endpoint, body=body, duration_ms=10.0)
        if endpoint == IPINFO_LITE_URL.format(ip="8.8.8.8"):
            body = json.dumps(
                {
                    "ip": "8.8.8.8",
                    "asn": "AS15169",
                    "as_name": "Google LLC",
                    "as_domain": "google.com",
                    "country_code": "US",
                    "country": "United States",
                    "continent_code": "NA",
                    "continent": "North America",
                }
            ).encode()
            return TextResponse(source="http", endpoint=endpoint, body=body, duration_ms=12.0)
        raise AssertionError(f"unexpected endpoint {endpoint}")

    cache: TtlCache[object] = TtlCache()
    result = lookup_ipinfo("8.8.8.8", token="demo-token", fetch=fake_fetch, cache=cache)

    assert result.error is None
    assert result.country == "United States"
    assert result.country_code == "US"
    assert result.continent == "North America (NA)"
    assert result.region == "California"
    assert result.city == "Mountain View"
    assert result.postal == "94043"
    assert result.coordinates == "38.0088,-122.1175"
    assert result.timezone == "America/Los_Angeles"
    assert result.hostname == "dns.google"
    assert result.anycast is True
    assert result.asn == "AS15169"
    assert result.org == "Google LLC"
    assert result.as_domain == "google.com"
    assert result.sources == ("ipinfo_free", "ipinfo_lite")
    assert len(calls) == 2
    assert all(hdrs == {"Authorization": "Bearer demo-token"} for _, hdrs in calls)

    cached = lookup_ipinfo("8.8.8.8", token="demo-token", fetch=fake_fetch, cache=cache)
    assert cached.cached is True
    assert cached.asn == "AS15169"
    assert len(calls) == 2


def test_lookup_ipinfo_uses_free_endpoint_when_no_token_and_handles_partial_failure() -> None:
    endpoints: list[str] = []

    def free_only_fetch(
        endpoint: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = 5.0,
        max_bytes: int = 16384,
    ) -> TextResponse:
        _ = (timeout, max_bytes)
        endpoints.append(endpoint)
        assert headers is None
        body = json.dumps(
            {
                "ip": "1.1.1.1",
                "city": "Sydney",
                "region": "New South Wales",
                "country": "AU",
                "org": "AS13335 Cloudflare, Inc.",
            }
        ).encode()
        return TextResponse(source="http", endpoint=endpoint, body=body)

    res = lookup_ipinfo("1.1.1.1", token=None, fetch=free_only_fetch)
    assert endpoints == [IPINFO_FREE_URL.format(ip="1.1.1.1")]
    assert res.error is None
    assert res.asn == "AS13335"
    assert res.org == "Cloudflare, Inc."
    assert res.city == "Sydney"
    assert res.sources == ("ipinfo_free",)

    def failing_free_working_lite(
        endpoint: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = 5.0,
        max_bytes: int = 16384,
    ) -> TextResponse:
        _ = (headers, timeout, max_bytes)
        if "lite" not in endpoint:
            raise LookupTransportError("Endpoint returned HTTP 429")
        body = json.dumps(
            {
                "ip": "1.1.1.1",
                "asn": "AS13335",
                "as_name": "Cloudflare, Inc.",
                "country": "Australia",
                "country_code": "AU",
            }
        ).encode()
        return TextResponse(source="http", endpoint=endpoint, body=body)

    partial = lookup_ipinfo("1.1.1.1", token="tok", fetch=failing_free_working_lite)
    assert partial.error is None
    assert partial.asn == "AS13335"
    assert partial.country == "Australia"
    assert partial.sources == ("ipinfo_lite",)


def test_lookup_ipinfo_rejects_private_ip_without_network_call() -> None:
    def boom(*_args: Any, **_kwargs: Any) -> TextResponse:
        raise AssertionError("network must not be called")

    res = lookup_ipinfo("192.168.1.1", token="tok", fetch=boom)
    assert res.error == "Address is not public"


def test_redirect_strips_authorization_when_crossing_hosts() -> None:
    handler = _BoundedRedirect(2, require_public=True)
    req = urllib.request.Request(
        "https://api.ipinfo.io/lite/8.8.8.8",
        headers={"Authorization": "Bearer secret"},
    )
    redirected = handler.redirect_request(
        req, None, 302, "Found", req.headers, "https://example.org/other"
    )
    assert redirected is not None
    assert redirected.get_header("Authorization") is None
