"""BGP Information tests: RouteViews af=4|6, 429 bounded retry, RDAP and HE.net links."""

from __future__ import annotations

import json
from typing import Any

from app.network.lookup.bgp import build_he_net_link, query_bgp_info, query_routeviews
from app.network.lookup.cache import TtlCache
from app.network.lookup.client import TextResponse
from app.network.lookup.errors import LookupTransportError


def test_he_net_links_are_validated_and_make_no_network_calls() -> None:
    assert build_he_net_link("AS15169", "graph4") == "https://bgp.he.net/AS15169#_graph4"
    assert build_he_net_link("15169", "graph6") == "https://bgp.he.net/AS15169#_graph6"

    result = query_bgp_info("AS15169", "graph4")
    assert result.link_url == "https://bgp.he.net/AS15169#_graph4"
    assert "externally" in (result.note or "")
    assert result.error is None


def test_routeviews_queries_prefixes_and_peers_with_af_and_bounded_429_retry() -> None:
    calls: list[tuple[str, dict[str, str]]] = []
    sleeps: list[float] = []
    responses: list[TextResponse | Exception] = [
        LookupTransportError("Endpoint returned HTTP 429"),
        TextResponse(
            source="http",
            endpoint="https://api.routeviews.org/asn/15169",
            body=json.dumps({"prefixes": [{"prefix": "8.8.8.0/24", "rpki": "valid"}]}).encode(
                "utf-8"
            ),
            status_code=200,
        ),
    ]

    def fake_fetch(endpoint: str, *, params: dict[str, str], **_kwargs: Any) -> TextResponse:
        calls.append((endpoint, dict(params)))
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    prefix4 = query_routeviews(
        15169,
        "prefix4",
        fetch=fake_fetch,
        sleep=sleeps.append,
        cache=TtlCache(),
        retry_delay_s=0.25,
    )
    assert prefix4.error is None
    assert len(calls) == 2
    assert calls[0][1] == {"af": "4"}
    assert sleeps == [0.25]
    assert prefix4.rows[0]["prefix"] == "8.8.8.0/24"

    # A persistent 429 stops after one bounded retry rather than looping
    always_429_calls: list[str] = []

    def always_429(endpoint: str, **_kwargs: Any) -> TextResponse:
        always_429_calls.append(endpoint)
        raise LookupTransportError("Endpoint returned HTTP 429")

    peer6 = query_routeviews(
        15169,
        "peer6",
        fetch=always_429,
        sleep=lambda _s: None,
        cache=TtlCache(),
    )
    assert len(always_429_calls) == 2
    assert "429" in (peer6.error or "")


def test_bgp_info_and_whois_views_come_from_rdap() -> None:
    payload = {
        "handle": "AS13335",
        "name": "CLOUDFLARENET",
        "country": "US",
        "entities": [
            {
                "roles": ["registrant"],
                "vcardArray": ["vcard", [["fn", {}, "text", "Cloudflare, Inc."]]],
            }
        ],
    }

    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "data.iana.org" in url:
            raise LookupTransportError("skip")
        return TextResponse(
            source="http",
            endpoint=url,
            body=json.dumps(payload).encode("utf-8"),
            status_code=200,
        )

    info = query_bgp_info("AS13335", "info", fetch=fake_fetch, cache=TtlCache())
    assert info.error is None
    fields = {row["field"]: row["value"] for row in info.rows}
    assert fields["ASN"] == "AS13335"
    assert fields["Name"] == "CLOUDFLARENET"
    assert "Cloudflare" in str(fields["Holders"])


