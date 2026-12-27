"""Runners for the on-demand lookup tools.

They use the live-channel run model from `services/tools.py`, so they inherit its concurrency cap,
streaming and shutdown behaviour. This module holds only the lookup-specific work: checking the
operator's policy, limiting requests, reading bundled data and reporting a structured result.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal, TypedDict

from app.network.dns import DnsCache, Resolution, Resolver
from app.network.lookup.bgp import (
    BgpInfoResult,
    BgpView,
    query_bgp_info,
    validate_bgp_view,
)
from app.network.lookup.cache import TtlCache
from app.network.lookup.dns_rr import (
    DnsLookup,
    DnsResponseError,
    MxLookup,
    query_dns,
    query_mx,
    validate_dns_record_type,
)
from app.network.lookup.dnsbl import DNSBL_SOURCES, DnsblSource, reverse_query_name
from app.network.lookup.errors import (
    LookupDisabledError,
    LookupRateLimitError,
    LookupResponseError,
    LookupTransportError,
)
from app.network.lookup.geolocation import GeoIpLookup, GeoIpRegistry
from app.network.lookup.ipinfo import IPINFO_ATTRIBUTION, IpInfoResult, lookup_ipinfo
from app.network.lookup.oui import OuiRegistry, OuiRegistryError, is_locally_administered
from app.network.lookup.public_ip import (
    PUBLIC_IP_ENDPOINTS,
    PublicIpObservation,
    query_public_ip,
)
from app.network.lookup.rdap import (
    DomainWhoisResult,
    RdapIpResult,
    lookup_domain_rdap,
    lookup_ip_rdap,
)
from app.network.lookup.results import LookupResult, SourceStatus
from app.network.lookup.sntp import (
    SntpLookup,
    query_sntp,
    query_sntp_pool,
    validate_ntp_organization,
)
from app.network.lookup.validation import (
    InvalidLookupInputError,
    classify_address,
    clean_text,
    is_local_scope,
    validate_asn,
    validate_domain,
    validate_ip_address,
    validate_ip_or_domain,
    validate_mac,
)
from app.network.results import PingOutcome, PingResult
from app.network.tcp import TcpProbe
from app.services.lookups import LookupPolicy, LookupRateLimiter, audit_lookup

Emit = Callable[[dict[str, Any]], None]


class IpBlacklistRow(TypedDict):
    source: str
    name: str
    zone: str
    documentation_url: str
    address: str
    listed: bool | None
    response_codes: list[str]
    resolver: str | None
    duration_ms: float
    error: str | None
    status: Literal["listed", "clear", "unsupported", "unavailable"]


class MacLookupRunner:
    """Resolve a MAC address to its IEEE vendor from the bundled registry."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        registry: OuiRegistry,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._registry = registry

    async def run(self, run_id: str, mac: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        normalised = validate_mac(mac)
        emit(
            {
                "run_id": run_id,
                "tool": "mac_lookup",
                "event": "started",
                "address": normalised,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        try:
            self._policy.allow("oui", scope="local")
            self._limiter.check(f"mac_lookup:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, normalised, client, str(error), "refused", emit, started)
            return

        try:
            match = await asyncio.to_thread(self._registry.lookup, normalised)
        except OuiRegistryError as error:
            self._refused(run_id, normalised, client, str(error), "unavailable", emit, started)
            return

        if is_locally_administered(normalised):
            classification = "locally-administered"
            vendor = None
            detail = "Locally administered address; no vendor is registered"
        elif match is None:
            classification = "not-found"
            vendor = None
            detail = "No IEEE assignment found for this prefix"
        else:
            classification = "registered"
            vendor = match.vendor
            detail = f"{match.vendor} ({match.registry}, {match.bits}-bit prefix)"

        result_event = {
            "run_id": run_id,
            "tool": "mac_lookup",
            "event": "result",
            "address": normalised,
            "classification": classification,
            "vendor": vendor,
            "prefix": None if match is None else match.prefix,
            "bits": None if match is None else match.bits,
            "registry": None if match is None else match.registry,
            "detail": detail,
            "at": datetime.now(UTC).isoformat(),
        }
        emit(result_event)

        duration_ms = round((time.monotonic() - started) * 1000, 2)
        result = LookupResult(
            tool="mac_lookup",
            target=normalised,
            sections={
                "classification": classification,
                "vendor": vendor,
                "prefix": None if match is None else match.prefix,
                "bits": None if match is None else match.bits,
                "registry": None if match is None else match.registry,
            },
            sources=(
                SourceStatus(
                    source="oui",
                    status=classification,
                    duration_ms=duration_ms,
                ),
            ),
            duration_ms=duration_ms,
        )
        emit({**result.as_event(), "run_id": run_id, "address": normalised, "ok": True})
        audit_lookup(
            "mac_lookup",
            client=client,
            target=normalised,
            outcome=classification,
            vendor=vendor or "none",
        )

    def _refused(
        self,
        run_id: str,
        normalised: str,
        client: str,
        reason: str,
        outcome: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "mac_lookup",
                "event": "result",
                "address": normalised,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        emit(
            {
                "run_id": run_id,
                "tool": "mac_lookup",
                "event": "finished",
                "address": normalised,
                "ok": False,
                "error": message,
                "duration_ms": duration_ms,
            }
        )
        audit_lookup(
            "mac_lookup", client=client, target=normalised, outcome=outcome, reason=message
        )


class IpLookupRunner:
    """Resolve an IP/host to classification, IPinfo geo/ASN, RDAP and offline GeoIP."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        geo_registry: GeoIpRegistry | None = None,
        resolver: Resolver | None = None,
        rdap_lookup: Callable[..., RdapIpResult] = lookup_ip_rdap,
        ipinfo_lookup: Callable[..., IpInfoResult] = lookup_ipinfo,
        ipinfo_token: str | None = None,
        cache: TtlCache[object] | None = None,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._geo_registry = geo_registry if geo_registry is not None else GeoIpRegistry()
        self._resolver = resolver if resolver is not None else DnsCache()
        self._rdap_lookup = rdap_lookup
        self._ipinfo_lookup = ipinfo_lookup
        self._ipinfo_token = ipinfo_token
        self._cache = cache if cache is not None else TtlCache[object]()
        self._max_ttl = max_ttl

    def check_policy(self, target: str) -> None:
        """Validate target and fail early if no public lookup source is available."""
        normalised, is_ip = validate_ip_or_domain(target)
        if is_ip and classify_address(normalised) != "public":
            return
        geo_reason = self._policy.reason("geoip", scope="local")
        ipinfo_reason = self._policy.reason("ipinfo", scope="external")
        rdap_reason = self._policy.reason("rdap", scope="external")
        whois_reason = self._policy.reason("whois43", scope="external")
        if (
            geo_reason is not None
            and ipinfo_reason is not None
            and rdap_reason is not None
            and whois_reason is not None
        ):
            raise LookupDisabledError(ipinfo_reason or rdap_reason)

    async def run(self, run_id: str, target: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        normalised, is_ip = validate_ip_or_domain(target)
        emit(
            {
                "run_id": run_id,
                "tool": "ip_lookup",
                "event": "started",
                "address": normalised,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        if is_ip:
            address = normalised
        else:
            resolution: Resolution = await asyncio.to_thread(self._resolver.resolve, normalised)
            if not resolution.ok or resolution.address is None:
                self._refused(
                    run_id,
                    normalised,
                    client,
                    resolution.error or "could not resolve the target",
                    "refused",
                    emit,
                    started,
                )
                return
            address = resolution.address

        scope = classify_address(address)
        try:
            self._limiter.check(f"ip_lookup:{client}")
        except LookupRateLimitError as error:
            self._refused(run_id, address, client, str(error), "refused", emit, started)
            return

        if scope != "public":
            duration_ms = round((time.monotonic() - started) * 1000, 2)
            detail = f"Classified locally as {scope}; not sent to external providers"
            emit(
                {
                    "run_id": run_id,
                    "tool": "ip_lookup",
                    "event": "result",
                    "address": address,
                    "query": normalised,
                    "scope": scope,
                    "classification": scope,
                    "sources": [{"source": "local", "ok": True, "status": scope, "error": None}],
                    "detail": detail,
                    "at": datetime.now(UTC).isoformat(),
                }
            )
            result = LookupResult(
                tool="ip_lookup",
                target=address,
                sections={"scope": scope, "query": normalised},
                sources=(
                    SourceStatus(source="local", ok=True, status=scope, duration_ms=duration_ms),
                ),
                duration_ms=duration_ms,
            )
            emit({**result.as_event(), "run_id": run_id, "address": address, "ok": True})
            audit_lookup("ip_lookup", client=client, target=address, outcome=scope)
            return

        geo_reason = self._policy.reason("geoip", scope="local")
        ipinfo_reason = self._policy.reason("ipinfo", scope="external")
        rdap_reason = self._policy.reason("rdap", scope="external")
        whois_reason = self._policy.reason("whois43", scope="external")

        if (
            geo_reason is not None
            and ipinfo_reason is not None
            and rdap_reason is not None
            and whois_reason is not None
        ):
            self._refused(
                run_id, address, client, ipinfo_reason or rdap_reason, "refused", emit, started
            )
            return

        sources: list[SourceStatus] = []
        geo: GeoIpLookup | None = None
        if geo_reason is None:
            geo = await asyncio.to_thread(self._geo_registry.lookup, address)
            sources.append(
                SourceStatus(
                    source="geoip",
                    ok=geo.available,
                    status="ok" if geo.available else "unavailable",
                    error=geo.reason,
                    duration_ms=geo.duration_ms,
                )
            )
        else:
            sources.append(
                SourceStatus(source="geoip", ok=False, status="unavailable", error=geo_reason)
            )

        async def _run_ipinfo() -> IpInfoResult | None:
            if ipinfo_reason is not None:
                return None
            return await asyncio.to_thread(
                self._ipinfo_lookup,
                address,
                token=self._ipinfo_token,
                cache=self._cache,
                max_ttl=self._max_ttl,
            )

        async def _run_rdap() -> RdapIpResult | None:
            if rdap_reason is not None and whois_reason is not None:
                return None
            return await asyncio.to_thread(
                self._rdap_lookup,
                address,
                cache=self._cache,
                allow_rdap=rdap_reason is None,
                allow_whois43=whois_reason is None,
                max_ttl=self._max_ttl,
            )

        ipinfo, rdap = await asyncio.gather(_run_ipinfo(), _run_rdap())

        if ipinfo is not None:
            source_label = "+".join(ipinfo.sources) if ipinfo.sources else "ipinfo"
            sources.append(
                SourceStatus(
                    source=source_label,
                    ok=ipinfo.error is None,
                    status="ok" if ipinfo.error is None else "error",
                    error=ipinfo.error,
                    duration_ms=ipinfo.duration_ms,
                    cached=ipinfo.cached,
                )
            )
        else:
            sources.append(
                SourceStatus(source="ipinfo", ok=False, status="disabled", error=ipinfo_reason)
            )

        if rdap is not None:
            sources.append(
                SourceStatus(
                    source=rdap.source,
                    ok=rdap.error is None,
                    status="ok" if rdap.error is None else "error",
                    error=rdap.error,
                    duration_ms=rdap.duration_ms,
                    cached=rdap.cached,
                )
            )
        else:
            sources.append(
                SourceStatus(source="rdap", ok=False, status="disabled", error=rdap_reason)
            )

        any_ok = any(status.ok for status in sources)
        country = (
            (ipinfo.country if ipinfo and ipinfo.country else None)
            or (rdap.country if rdap and rdap.country else None)
            or (geo.country if geo else None)
        )
        country_code = (ipinfo.country_code if ipinfo and ipinfo.country_code else None) or (
            rdap.country if rdap and rdap.country else None
        )
        continent = ipinfo.continent if ipinfo else None
        region = (ipinfo.region if ipinfo and ipinfo.region else None) or (
            geo.region if geo else None
        )
        city = (ipinfo.city if ipinfo and ipinfo.city else None) or (geo.city if geo else None)
        postal = ipinfo.postal if ipinfo else None
        coordinates = ipinfo.coordinates if ipinfo else None
        timezone = ipinfo.timezone if ipinfo else None
        hostname = ipinfo.hostname if ipinfo else None
        anycast = ipinfo.anycast if ipinfo else None
        org = (
            (ipinfo.org if ipinfo and ipinfo.org else None)
            or (rdap.org if rdap and rdap.org else None)
            or (geo.isp if geo else None)
        )
        asn = (
            (ipinfo.asn if ipinfo and ipinfo.asn else None)
            or (rdap.asn if rdap and rdap.asn else None)
            or (geo.asn if geo else None)
        )
        as_domain = ipinfo.as_domain if ipinfo else None

        attributions: list[str] = []
        if ipinfo is not None and ipinfo.error is None:
            attributions.append(IPINFO_ATTRIBUTION)
        if geo is not None and geo.available:
            attributions.append(geo.attribution)
        attribution = (
            " | ".join(attributions)
            if attributions
            else (geo.attribution if geo else self._geo_registry.attribution)
        )
        errors = [f"{s.source}: {s.error}" for s in sources if not s.ok and s.error]

        detail_parts = [part for part in (country, region, city, org, asn) if part]
        detail = (
            "; ".join(detail_parts)
            if detail_parts
            else (errors[0] if errors else "Lookup complete")
        )
        source_events = [item.as_event() for item in sources]

        emit(
            {
                "run_id": run_id,
                "tool": "ip_lookup",
                "event": "result",
                "address": address,
                "query": normalised,
                "scope": scope,
                "classification": scope,
                "country": country,
                "country_code": country_code,
                "continent": continent,
                "region": region,
                "city": city,
                "postal": postal,
                "coordinates": coordinates,
                "timezone": timezone,
                "hostname": hostname,
                "anycast": anycast,
                "isp": org,
                "org": org,
                "asn": asn,
                "as_domain": as_domain,
                "handle": None if rdap is None else rdap.handle,
                "cidr": None if rdap is None else rdap.cidr,
                "abuse_contact": None if rdap is None else rdap.abuse_contact,
                "registration_date": None if rdap is None else rdap.registration_date,
                "bootstrap": None if rdap is None else rdap.bootstrap,
                "attribution": attribution,
                "sources": source_events,
                "error": None if any_ok else (errors[0] if errors else "All lookup sources failed"),
                "detail": detail,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        duration_ms = round((time.monotonic() - started) * 1000, 2)
        result = LookupResult(
            tool="ip_lookup",
            target=address,
            sections={
                "scope": scope,
                "query": normalised,
                "country": country,
                "country_code": country_code,
                "continent": continent,
                "region": region,
                "city": city,
                "postal": postal,
                "coordinates": coordinates,
                "timezone": timezone,
                "hostname": hostname,
                "anycast": anycast,
                "org": org,
                "asn": asn,
                "as_domain": as_domain,
                "cidr": None if rdap is None else rdap.cidr,
                "handle": None if rdap is None else rdap.handle,
                "abuse_contact": None if rdap is None else rdap.abuse_contact,
                "attribution": attribution,
            },
            sources=tuple(sources),
            duration_ms=duration_ms,
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "address": address,
                "ok": any_ok,
                "error": None if any_ok else (errors[0] if errors else "All lookup sources failed"),
            }
        )
        audit_lookup(
            "ip_lookup",
            client=client,
            target=address,
            outcome="ok" if any_ok else "error",
            sources=",".join(s.source for s in sources if s.ok) or "none",
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        client: str,
        reason: str,
        outcome: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "ip_lookup",
                "event": "result",
                "address": target,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "ip_lookup",
                "event": "finished",
                "address": target,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup("ip_lookup", client=client, target=target, outcome=outcome, reason=message)


QueryMx = Callable[..., MxLookup]


def _resolver_scope(resolver: str | None) -> str:
    if not resolver or not resolver.strip():
        return "external"
    try:
        address = classify_address(resolver.strip())
    except InvalidLookupInputError:
        return "external"
    return "local" if is_local_scope(address) else "external"


class MxLookupRunner:
    """Resolve MX records with a bounded DNS client, secondary fallback, and a TTL cache."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: QueryMx = query_mx,
        cache: TtlCache[MxLookup] | None = None,
        resolver: str | None = None,
        fallback_resolver: str | None = None,
        timeout: float = 3.0,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._cache = cache if cache is not None else TtlCache[MxLookup]()
        self._resolver = resolver.strip() if resolver and resolver.strip() else None
        self._fallback_resolver = (
            fallback_resolver.strip() if fallback_resolver and fallback_resolver.strip() else None
        )
        self._timeout = timeout
        self._max_ttl = max_ttl

    def _scope(self) -> str:
        primary_scope = _resolver_scope(self._resolver)
        if primary_scope == "external":
            return "external"
        if self._fallback_resolver is not None:
            return _resolver_scope(self._fallback_resolver)
        return "local"

    def _run_query(self, target: str) -> MxLookup:
        if self._fallback_resolver is not None:
            return self._query(target, self._resolver, fallback_resolver=self._fallback_resolver)
        return self._query(target, self._resolver)

    async def run(self, run_id: str, domain: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        target = validate_domain(domain)
        emit(
            {
                "run_id": run_id,
                "tool": "mx_lookup",
                "event": "started",
                "query": target,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._policy.allow("mx", scope=self._scope())
            self._limiter.check(f"mx_lookup:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, target, client, str(error), emit, started)
            return

        resolver_key = "|".join(part for part in (self._resolver, self._fallback_resolver) if part)
        key = f"mx:{target}:{resolver_key or 'system'}"
        cached = self._cache.get(key)
        if cached is not None:
            lookup = cached
            from_cache = True
        else:
            try:
                lookup = await asyncio.to_thread(self._run_query, target)
            except (LookupTransportError, DnsResponseError, LookupResponseError) as error:
                self._refused(run_id, target, client, str(error), emit, started)
                return
            from_cache = False
            if lookup.error is None:
                ttl = min(self._max_ttl, min((record.ttl for record in lookup.records), default=60))
                self._cache.set(key, lookup, max(ttl, 1))

        records = [
            {"preference": record.preference, "exchange": record.exchange, "ttl": record.ttl}
            for record in lookup.records
        ]
        fallback_note = " (fallback resolver used)" if lookup.fallback_used else ""
        detail = (
            lookup.error
            if lookup.error is not None
            else (
                f"{len(records)} mail exchanger(s){fallback_note}"
                if records
                else f"No MX records{fallback_note}"
            )
        )
        emit(
            {
                "run_id": run_id,
                "tool": "mx_lookup",
                "event": "result",
                "query": target,
                "resolver": lookup.resolver,
                "resolvers_tried": list(lookup.resolvers_tried),
                "fallback_used": lookup.fallback_used,
                "records": records,
                "lookup_ms": lookup.duration_ms,
                "error": lookup.error,
                "detail": detail,
                "cached": from_cache,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        result = LookupResult(
            tool="mx_lookup",
            target=target,
            sections={"resolver": lookup.resolver, "records": records},
            sources=(
                SourceStatus(
                    source="dns",
                    ok=lookup.error is None,
                    status="ok" if lookup.error is None else "error",
                    error=lookup.error,
                    duration_ms=lookup.duration_ms,
                    cached=from_cache,
                ),
            ),
            duration_ms=round((time.monotonic() - started) * 1000, 2),
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "address": target,
                "ok": lookup.error is None,
                "found": len(records),
            }
        )
        audit_lookup(
            "mx_lookup",
            client=client,
            target=target,
            outcome="cached" if from_cache else ("error" if lookup.error else "ok"),
            found=len(records),
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "mx_lookup",
                "event": "result",
                "query": target,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "mx_lookup",
                "event": "finished",
                "address": target,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup("mx_lookup", client=client, target=target, outcome="refused", reason=message)


QueryDns = Callable[..., DnsLookup]


class DnsLookupRunner:
    """Resolve DNS records (A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA, or ALL)."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: QueryDns = query_dns,
        cache: TtlCache[DnsLookup] | None = None,
        resolver: str | None = None,
        fallback_resolver: str | None = None,
        timeout: float = 3.0,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._cache = cache if cache is not None else TtlCache[DnsLookup]()
        self._resolver = resolver.strip() if resolver and resolver.strip() else None
        self._fallback_resolver = (
            fallback_resolver.strip() if fallback_resolver and fallback_resolver.strip() else None
        )
        self._timeout = timeout
        self._max_ttl = max_ttl

    def _effective_resolvers(self, resolver_override: str | None) -> tuple[str | None, str | None]:
        override = (
            resolver_override.strip() if resolver_override and resolver_override.strip() else None
        )
        if override is None:
            return self._resolver, self._fallback_resolver
        if override.lower() == "system":
            return None, None
        return override, None

    def _scope(self, resolver_override: str | None = None) -> str:
        primary, fallback = self._effective_resolvers(resolver_override)
        primary_scope = _resolver_scope(primary)
        if primary_scope == "external":
            return "external"
        if fallback is not None:
            return _resolver_scope(fallback)
        return "local"

    def check_policy(self, resolver_override: str | None = None) -> None:
        self._policy.allow("dns", scope=self._scope(resolver_override))

    def _validate_target(self, target: str, record_type: str) -> str:
        candidate = target.strip()
        if record_type == "PTR":
            try:
                return validate_ip_address(candidate)
            except InvalidLookupInputError:
                pass
        return validate_domain(candidate)

    async def run(
        self,
        run_id: str,
        target_input: str,
        record_type_input: str,
        resolver_override: str | None,
        client: str,
        emit: Emit,
    ) -> None:
        started = time.monotonic()
        record_type = validate_dns_record_type(record_type_input)
        target = self._validate_target(target_input, record_type)
        primary, fallback = self._effective_resolvers(resolver_override)
        emit(
            {
                "run_id": run_id,
                "tool": "dns_lookup",
                "event": "started",
                "query": target,
                "record_type": record_type,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._policy.allow("dns", scope=self._scope(resolver_override))
            self._limiter.check(f"dns_lookup:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, target, record_type, client, str(error), emit, started)
            return

        resolver_key = "|".join(part for part in (primary, fallback) if part) or "system"
        cache_key = f"dns:{record_type}:{target}:{resolver_key}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            lookup = cached
            from_cache = True
        else:
            try:
                lookup = await asyncio.to_thread(
                    self._query,
                    target,
                    record_type,
                    primary,
                    fallback_resolver=fallback,
                    timeout=self._timeout,
                )
            except (
                LookupTransportError,
                DnsResponseError,
                LookupResponseError,
                InvalidLookupInputError,
            ) as error:
                self._refused(run_id, target, record_type, client, str(error), emit, started)
                return
            from_cache = False
            if lookup.error is None:
                ttl = min(self._max_ttl, min((rec.ttl for rec in lookup.records), default=60))
                self._cache.set(cache_key, lookup, max(ttl, 1))

        records = [
            {
                "type": rec.record_type,
                "name": rec.name,
                "value": rec.value,
                "ttl": rec.ttl,
            }
            for rec in lookup.records
        ]
        fallback_note = " (fallback resolver used)" if lookup.fallback_used else ""
        detail = (
            lookup.error
            if lookup.error is not None
            else (
                f"{len(records)} record(s){fallback_note}"
                if records
                else f"No {record_type} records{fallback_note}"
            )
        )
        emit(
            {
                "run_id": run_id,
                "tool": "dns_lookup",
                "event": "result",
                "query": lookup.query,
                "record_type": lookup.record_type,
                "resolver": lookup.resolver,
                "resolvers_tried": list(lookup.resolvers_tried),
                "fallback_used": lookup.fallback_used,
                "dns_records": records,
                "lookup_ms": lookup.duration_ms,
                "error": lookup.error,
                "detail": detail,
                "cached": from_cache,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        result = LookupResult(
            tool="dns_lookup",
            target=target,
            sections={
                "query": lookup.query,
                "record_type": lookup.record_type,
                "resolver": lookup.resolver,
                "records": records,
            },
            sources=(
                SourceStatus(
                    source="dns",
                    ok=lookup.error is None,
                    status="ok" if lookup.error is None else "error",
                    error=lookup.error,
                    duration_ms=lookup.duration_ms,
                    cached=from_cache,
                ),
            ),
            duration_ms=round((time.monotonic() - started) * 1000, 2),
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "address": target,
                "record_type": lookup.record_type,
                "ok": lookup.error is None,
                "found": len(records),
            }
        )
        audit_lookup(
            "dns_lookup",
            client=client,
            target=target,
            outcome="cached" if from_cache else ("error" if lookup.error else "ok"),
            record_type=record_type,
            found=len(records),
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        record_type: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "dns_lookup",
                "event": "result",
                "query": target,
                "record_type": record_type,
                "dns_records": [],
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "dns_lookup",
                "event": "finished",
                "address": target,
                "record_type": record_type,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup(
            "dns_lookup",
            client=client,
            target=target,
            outcome="refused",
            record_type=record_type,
            reason=message,
        )


QuerySntp = Callable[[str], SntpLookup]
QuerySntpPool = Callable[[str], list[SntpLookup]]


class SntpLookupRunner:
    """Query the configured server or a curated NTP pool organisation, strictly read-only."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: QuerySntp = query_sntp,
        pool_query: QuerySntpPool = query_sntp_pool,
        server: str | None = None,
        timeout: float = 3.0,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._pool_query = pool_query
        self._server = server
        self._timeout = timeout

    def _scope(self) -> str:
        if self._server is None:
            return "external"
        try:
            address = classify_address(self._server)
        except InvalidLookupInputError:
            return "external"
        return "local" if is_local_scope(address) else "external"

    def check_policy(self, organization: str | None = None) -> None:
        if organization and organization.strip().lower() != "configured":
            validate_ntp_organization(organization)
            self._policy.allow("sntp_pool", scope="external")
            return
        self._policy.allow("sntp", scope=self._scope())

    async def run(
        self,
        run_id: str,
        client: str,
        emit: Emit,
        organization: str | None = None,
    ) -> None:
        started = time.monotonic()
        org_clean = organization.strip().lower() if organization and organization.strip() else None
        is_pool = org_clean is not None and org_clean != "configured"

        if is_pool and org_clean is not None:
            org = validate_ntp_organization(org_clean)
            emit(
                {
                    "run_id": run_id,
                    "tool": "sntp_lookup",
                    "event": "started",
                    "address": org.label,
                    "organization": org.id,
                    "at": datetime.now(UTC).isoformat(),
                }
            )
            try:
                self._policy.allow("sntp_pool", scope="external")
                self._limiter.check(f"sntp_lookup:{client}")
            except (LookupDisabledError, LookupRateLimitError) as error:
                self._refused(run_id, org.label, client, str(error), emit, started)
                return

            try:
                lookups = await asyncio.to_thread(self._pool_query, org.id)
            except (LookupTransportError, LookupResponseError, InvalidLookupInputError) as error:
                self._refused(run_id, org.label, client, str(error), emit, started)
                return

            rows = [item.as_row() for item in lookups]
            succeeded = [item for item in lookups if item.error is None]
            first = succeeded[0] if succeeded else (lookups[0] if lookups else None)
            ok = len(succeeded) > 0
            detail = (
                f"{len(succeeded)}/{len(lookups)} NTP server(s) responded for {org.label}; "
                "read-only, the clock was not changed"
            )
            emit(
                {
                    "run_id": run_id,
                    "tool": "sntp_lookup",
                    "event": "result",
                    "address": org.label,
                    "organization": org.id,
                    "rows": rows,
                    "stratum": None if first is None else first.stratum,
                    "reference": None if first is None else first.reference,
                    "offset_ms": None if first is None else first.offset_ms,
                    "delay_ms": None if first is None else first.delay_ms,
                    "jitter_ms": None,
                    "server_time": None if first is None else first.server_time,
                    "error": None if ok else (first.error if first else "No servers responded"),
                    "detail": detail,
                    "at": datetime.now(UTC).isoformat(),
                }
            )
            duration_ms = round((time.monotonic() - started) * 1000, 2)
            emit(
                {
                    "run_id": run_id,
                    "tool": "sntp_lookup",
                    "event": "finished",
                    "address": org.label,
                    "organization": org.id,
                    "ok": ok,
                    "found": len(succeeded),
                    "error": None if ok else "No NTP servers responded",
                    "duration_ms": duration_ms,
                }
            )
            audit_lookup(
                "sntp_lookup",
                client=client,
                target=org.id,
                outcome="ok" if ok else "error",
                responded=len(succeeded),
                total=len(lookups),
            )
            return

        server = self._server or ""
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "started",
                "address": server,
                "organization": "configured",
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._policy.allow("sntp", scope=self._scope())
            self._limiter.check(f"sntp_lookup:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, server, client, str(error), emit, started)
            return

        try:
            lookup = await asyncio.to_thread(self._query, self._server or "")
        except (LookupTransportError, LookupResponseError, InvalidLookupInputError) as error:
            self._refused(run_id, server, client, str(error), emit, started)
            return

        ok = lookup.error is None
        if ok:
            detail = (
                f"offset {lookup.offset_ms:+.3f} ms, delay {lookup.delay_ms:.3f} ms, "
                f"stratum {lookup.stratum}; read-only, the clock was not changed"
            )
        else:
            detail = lookup.error or "the time lookup failed"
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "result",
                "address": lookup.server,
                "organization": "configured",
                "rows": [lookup.as_row()],
                "stratum": lookup.stratum,
                "reference": lookup.reference,
                "offset_ms": lookup.offset_ms,
                "delay_ms": lookup.delay_ms,
                "jitter_ms": lookup.jitter_ms,
                "server_time": lookup.server_time,
                "error": lookup.error,
                "detail": detail,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "finished",
                "address": lookup.server,
                "ok": ok,
                "error": lookup.error,
                "duration_ms": duration_ms,
            }
        )
        audit_lookup(
            "sntp_lookup",
            client=client,
            target=lookup.server,
            outcome="ok" if ok else "error",
            stratum=lookup.stratum or "none",
        )

    def _refused(
        self,
        run_id: str,
        server: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "result",
                "address": server,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "finished",
                "address": server,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup("sntp_lookup", client=client, target=server, outcome="refused", reason=message)


DEFAULT_SCAN_WORKERS = 32
DEFAULT_SCAN_TIMEOUT_MS = 800
DEFAULT_SCAN_DEADLINE_S = 15.0


def _port_state(result: PingResult) -> tuple[str, str | None, float | None]:
    """Map a TCP connect result to a port state and bounded display detail."""
    if result.outcome is PingOutcome.REPLY:
        return "open", None, result.rtt_ms
    if result.outcome is PingOutcome.TIMEOUT:
        return "filtered", None, None
    return "closed", clean_text(result.error or "the connection was refused", 120), None


class PortScanRunner:
    """Bounded TCP-connect scan of a caller-chosen port list.

    Authorised use only: public targets need an explicit opt-in as well as the master egress flag.
    No SYN packets, no banners, no service detection — just a connect and a close.
    """

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        tcp: TcpProbe | None = None,
        resolver: Resolver | None = None,
        max_workers: int = DEFAULT_SCAN_WORKERS,
        timeout_ms: int = DEFAULT_SCAN_TIMEOUT_MS,
        deadline_s: float = DEFAULT_SCAN_DEADLINE_S,
    ) -> None:
        if max_workers < 1 or timeout_ms < 1 or deadline_s <= 0:
            raise ValueError("a scan needs positive bounds")
        self._policy = policy
        self._limiter = limiter
        self._tcp = tcp if tcp is not None else TcpProbe()
        self._resolver = resolver if resolver is not None else DnsCache()
        self._max_workers = max_workers
        self._timeout_ms = timeout_ms
        self._deadline_s = deadline_s

    async def _resolve(self, target: str) -> tuple[str, str]:
        try:
            address = validate_ip_address(target)
        except InvalidLookupInputError:
            resolution: Resolution = await asyncio.to_thread(self._resolver.resolve, target)
            if not resolution.ok or resolution.address is None:
                raise InvalidLookupInputError(
                    resolution.error or "could not resolve the scan target"
                ) from None
            address = resolution.address
        scope = classify_address(address)
        return address, "local" if is_local_scope(scope) else "external"

    async def run(
        self,
        run_id: str,
        target: str,
        ports: tuple[int, ...],
        client: str,
        emit: Emit,
    ) -> None:
        started = time.monotonic()
        emit(
            {
                "run_id": run_id,
                "tool": "port_scan",
                "event": "started",
                "address": target,
                "ports": len(ports),
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            address, scope = await self._resolve(target)
            self._policy.allow("port-scan", scope=scope)
            self._limiter.check(f"port_scan:{client}")
        except (InvalidLookupInputError, LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, target, client, str(error), emit, started)
            return

        semaphore = asyncio.Semaphore(min(self._max_workers, len(ports)))

        async def probe(port: int) -> dict[str, object]:
            async with semaphore:
                if time.monotonic() - started > self._deadline_s:
                    return {"port": port, "state": "skipped", "detail": "the deadline was reached"}
                result = await asyncio.to_thread(
                    self._tcp.probe, address, port=port, timeout_ms=self._timeout_ms
                )
                state, detail, rtt = _port_state(result)
                return {"port": port, "state": state, "rtt_ms": rtt, "detail": detail}

        try:
            rows = await asyncio.wait_for(
                asyncio.gather(*(probe(port) for port in ports)),
                timeout=self._deadline_s,
            )
        except TimeoutError:
            self._refused(run_id, address, client, "the scan deadline was reached", emit, started)
            return

        counts = Counter(str(row["state"]) for row in rows)
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        summary_detail = (
            f"{counts['open']} open, {counts['closed']} closed, {counts['filtered']} filtered"
        )
        emit(
            {
                "run_id": run_id,
                "tool": "port_scan",
                "event": "result",
                "address": address,
                "scope": scope,
                "rows": list(rows),
                "scanned": len(rows),
                "detail": summary_detail,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "port_scan",
                "event": "finished",
                "address": address,
                "ok": True,
                "scanned": len(rows),
                "open": counts["open"],
                "closed": counts["closed"],
                "filtered": counts["filtered"],
                "duration_ms": duration_ms,
            }
        )
        audit_lookup(
            "port_scan",
            client=client,
            target=address,
            outcome="ok",
            scope=scope,
            open_ports=counts["open"],
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "port_scan",
                "event": "result",
                "address": target,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "port_scan",
                "event": "finished",
                "address": target,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup("port_scan", client=client, target=target, outcome="refused", reason=message)


class DomainWhoisRunner:
    """Resolve a domain name via IANA dns.json RDAP bootstrap with bounded port-43 fallback."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        lookup: Callable[..., DomainWhoisResult] = lookup_domain_rdap,
        cache: TtlCache[object] | None = None,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._lookup = lookup
        self._cache = cache if cache is not None else TtlCache[object]()
        self._max_ttl = max_ttl

    def check_policy(self) -> None:
        rdap_reason = self._policy.reason("rdap", scope="external")
        whois_reason = self._policy.reason("whois43", scope="external")
        if rdap_reason is not None and whois_reason is not None:
            raise LookupDisabledError(rdap_reason)

    async def run(self, run_id: str, domain: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        target = validate_domain(domain)
        emit(
            {
                "run_id": run_id,
                "tool": "domain_whois",
                "event": "started",
                "query": target,
                "address": target,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        rdap_reason = self._policy.reason("rdap", scope="external")
        whois_reason = self._policy.reason("whois43", scope="external")
        if rdap_reason is not None and whois_reason is not None:
            self._refused(run_id, target, client, rdap_reason, "refused", emit, started)
            return

        try:
            self._limiter.check(f"domain_whois:{client}")
        except LookupRateLimitError as error:
            self._refused(run_id, target, client, str(error), "refused", emit, started)
            return

        whois = await asyncio.to_thread(
            self._lookup,
            target,
            cache=self._cache,
            allow_rdap=rdap_reason is None,
            allow_whois43=whois_reason is None,
            max_ttl=self._max_ttl,
        )

        ok = whois.error is None
        detail = (
            whois.error
            if whois.error is not None
            else (
                f"{whois.registrar or 'Registered'} ({whois.source}; bootstrap {whois.bootstrap})"
            )
        )
        emit(
            {
                "run_id": run_id,
                "tool": "domain_whois",
                "event": "result",
                "address": target,
                "domain": whois.domain,
                "registrar": whois.registrar,
                "creation_date": whois.creation_date,
                "expiration_date": whois.expiration_date,
                "updated_date": whois.updated_date,
                "name_servers": list(whois.name_servers),
                "statuses": list(whois.status),
                "abuse_contact": whois.abuse_contact,
                "registrant": whois.registrant,
                "source": whois.source,
                "bootstrap": whois.bootstrap,
                "cached": whois.cached,
                "error": whois.error,
                "detail": detail,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        duration_ms = round((time.monotonic() - started) * 1000, 2)
        result = LookupResult(
            tool="domain_whois",
            target=target,
            sections={
                "domain": whois.domain,
                "registrar": whois.registrar,
                "creation_date": whois.creation_date,
                "expiration_date": whois.expiration_date,
                "updated_date": whois.updated_date,
                "name_servers": list(whois.name_servers),
                "status": list(whois.status),
                "abuse_contact": whois.abuse_contact,
                "registrant": whois.registrant,
                "bootstrap": whois.bootstrap,
            },
            sources=(
                SourceStatus(
                    source=whois.source,
                    ok=ok,
                    status="ok" if ok else "error",
                    error=whois.error,
                    duration_ms=whois.duration_ms,
                    cached=whois.cached,
                ),
            ),
            duration_ms=duration_ms,
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "address": target,
                "ok": ok,
                "error": whois.error,
            }
        )
        audit_lookup(
            "domain_whois",
            client=client,
            target=target,
            outcome="cached" if whois.cached else ("ok" if ok else "error"),
            source=whois.source,
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        client: str,
        reason: str,
        outcome: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "domain_whois",
                "event": "result",
                "address": target,
                "domain": target,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "domain_whois",
                "event": "finished",
                "address": target,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup("domain_whois", client=client, target=target, outcome=outcome, reason=message)


class BgpInfoRunner:
    """Present the eight BGP views using RouteViews, RDAP and validated HE.net links."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: Callable[..., BgpInfoResult] = query_bgp_info,
        cache: TtlCache[object] | None = None,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._cache = cache if cache is not None else TtlCache[object]()
        self._max_ttl = max_ttl

    def check_policy(self, view: BgpView) -> None:
        if view in ("graph4", "graph6"):
            return
        if view in ("prefix4", "prefix6", "peer4", "peer6"):
            self._policy.allow("bgp", scope="external")
            return
        rdap_reason = self._policy.reason("rdap", scope="external")
        whois_reason = self._policy.reason("whois43", scope="external")
        if rdap_reason is not None and whois_reason is not None:
            raise LookupDisabledError(rdap_reason)

    async def run(
        self,
        run_id: str,
        asn_input: str,
        view_input: str,
        client: str,
        emit: Emit,
    ) -> None:
        started = time.monotonic()
        asn = validate_asn(asn_input)
        view = validate_bgp_view(view_input)
        target = f"AS{asn}"
        emit(
            {
                "run_id": run_id,
                "tool": "bgp_info",
                "event": "started",
                "address": target,
                "view": view,
                "at": datetime.now(UTC).isoformat(),
            }
        )

        rdap_reason: str | None = None
        whois_reason: str | None = None
        try:
            if view in ("prefix4", "prefix6", "peer4", "peer6"):
                self._policy.allow("bgp", scope="external")
            elif view in ("info", "whois"):
                rdap_reason = self._policy.reason("rdap", scope="external")
                whois_reason = self._policy.reason("whois43", scope="external")
                if rdap_reason is not None and whois_reason is not None:
                    raise LookupDisabledError(rdap_reason)
            self._limiter.check(f"bgp_info:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, target, view, client, str(error), "refused", emit, started)
            return

        include_graph = view in ("graph4", "graph6") and self._policy.available(
            "bgp", scope="external"
        )
        bgp = await asyncio.to_thread(
            self._query,
            asn,
            view,
            cache=self._cache,
            allow_rdap=rdap_reason is None,
            allow_whois43=whois_reason is None,
            include_graph=include_graph,
            max_ttl=self._max_ttl,
        )
        ok = bgp.error is None
        emit(
            {
                "run_id": run_id,
                "tool": "bgp_info",
                "event": "result",
                "address": target,
                "asn": target,
                "view": view,
                "rows": list(bgp.rows),
                "graph": bgp.graph,
                "he_net_url": bgp.link_url,
                "note": bgp.note,
                "source": bgp.source,
                "cached": bgp.cached,
                "error": bgp.error,
                "detail": bgp.error or bgp.note or f"{target} ({view})",
                "at": datetime.now(UTC).isoformat(),
            }
        )

        duration_ms = round((time.monotonic() - started) * 1000, 2)
        result = LookupResult(
            tool="bgp_info",
            target=target,
            sections={
                "asn": target,
                "view": view,
                "rows": list(bgp.rows),
                "graph": bgp.graph,
                "he_net_url": bgp.link_url,
                "note": bgp.note,
            },
            sources=(
                SourceStatus(
                    source=bgp.source,
                    ok=ok,
                    status="ok" if ok else "error",
                    error=bgp.error,
                    duration_ms=bgp.duration_ms,
                    cached=bgp.cached,
                ),
            ),
            duration_ms=duration_ms,
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "address": target,
                "view": view,
                "ok": ok,
                "error": bgp.error,
            }
        )
        audit_lookup(
            "bgp_info",
            client=client,
            target=target,
            outcome="cached" if bgp.cached else ("ok" if ok else "error"),
            view=view,
            source=bgp.source,
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        view: BgpView,
        client: str,
        reason: str,
        outcome: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "bgp_info",
                "event": "result",
                "address": target,
                "asn": target,
                "view": view,
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "bgp_info",
                "event": "finished",
                "address": target,
                "view": view,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup(
            "bgp_info", client=client, target=target, outcome=outcome, view=view, reason=message
        )


class WhatIsMyIpRunner:
    """Discover the PulseMonitor server's IPv4 and IPv6 public egress addresses."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        lookup: Callable[[str], PublicIpObservation] = query_public_ip,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._lookup = lookup

    def check_policy(self) -> None:
        self._policy.allow("public-ip", scope="external")

    async def run(self, run_id: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        emit(
            {
                "run_id": run_id,
                "tool": "whatismyip",
                "event": "started",
                "query": "PulseMonitor server egress",
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._policy.allow("public-ip", scope="external")
            self._limiter.check(f"whatismyip:{client}")
        except (LookupDisabledError, LookupRateLimitError) as error:
            self._refused(run_id, client, str(error), emit, started)
            return

        observations = await asyncio.gather(
            *(asyncio.to_thread(self._lookup, family) for family in PUBLIC_IP_ENDPOINTS)
        )
        rows = [
            {
                "family": item.family,
                "address": item.address,
                "status": item.status,
                "source": item.source,
                "duration_ms": item.duration_ms,
                "error": item.error,
            }
            for item in observations
        ]
        addresses = [item.address for item in observations if item.address is not None]
        source_statuses = [
            SourceStatus(
                source=f"ipify-{item.family.lower()}",
                ok=item.address is not None,
                status=item.status,
                error=item.error,
                duration_ms=item.duration_ms,
            )
            for item in observations
        ]
        ok = bool(addresses)
        partial = any(item.address is None for item in observations)
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        detail = (
            f"{len(addresses)} address family/families detected"
            if ok
            else "No public egress address could be detected"
        )
        result = LookupResult(
            tool="whatismyip",
            target="PulseMonitor server egress",
            sections={"addresses": addresses, "rows": rows},
            sources=tuple(source_statuses),
            duration_ms=duration_ms,
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "event": "result",
                "query": "PulseMonitor server egress",
                "addresses": addresses,
                "rows": rows,
                "ok": ok,
                "partial": partial,
                "detail": detail,
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "whatismyip",
                "event": "finished",
                "ok": ok,
                "partial": partial,
                "error": None if ok else detail,
                "duration_ms": duration_ms,
            }
        )
        audit_lookup(
            "whatismyip",
            client=client,
            target="PulseMonitor server egress",
            outcome="partial" if partial else ("ok" if ok else "unavailable"),
        )

    def _refused(
        self,
        run_id: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "whatismyip",
                "event": "result",
                "query": "PulseMonitor server egress",
                "rows": [],
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "whatismyip",
                "event": "finished",
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup(
            "whatismyip",
            client=client,
            target="PulseMonitor server egress",
            outcome="refused",
            reason=message,
        )


class IpBlacklistRunner:
    """Check a public IP against the supported, low-volume DNSBL sources."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: Callable[..., DnsLookup] = query_dns,
        resolver: str | None = None,
        fallback_resolver: str | None = None,
        timeout: float = 3.0,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._resolver = resolver.strip() if resolver and resolver.strip() else None
        self._fallback_resolver = (
            fallback_resolver.strip() if fallback_resolver and fallback_resolver.strip() else None
        )
        self._timeout = timeout

    def check_policy(self, address: str) -> str:
        """Validate the target and enforce external-lookup policy before a run is queued."""
        normalised = validate_ip_address(address)
        scope = classify_address(normalised)
        if scope != "public":
            raise InvalidLookupInputError("Only public IP addresses can be checked against DNSBLs")
        self._policy.allow("ip-blacklist", scope="external")
        return normalised

    async def _query_source(
        self, address: str, source: DnsblSource, ip_version: int
    ) -> IpBlacklistRow:
        supports_family = source.supports_ipv4 if ip_version == 4 else source.supports_ipv6
        base: IpBlacklistRow = {
            "source": source.id,
            "name": source.name,
            "zone": source.zone,
            "documentation_url": source.documentation_url,
            "address": address,
            "listed": None,
            "response_codes": [],
            "resolver": None,
            "duration_ms": 0.0,
            "error": None,
            "status": "unavailable",
        }
        if not supports_family:
            return {
                **base,
                "status": "unsupported",
                "error": f"{source.name} does not support IPv{ip_version}",
            }

        query_name = reverse_query_name(address, source.zone)
        try:
            lookup = await asyncio.to_thread(
                self._query,
                query_name,
                "A",
                self._resolver,
                fallback_resolver=self._fallback_resolver,
                timeout=self._timeout,
            )
        except (
            LookupTransportError,
            LookupResponseError,
            DnsResponseError,
            InvalidLookupInputError,
        ) as error:
            return {
                **base,
                "status": "unavailable",
                "error": clean_text(str(error), 200),
            }

        response_codes = [record.value for record in lookup.records]
        if lookup.error is None:
            status_text: Literal["listed", "clear", "unavailable"] = (
                "listed" if response_codes else "clear"
            )
            listed: bool | None = bool(response_codes)
            error_text = None
        elif lookup.error == "the domain does not exist":
            status_text = "clear"
            listed = False
            error_text = None
        else:
            status_text = "unavailable"
            listed = None
            error_text = clean_text(lookup.error, 200)
        return {
            **base,
            "status": status_text,
            "listed": listed,
            "response_codes": response_codes,
            "resolver": lookup.resolver,
            "duration_ms": lookup.duration_ms,
            "error": error_text,
        }

    async def run(self, run_id: str, address: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        try:
            target = self.check_policy(address)
        except (InvalidLookupInputError, LookupDisabledError) as error:
            self._refused(
                run_id,
                clean_text(address, 253),
                client,
                str(error),
                emit,
                started,
            )
            return
        ip_version = 6 if ":" in target else 4
        emit(
            {
                "run_id": run_id,
                "tool": "ip_blacklist",
                "event": "started",
                "address": target,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._limiter.check(f"ip_blacklist:{client}")
        except LookupRateLimitError as error:
            self._refused(run_id, target, client, str(error), emit, started)
            return

        rows = list(
            await asyncio.gather(
                *(self._query_source(target, source, ip_version) for source in DNSBL_SOURCES)
            )
        )
        checked = sum(row["status"] in {"listed", "clear"} for row in rows)
        listed = [str(row["name"]) for row in rows if row["status"] == "listed"]
        failures = sum(row["status"] == "unavailable" for row in rows)
        unsupported = sum(row["status"] == "unsupported" for row in rows)
        ok = checked > 0
        partial = failures > 0 or unsupported > 0
        if listed:
            detail = f"Listed by {len(listed)} of {checked} checked DNSBL sources"
        elif checked:
            detail = f"Not listed by {checked} checked DNSBL sources"
        else:
            detail = f"No configured DNSBL source supports IPv{ip_version}"
        if failures:
            detail += f"; {failures} source(s) unavailable"

        source_statuses = [
            SourceStatus(
                source=row["name"],
                ok=row["status"] in {"listed", "clear"},
                status=row["status"],
                error=row["error"],
                duration_ms=row["duration_ms"],
            )
            for row in rows
        ]
        duration_ms = round((time.monotonic() - started) * 1000, 2)
        result = LookupResult(
            tool="ip_blacklist",
            target=target,
            sections={"rows": rows, "listed_by": listed, "checked": checked},
            sources=tuple(source_statuses),
            duration_ms=duration_ms,
        )
        emit(
            {
                **result.as_event(),
                "run_id": run_id,
                "event": "result",
                "address": target,
                "rows": rows,
                "found": len(listed),
                "ok": ok,
                "partial": partial,
                "detail": detail,
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "ip_blacklist",
                "event": "finished",
                "address": target,
                "found": len(listed),
                "checked": checked,
                "ok": ok,
                "partial": partial,
                "error": None if ok else detail,
                "duration_ms": duration_ms,
            }
        )
        audit_lookup(
            "ip_blacklist",
            client=client,
            target=target,
            outcome="partial" if partial else ("listed" if listed else "clear"),
            listed_count=len(listed),
            checked_count=checked,
        )

    def _refused(
        self,
        run_id: str,
        target: str,
        client: str,
        reason: str,
        emit: Emit,
        started: float,
    ) -> None:
        message = clean_text(reason, 200)
        emit(
            {
                "run_id": run_id,
                "tool": "ip_blacklist",
                "event": "result",
                "address": target,
                "rows": [],
                "error": message,
                "detail": message,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "ip_blacklist",
                "event": "finished",
                "address": target,
                "ok": False,
                "error": message,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        audit_lookup(
            "ip_blacklist",
            client=client,
            target=target,
            outcome="refused",
            reason=message,
        )


__all__ = [
    "BgpInfoRunner",
    "DnsLookupRunner",
    "DomainWhoisRunner",
    "IpBlacklistRunner",
    "IpLookupRunner",
    "MacLookupRunner",
    "MxLookupRunner",
    "PortScanRunner",
    "SntpLookupRunner",
    "WhatIsMyIpRunner",
]
