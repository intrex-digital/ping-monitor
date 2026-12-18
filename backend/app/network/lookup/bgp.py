"""BGP Information adapters: RouteViews JSON, RDAP ASN/Whois and HE.net links (ADR-046).

Splits the eight BGP views cleanly:
- `prefix4` / `prefix6` and `peer4` / `peer6`: RouteViews JSON API (`af=4|6`) with at most one
  bounded retry after HTTP 429.
- `info` and `whois`: RDAP ASN lookup with bounded port-43 fallback.
- `graph4` and `graph6`: Validated HE.net link-outs (`https://bgp.he.net/AS<asn>#_graph4|6`);
  never fetches or scrapes HE.net HTML.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from app.network.lookup.cache import TtlCache
from app.network.lookup.client import MAX_RESPONSE_BYTES, TextResponse, fetch_http, whois_query
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.rdap import AsnRdapResult, lookup_asn_rdap
from app.network.lookup.validation import clean_text, validate_asn

BGP_VIEWS: tuple[str, ...] = (
    "info",
    "graph4",
    "graph6",
    "prefix4",
    "prefix6",
    "peer4",
    "peer6",
    "whois",
)
BgpView = Literal["info", "graph4", "graph6", "prefix4", "prefix6", "peer4", "peer6", "whois"]

ROUTEVIEWS_BASE_URL = "https://api.routeviews.org"
MAX_429_RETRY_S = 2.0
DEFAULT_BGP_TTL_S = 3600

HttpFetcher = Callable[..., TextResponse]
WhoisFetcher = Callable[..., TextResponse]
SleepFn = Callable[[float], None]


@dataclass(frozen=True, slots=True)
class BgpInfoResult:
    """Structured BGP information result for one of the eight views."""

    asn: int
    view: BgpView
    rows: tuple[dict[str, object], ...] = ()
    link_url: str | None = None
    note: str | None = None
    asn_info: AsnRdapResult | None = None
    source: str = "routeviews"
    cached: bool = False
    duration_ms: float = 0.0
    error: str | None = None


def validate_bgp_view(view: str) -> BgpView:
    """Validate one of the eight BGP view names."""
    normalised = view.strip().lower()
    if normalised not in BGP_VIEWS:
        raise ValueError(f"Choose one of the BGP views: {', '.join(BGP_VIEWS)}")
    return normalised  # type: ignore[return-value]


def build_he_net_link(asn_input: str | int, view: Literal["graph4", "graph6"]) -> str:
    """Build a validated external HE.net looking-glass link without making HTTP calls."""
    asn = asn_input if isinstance(asn_input, int) else validate_asn(asn_input)
    if asn < 1 or asn > 4294967295:
        asn = validate_asn(str(asn))
    anchor = "#_graph4" if view == "graph4" else "#_graph6"
    return f"https://bgp.he.net/AS{asn}{anchor}"


def _fetch_routeviews_json(
    endpoint: str,
    *,
    params: dict[str, str],
    fetch: HttpFetcher,
    sleep: SleepFn,
    retry_delay_s: float = 1.0,
) -> Any:
    """Fetch RouteViews JSON with at most one bounded retry on HTTP 429."""
    attempts = 0
    while True:
        attempts += 1
        try:
            response = fetch(endpoint, params=params, max_bytes=MAX_RESPONSE_BYTES)
            return json.loads(response.body.decode("utf-8", "strict"))
        except LookupTransportError as error:
            if "HTTP 429" in str(error) and attempts == 1:
                sleep(min(max(retry_delay_s, 0.0), MAX_429_RETRY_S))
                continue
            raise
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise LookupResponseError("RouteViews reply was not valid JSON") from error


def _extract_prefix_rows(payload: Any, *, af: int) -> tuple[dict[str, object], ...]:
    items: list[Any]
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        raw = payload.get("prefixes") or payload.get("results") or payload.get("data") or []
        items = raw if isinstance(raw, list) else []
    else:
        return ()

    rows: list[dict[str, object]] = []
    for item in items[:50]:
        if isinstance(item, str):
            rows.append({"prefix": clean_text(item, 64), "af": f"IPv{af}"})
        elif isinstance(item, dict):
            prefix = item.get("prefix") or item.get("cidr") or item.get("network")
            if not prefix:
                continue
            rows.append(
                {
                    "prefix": clean_text(str(prefix), 64),
                    "af": f"IPv{af}",
                    "origin": clean_text(str(item.get("origin") or item.get("asn") or ""), 24)
                    or None,
                    "rpki": clean_text(str(item.get("rpki") or item.get("roa_status") or ""), 32)
                    or None,
                }
            )
    return tuple(rows)


def _extract_peer_rows(payload: Any, *, af: int) -> tuple[dict[str, object], ...]:
    items: list[Any]
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        raw = (
            payload.get("peers")
            or payload.get("adjacent_asns")
            or payload.get("results")
            or payload.get("data")
            or []
        )
        items = raw if isinstance(raw, list) else []
    else:
        return ()

    rows: list[dict[str, object]] = []
    for item in items[:50]:
        if isinstance(item, (int, str)):
            rows.append({"peer_asn": f"AS{str(item).lstrip('ASas')}", "af": f"IPv{af}"})
        elif isinstance(item, dict):
            peer = item.get("asn") or item.get("peer_asn") or item.get("adjacent_asn")
            if peer is None:
                continue
            rows.append(
                {
                    "peer_asn": f"AS{str(peer).lstrip('ASas')}",
                    "af": f"IPv{af}",
                    "name": clean_text(str(item.get("name") or item.get("org") or ""), 120) or None,
                    "country": clean_text(str(item.get("country") or ""), 16) or None,
                }
            )
    return tuple(rows)


def query_routeviews(
    asn: int,
    view: Literal["prefix4", "prefix6", "peer4", "peer6"],
    *,
    fetch: HttpFetcher = fetch_http,
    sleep: SleepFn = time.sleep,
    cache: TtlCache[object] | None = None,
    max_ttl: int = DEFAULT_BGP_TTL_S,
    retry_delay_s: float = 1.0,
) -> BgpInfoResult:
    """Query RouteViews JSON API for IPv4/IPv6 prefixes or peers."""
    af = 4 if view.endswith("4") else 6
    active_cache = cache if cache is not None else TtlCache[object]()
    cache_key = f"routeviews:{view}:{asn}"
    cached = active_cache.get(cache_key)
    if isinstance(cached, BgpInfoResult):
        return BgpInfoResult(
            asn=cached.asn,
            view=cached.view,
            rows=cached.rows,
            note=cached.note,
            source=cached.source,
            cached=True,
            duration_ms=0.0,
            error=cached.error,
        )

    started = time.monotonic()
    if view.startswith("prefix"):
        endpoint = f"{ROUTEVIEWS_BASE_URL}/asn/{asn}"
        params = {"af": str(af)}
    else:
        endpoint = f"{ROUTEVIEWS_BASE_URL}/rib/peers"
        params = {"asn": str(asn), "af": str(af)}

    try:
        payload = _fetch_routeviews_json(
            endpoint,
            params=params,
            fetch=fetch,
            sleep=sleep,
            retry_delay_s=retry_delay_s,
        )
    except (LookupTransportError, LookupResponseError) as error:
        return BgpInfoResult(
            asn=asn,
            view=view,
            source="routeviews",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            error=clean_text(str(error), 200),
        )

    rows = (
        _extract_prefix_rows(payload, af=af)
        if view.startswith("prefix")
        else _extract_peer_rows(payload, af=af)
    )
    kind_label = "prefix" if view.startswith("prefix") else "peer"
    result = BgpInfoResult(
        asn=asn,
        view=view,
        rows=rows,
        note=f"{len(rows)} {kind_label}(es) from RouteViews IPv{af}",
        source="routeviews",
        duration_ms=round((time.monotonic() - started) * 1000, 2),
    )
    if max_ttl > 0:
        active_cache.set(cache_key, result, max_ttl)
    return result


def query_bgp_info(
    asn_input: str | int,
    view: BgpView,
    *,
    fetch: HttpFetcher = fetch_http,
    whois_fetch: WhoisFetcher = whois_query,
    sleep: SleepFn = time.sleep,
    cache: TtlCache[object] | None = None,
    allow_rdap: bool = True,
    allow_whois43: bool = True,
    max_ttl: int = DEFAULT_BGP_TTL_S,
    retry_delay_s: float = 1.0,
) -> BgpInfoResult:
    """Dispatch one of the eight BGP views to RouteViews, RDAP or validated HE.net links."""
    asn = asn_input if isinstance(asn_input, int) else validate_asn(asn_input)
    if view in ("graph4", "graph6"):
        url = build_he_net_link(asn, view)
        return BgpInfoResult(
            asn=asn,
            view=view,
            link_url=url,
            note="Opens externally on bgp.he.net; requires internet access in the browser.",
            source="he-net-link",
            duration_ms=0.0,
        )

    if view in ("prefix4", "prefix6", "peer4", "peer6"):
        return query_routeviews(
            asn,
            view,
            fetch=fetch,
            sleep=sleep,
            cache=cache,
            max_ttl=max_ttl,
            retry_delay_s=retry_delay_s,
        )

    rdap = lookup_asn_rdap(
        asn,
        fetch=fetch,
        whois_fetch=whois_fetch,
        cache=cache,
        allow_rdap=allow_rdap,
        allow_whois43=allow_whois43,
        max_ttl=max_ttl,
    )
    rows: list[dict[str, object]] = [
        {"field": "ASN", "value": f"AS{rdap.asn}"},
        {"field": "Handle", "value": rdap.handle or "-"},
        {"field": "Name", "value": rdap.name or "-"},
        {"field": "Description", "value": rdap.description or "-"},
        {"field": "Country", "value": rdap.country or "-"},
        {"field": "Holders", "value": ", ".join(rdap.holders) if rdap.holders else "-"},
        {"field": "Status", "value": ", ".join(rdap.status) if rdap.status else "-"},
        {"field": "Registered", "value": rdap.registration_date or "-"},
        {"field": "Updated", "value": rdap.changed_date or "-"},
        {"field": "Abuse contact", "value": rdap.abuse_contact or "-"},
        {"field": "Source", "value": f"{rdap.source} ({rdap.bootstrap})"},
    ]
    return BgpInfoResult(
        asn=asn,
        view=view,
        rows=tuple(rows),
        asn_info=rdap,
        note=rdap.error or f"AS{asn} {view} from {rdap.source}",
        source=rdap.source,
        cached=rdap.cached,
        duration_ms=rdap.duration_ms,
        error=rdap.error,
    )


__all__ = [
    "BGP_VIEWS",
    "BgpInfoResult",
    "BgpView",
    "build_he_net_link",
    "query_bgp_info",
    "query_routeviews",
    "validate_bgp_view",
]