def test_bgp_graph_builds_full_adjacency_graph_from_ripestat() -> None:
    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "as-overview" in url:
            body: dict[str, object] = {"data": {"holder": "GOOGLE"}}
        else:
            body = {
                "data": {
                    "neighbours": [
                        {
                            "asn": 3356,
                            "type": "left",
                            "power": 250,
                            "v4_peers": 180,
                            "v6_peers": 80,
                        },
                        {
                            "asn": 13335,
                            "type": "uncertain",
                            "power": 120,
                            "v4_peers": 90,
                            "v6_peers": 40,
                        },
                        {
                            "asn": 64500,
                            "type": "right",
                            "power": 40,
                            "v4_peers": 20,
                            "v6_peers": 0,
                        },
                    ]
                }
            }
        return TextResponse(
            source="http",
            endpoint=url,
            body=json.dumps(body).encode("utf-8"),
            status_code=200,
        )

    result = query_bgp_info(
        "AS15169", "graph4", fetch=fake_fetch, cache=TtlCache(), include_graph=True
    )
    assert result.error is None
    assert result.source == "ripestat"
    assert result.link_url == "https://bgp.he.net/AS15169#_graph4"
    assert result.graph is not None
    summary = result.graph["summary"]
    assert isinstance(summary, dict)
    assert summary["upstreams"] == 1
    assert summary["peers"] == 1
    assert summary["downstreams"] == 1
    assert summary["total"] == 3

    # IPv6 graph excludes neighbours with v6_peers == 0
    v6_result = query_bgp_info(
        "AS15169", "graph6", fetch=fake_fetch, cache=TtlCache(), include_graph=True
    )
    assert v6_result.graph is not None
    v6_summary = v6_result.graph["summary"]
    assert isinstance(v6_summary, dict)
    assert v6_summary["downstreams"] == 0
    assert v6_summary["total"] == 2
    assert v6_result.rows[0]["description"] == "GOOGLE"


def test_bgp_prefixes_and_peers_include_descriptions() -> None:
    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "as-overview" in url:
            return TextResponse(
                source="http",
                endpoint=url,
                body=json.dumps({"data": {"holder": "GOOGLE"}}).encode("utf-8"),
                status_code=200,
            )
        if "/rib/peers" in url:
            return TextResponse(
                source="http",
                endpoint=url,
                body=json.dumps({"peers": [{"asn": 3356, "country": "US"}]}).encode("utf-8"),
                status_code=200,
            )
        return TextResponse(
            source="http",
            endpoint=url,
            body=json.dumps({"prefixes": [{"prefix": "8.8.8.0/24", "rpki": "valid"}]}).encode(
                "utf-8"
            ),
            status_code=200,
        )

    cache: TtlCache[object] = TtlCache()
    prefix_res = query_bgp_info("AS15169", "prefix4", fetch=fake_fetch, cache=cache)
    assert prefix_res.rows[0]["description"] == "GOOGLE"

    peer_res = query_bgp_info("AS15169", "peer4", fetch=fake_fetch, cache=cache)
    assert peer_res.rows[0]["peer_asn"] == "AS3356"
    assert peer_res.rows[0]["description"] == "GOOGLE"


def test_bgp_peers_falls_back_to_ripestat_when_routeviews_returns_empty() -> None:
    def fake_fetch(url: str, **_kwargs: Any) -> TextResponse:
        if "/rib/peers" in url:
            return TextResponse(source="http", endpoint=url, body=b"[]", status_code=200)
        if "asn-neighbours" in url:
            return TextResponse(
                source="http",
                endpoint=url,
                body=json.dumps(
                    {
                        "data": {
                            "neighbours": [
                                {
                                    "asn": 3356,
                                    "type": "left",
                                    "power": 250,
                                    "v4_peers": 180,
                                    "v6_peers": 0,
                                },
                                {
                                    "asn": 13335,
                                    "type": "uncertain",
                                    "power": 120,
                                    "v4_peers": 90,
                                    "v6_peers": 40,
                                },
                            ]
                        }
                    }
                ).encode("utf-8"),
                status_code=200,
            )
        return TextResponse(
            source="http",
            endpoint=url,
            body=json.dumps({"data": {"holder": "CLOUDFLARENET"}}).encode("utf-8"),
            status_code=200,
        )

    cache: TtlCache[object] = TtlCache()
    v4 = query_bgp_info("AS15169", "peer4", fetch=fake_fetch, cache=cache)
    assert v4.source == "ripestat"
    assert len(v4.rows) == 2
    assert v4.rows[0]["peer_asn"] == "AS3356"
    assert v4.rows[0]["description"] == "CLOUDFLARENET"

    v6 = query_bgp_info("AS15169", "peer6", fetch=fake_fetch, cache=cache)
    assert len(v6.rows) == 1
    assert v6.rows[0]["peer_asn"] == "AS13335"
