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
from typing import Any

from app.network.dns import DnsCache, Resolution, Resolver
from app.network.lookup.bgp import (
    BgpInfoResult,
    BgpView,
    query_bgp_info,
    validate_bgp_view,
)
from app.network.lookup.cache import TtlCache
from app.network.lookup.dns_rr import DnsResponseError, MxLookup, query_mx
from app.network.lookup.errors import (
    LookupDisabledError,
    LookupRateLimitError,
    LookupResponseError,
    LookupTransportError,
)
from app.network.lookup.geolocation import GeoIpLookup, GeoIpRegistry
from app.network.lookup.ipinfo import IPINFO_ATTRIBUTION, IpInfoResult, lookup_ipinfo
from app.network.lookup.oui import OuiRegistry, OuiRegistryError, is_locally_administered
from app.network.lookup.rdap import (
    DomainWhoisResult,
    RdapIpResult,
    lookup_domain_rdap,
    lookup_ip_rdap,
)
from app.network.lookup.results import LookupResult, SourceStatus
from app.network.lookup.sntp import SntpLookup, query_sntp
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


QueryMx = Callable[[str, str | None], MxLookup]


class MxLookupRunner:
    """Resolve MX records with a bounded DNS client and a TTL cache."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: QueryMx = query_mx,
        cache: TtlCache[MxLookup] | None = None,
        resolver: str | None = None,
        timeout: float = 3.0,
        max_ttl: int = 3600,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
        self._cache = cache if cache is not None else TtlCache[MxLookup]()
        self._resolver = resolver
        self._timeout = timeout
        self._max_ttl = max_ttl

    def _scope(self) -> str:
        if self._resolver is None:
            return "external"
        try:
            address = classify_address(self._resolver)
        except InvalidLookupInputError:
            return "external"
        return "local" if is_local_scope(address) else "external"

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

        key = f"mx:{target}:{self._resolver or 'system'}"
        cached = self._cache.get(key)
        if cached is not None:
            lookup = cached
            from_cache = True
        else:
            try:
                lookup = await asyncio.to_thread(self._query, target, self._resolver)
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
        detail = (
            lookup.error
            if lookup.error is not None
            else (f"{len(records)} mail exchanger(s)" if records else "No MX records")
        )
        emit(
            {
                "run_id": run_id,
                "tool": "mx_lookup",
                "event": "result",
                "query": target,
                "resolver": lookup.resolver,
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


QuerySntp = Callable[[str], SntpLookup]


class SntpLookupRunner:
    """Query one configured time server, read-only, with policy and limit checks."""

    def __init__(
        self,
        policy: LookupPolicy,
        limiter: LookupRateLimiter,
        *,
        query: QuerySntp = query_sntp,
        server: str | None = None,
        timeout: float = 3.0,
    ) -> None:
        self._policy = policy
        self._limiter = limiter
        self._query = query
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

    async def run(self, run_id: str, client: str, emit: Emit) -> None:
        started = time.monotonic()
        server = self._server or ""
        emit(
            {
                "run_id": run_id,
                "tool": "sntp_lookup",
                "event": "started",
                "address": server,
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

        bgp = await asyncio.to_thread(
            self._query,
            asn,
            view,
            cache=self._cache,
            allow_rdap=rdap_reason is None,
            allow_whois43=whois_reason is None,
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


__all__ = [
    "BgpInfoRunner",
    "DomainWhoisRunner",
    "IpLookupRunner",
    "MacLookupRunner",
    "MxLookupRunner",
    "PortScanRunner",
    "SntpLookupRunner",
]
