"""BGP Information adapters: RouteViews JSON, RIPEstat graph data, RDAP ASN/Whois and HE.net links.

Splits the eight BGP views cleanly:
- `prefix4` / `prefix6` and `peer4` / `peer6`: RouteViews JSON API (`af=4|6`) with at most one
  bounded retry after HTTP 429.
- `graph4` / `graph6`: Full interactive adjacency graph built from RIPEstat `asn-neighbours` +
  `as-overview` JSON API (with RouteViews peers fallback), plus validated HE.net link-out.
  Calling `query_bgp_info(asn, "graph4"|"graph6")` without `include_graph=True` remains pure and
  returns the validated HE.net link without making network calls.
- `info` and `whois`: RDAP ASN lookup with bounded port-43 fallback.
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
RIPESTAT_NEIGHBOURS_URL = "https://stat.ripe.net/data/asn-neighbours/data.json"
RIPESTAT_OVERVIEW_URL = "https://stat.ripe.net/data/as-overview/data.json"
MAX_429_RETRY_S = 2.0
DEFAULT_BGP_TTL_S = 3600
MAX_GRAPH_NEIGHBOURS_PER_ROLE = 24
MAX_GRAPH_RESPONSE_BYTES = 524288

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
    graph: dict[str, object] | None = None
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


def _safe_int(value: object) -> int:
    try:
        return int(value) if isinstance(value, (int, str, float)) else 0
    except (TypeError, ValueError):
        return 0


def _fetch_ripestat_json(
    endpoint: str,
    *,
    params: dict[str, str],
    fetch: HttpFetcher,
    max_bytes: int = MAX_GRAPH_RESPONSE_BYTES,
) -> Any:
    try:
        response = fetch(endpoint, params=params, max_bytes=max_bytes)
        payload = json.loads(response.body.decode("utf-8", "strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LookupResponseError("RIPEstat reply was not valid JSON") from error
    if not isinstance(payload, dict):
        raise LookupResponseError("RIPEstat reply had an unexpected structure")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise LookupResponseError("RIPEstat reply did not include data")
    return data


def _build_graph_payload(
    asn: int,
    af: int,
    root_label: str,
    neighbours: list[dict[str, object]],
    *,
    max_per_role: int = MAX_GRAPH_NEIGHBOURS_PER_ROLE,
) -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    """Build a bounded, role-balanced BGP adjacency graph payload and table rows."""
    root_id = f"AS{asn}"
    role_buckets: dict[str, list[dict[str, object]]] = {
        "upstream": [],
        "peer": [],
        "downstream": [],
    }
    for item in neighbours:
        peer_asn = _safe_int(item.get("asn"))
        if peer_asn <= 0 or peer_asn == asn:
            continue
        raw_type = str(item.get("type") or "").lower()
        role = (
            "upstream"
            if raw_type == "left"
            else "downstream"
            if raw_type == "right"
            else "peer"
        )
        v4_peers = _safe_int(item.get("v4_peers"))
        v6_peers = _safe_int(item.get("v6_peers"))
        af_peers = v4_peers if af == 4 else v6_peers
        power = _safe_int(item.get("power"))
        # If RIPEstat reports explicit v4/v6 peer counts, keep neighbours active in this AF.
        if (v4_peers > 0 or v6_peers > 0) and af_peers <= 0:
            continue
        role_buckets[role].append(
            {
                "asn_num": peer_asn,
                "asn": f"AS{peer_asn}",
                "role": role,
                "power": power,
                "peers": af_peers if af_peers > 0 else power,
                "v4_peers": v4_peers,
                "v6_peers": v6_peers,
                "name": clean_text(str(item.get("name") or ""), 80) or None,
            }
        )

    for bucket in role_buckets.values():
        bucket.sort(key=lambda entry: (-_safe_int(entry["peers"]), -_safe_int(entry["power"])))

    total_up = len(role_buckets["upstream"])
    total_peer = len(role_buckets["peer"])
    total_down = len(role_buckets["downstream"])
    truncated = any(len(bucket) > max_per_role for bucket in role_buckets.values())

    nodes: list[dict[str, object]] = [
        {
            "id": root_id,
            "asn": root_id,
            "label": root_label or root_id,
            "role": "target",
            "power": 0,
            "peers": total_up + total_peer + total_down,
        }
    ]
    edges: list[dict[str, object]] = []
    rows: list[dict[str, object]] = []

    for role in ("upstream", "peer", "downstream"):
        for item in role_buckets[role][:max_per_role]:
            node_id = str(item["asn"])
            label = str(item["name"]) if item.get("name") else node_id
            nodes.append(
                {
                    "id": node_id,
                    "asn": node_id,
                    "label": label,
                    "role": role,
                    "power": item["power"],
                    "peers": item["peers"],
                    "v4_peers": item["v4_peers"],
                    "v6_peers": item["v6_peers"],
                }
            )
            if role == "upstream":
                edges.append(
                    {
                        "from": node_id,
                        "to": root_id,
                        "role": role,
                        "power": item["power"],
                        "peers": item["peers"],
                    }
                )
            elif role == "downstream":
                edges.append(
                    {
                        "from": root_id,
                        "to": node_id,
                        "role": role,
                        "power": item["power"],
                        "peers": item["peers"],
                    }
                )
            else:
                edges.append(
                    {
                        "from": node_id,
                        "to": root_id,
                        "role": role,
                        "power": item["power"],
                        "peers": item["peers"],
                    }
                )
            rows.append(
                {
                    "peer_asn": node_id,
                    "role": role,
                    "af": f"IPv{af}",
                    "name": item.get("name"),
                    "peers": item["peers"],
                    "power": item["power"],
                }
            )

    graph: dict[str, object] = {
        "root_asn": root_id,
        "root_label": root_label or root_id,
        "af": f"IPv{af}",
        "nodes": nodes,
        "edges": edges,
        "summary": {
            "upstreams": total_up,
            "peers": total_peer,
            "downstreams": total_down,
            "shown_upstreams": min(total_up, max_per_role),
            "shown_peers": min(total_peer, max_per_role),
            "shown_downstreams": min(total_down, max_per_role),
            "total": total_up + total_peer + total_down,
            "truncated": truncated,
        },
    }
    return graph, tuple(rows)


def query_bgp_graph(
    asn: int,
    view: Literal["graph4", "graph6"],
    *,
    fetch: HttpFetcher = fetch_http,
    sleep: SleepFn = time.sleep,
    cache: TtlCache[object] | None = None,
    max_ttl: int = DEFAULT_BGP_TTL_S,
    retry_delay_s: float = 1.0,
) -> BgpInfoResult:
    """Build a full IPv4 or IPv6 BGP propagation graph using RIPEstat (RouteViews fallback)."""
    af = 4 if view == "graph4" else 6
    he_url = build_he_net_link(asn, view)
    active_cache = cache if cache is not None else TtlCache[object]()
    cache_key = f"bgp_graph:{view}:{asn}"
    cached = active_cache.get(cache_key)
    if isinstance(cached, BgpInfoResult):
        return BgpInfoResult(
            asn=cached.asn,
            view=cached.view,
            rows=cached.rows,
            link_url=cached.link_url,
            note=cached.note,
            graph=cached.graph,
            source=cached.source,
            cached=True,
            duration_ms=0.0,
            error=cached.error,
        )

    started = time.monotonic()
    root_label = f"AS{asn}"
    try:
        overview = _fetch_ripestat_json(
            RIPESTAT_OVERVIEW_URL,
            params={"resource": f"AS{asn}"},
            fetch=fetch,
        )
        holder = overview.get("holder")
        if isinstance(holder, str) and holder.strip():
            root_label = clean_text(holder.strip(), 100)
    except (LookupTransportError, LookupResponseError):
        pass

    try:
        neighbour_data = _fetch_ripestat_json(
            RIPESTAT_NEIGHBOURS_URL,
            params={"resource": f"AS{asn}"},
            fetch=fetch,
        )
        raw_neighbours = neighbour_data.get("neighbours")
        if not isinstance(raw_neighbours, list):
            raise LookupResponseError("RIPEstat reply did not include neighbours")
        graph, rows = _build_graph_payload(asn, af, root_label, raw_neighbours)
        summary = graph["summary"]
        total = _safe_int(summary.get("total")) if isinstance(summary, dict) else len(rows)
        result = BgpInfoResult(
            asn=asn,
            view=view,
            rows=rows,
            link_url=he_url,
            note=f"{total} BGP neighbour(s) on IPv{af} from RIPEstat",
            graph=graph,
            source="ripestat",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
        )
        if max_ttl > 0:
            active_cache.set(cache_key, result, max_ttl)
        return result
    except (LookupTransportError, LookupResponseError) as ripestat_error:
        # Fallback: build a star graph from RouteViews peer list.
        rv_view: Literal["peer4", "peer6"] = "peer4" if af == 4 else "peer6"
        rv = query_routeviews(
            asn,
            rv_view,
            fetch=fetch,
            sleep=sleep,
            cache=active_cache,
            max_ttl=max_ttl,
            retry_delay_s=retry_delay_s,
        )
        if rv.error is not None or not rv.rows:
            return BgpInfoResult(
                asn=asn,
                view=view,
                link_url=he_url,
                note="Could not load live graph data; use the external HE.net link.",
                source="ripestat",
                duration_ms=round((time.monotonic() - started) * 1000, 2),
                error=clean_text(str(ripestat_error), 200),
            )
        fallback_neighbours: list[dict[str, object]] = []
        for row in rv.rows:
            peer_str = str(row.get("peer_asn") or "").lstrip("ASas")
            peer_num = _safe_int(peer_str)
            if peer_num > 0:
                fallback_neighbours.append(
                    {
                        "asn": peer_num,
                        "type": "uncertain",
                        "power": 1,
                        "v4_peers": 1 if af == 4 else 0,
                        "v6_peers": 1 if af == 6 else 0,
                        "name": row.get("name"),
                    }
                )
        graph, rows = _build_graph_payload(asn, af, root_label, fallback_neighbours)
        result = BgpInfoResult(
            asn=asn,
            view=view,
            rows=rows,
            link_url=he_url,
            note=f"{len(rows)} IPv{af} peer(s) from RouteViews (RIPEstat unavailable)",
            graph=graph,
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
    include_graph: bool = False,
    max_ttl: int = DEFAULT_BGP_TTL_S,
    retry_delay_s: float = 1.0,
) -> BgpInfoResult:
    """Dispatch one of the eight BGP views to RIPEstat, RouteViews, RDAP or HE.net links."""
    asn = asn_input if isinstance(asn_input, int) else validate_asn(asn_input)
    if view in ("graph4", "graph6"):
        if include_graph:
            return query_bgp_graph(
                asn,
                view,
                fetch=fetch,
                sleep=sleep,
                cache=cache,
                max_ttl=max_ttl,
                retry_delay_s=retry_delay_s,
            )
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
    "query_bgp_graph",
    "query_bgp_info",
    "query_routeviews",
    "validate_bgp_view",
]
