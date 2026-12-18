"""RDAP discovery and query client with bounded port-43 WHOIS fallback (ADR-040).

Uses IANA bootstrap JSON (`dns`, `ipv4`, `ipv6`, `asn`) cached in memory for up to a day, with a
built-in snapshot fallback when IANA cannot be reached. Every HTTP response and port-43 reply is
bounded, redirects are re-validated, and redacted registrant fields are explicitly labelled.
"""

from __future__ import annotations

import ipaddress
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.network.lookup.cache import TtlCache
from app.network.lookup.client import (
    MAX_RESPONSE_BYTES,
    TextResponse,
    fetch_http,
    whois_query,
)
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import (
    clean_text,
    validate_asn,
    validate_domain,
    validate_ip_address,
)

IANA_BOOTSTRAP_URLS: dict[str, str] = {
    "dns": "https://data.iana.org/rdap/dns.json",
    "ipv4": "https://data.iana.org/rdap/ipv4.json",
    "ipv6": "https://data.iana.org/rdap/ipv6.json",
    "asn": "https://data.iana.org/rdap/asn.json",
}
SNAPSHOT_DATE = "2026-12-02"
BOOTSTRAP_TTL_S = 86400
BOOTSTRAP_MAX_BYTES = 512 * 1024
DEFAULT_RDAP_TTL_S = 3600

#: Bundled fallback RDAP endpoints for common TLDs when IANA dns.json is unreachable.
_SNAPSHOT_DNS_RDAP: dict[str, str] = {
    "com": "https://rdap.verisign.com/com/v1/",
    "net": "https://rdap.verisign.com/net/v1/",
    "org": "https://rdap.publicinterestregistry.org/rdap/",
    "info": "https://rdap.identitydigital.services/rdap/",
    "biz": "https://rdap.nic.biz/",
    "io": "https://rdap.identitydigital.services/rdap/",
    "dev": "https://pubapi.registry.google/rdap/",
    "app": "https://pubapi.registry.google/rdap/",
    "uk": "https://rdap.nominet.uk/uk/",
    "co": "https://rdap.nic.co/",
    "xyz": "https://rdap.centralnic.com/xyz/",
    "edu": "https://rdap.educause.edu/",
    "gov": "https://rdap.nic.gov/",
    "au": "https://rdap.audns.net.au/",
    "ca": "https://rdap.ca.fury.ca/rdap/",
    "nl": "https://rdap.sidn.nl/",
    "fr": "https://rdap.nic.fr/",
}

#: Port-43 WHOIS servers for TLDs without RDAP or when RDAP fails.
_SNAPSHOT_TLD_WHOIS: dict[str, str] = {
    "com": "whois.verisign-grs.com",
    "net": "whois.verisign-grs.com",
    "org": "whois.pir.org",
    "info": "whois.afilias.net",
    "biz": "whois.nic.biz",
    "io": "whois.nic.io",
    "co": "whois.nic.co",
    "uk": "whois.nic.uk",
    "de": "whois.denic.de",
    "fr": "whois.nic.fr",
    "au": "whois.auda.org.au",
    "ca": "whois.cira.ca",
    "nl": "whois.domain-registry.nl",
    "dev": "whois.nic.google",
    "app": "whois.nic.google",
    "xyz": "whois.nic.xyz",
    "edu": "whois.educause.edu",
    "gov": "whois.dotgov.gov",
}

#: RIR RDAP base URLs keyed by RIR name.
_RIR_RDAP_URLS: dict[str, str] = {
    "arin": "https://rdap.arin.net/registry/",
    "ripe": "https://rdap.db.ripe.net/",
    "apnic": "https://rdap.apnic.net/",
    "lacnic": "https://rdap.lacnic.net/rdap/",
    "afrinic": "https://rdap.afrinic.net/rdap/",
}

_RIR_WHOIS_SERVERS: dict[str, str] = {
    "arin": "whois.arin.net",
    "ripe": "whois.ripe.net",
    "apnic": "whois.apnic.net",
    "lacnic": "whois.lacnic.net",
    "afrinic": "whois.afrinic.net",
}

_REDACT_MARKERS = (
    "redacted",
    "not disclosed",
    "data protected",
    "statutory masking",
    "gdpr masked",
)

HttpFetcher = Callable[..., TextResponse]
WhoisFetcher = Callable[..., TextResponse]


@dataclass(frozen=True, slots=True)
class BootstrapEntry:
    """Resolved RDAP service base URL plus whether IANA was live or cached/snapshot."""

    base_url: str | None
    bootstrap_status: str


@dataclass(frozen=True, slots=True)
class RdapIpResult:
    """Structured IP registration result from RDAP or port-43 WHOIS."""

    address: str
    handle: str | None = None
    name: str | None = None
    country: str | None = None
    cidr: str | None = None
    org: str | None = None
    asn: str | None = None
    status: tuple[str, ...] = ()
    registration_date: str | None = None
    changed_date: str | None = None
    abuse_contact: str | None = None
    source: str = "rdap"
    bootstrap: str = f"cached, {SNAPSHOT_DATE}"
    cached: bool = False
    duration_ms: float = 0.0
    error: str | None = None


@dataclass(frozen=True, slots=True)
class DomainWhoisResult:
    """Structured domain registration result from RDAP or port-43 WHOIS."""

    domain: str
    registrar: str | None = None
    creation_date: str | None = None
    expiration_date: str | None = None
    updated_date: str | None = None
    name_servers: tuple[str, ...] = ()
    status: tuple[str, ...] = ()
    abuse_contact: str | None = None
    registrant: str | None = None
    source: str = "rdap"
    bootstrap: str = f"cached, {SNAPSHOT_DATE}"
    cached: bool = False
    duration_ms: float = 0.0
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AsnRdapResult:
    """Structured ASN registration result from RDAP or port-43 WHOIS."""

    asn: int
    handle: str | None = None
    name: str | None = None
    description: str | None = None
    country: str | None = None
    holders: tuple[str, ...] = ()
    status: tuple[str, ...] = ()
    registration_date: str | None = None
    changed_date: str | None = None
    abuse_contact: str | None = None
    source: str = "rdap"
    bootstrap: str = f"cached, {SNAPSHOT_DATE}"
    cached: bool = False
    duration_ms: float = 0.0
    error: str | None = None


def _join_rdap(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def _parse_iana_services(payload: dict[str, Any]) -> list[tuple[list[str], list[str]]]:
    services = payload.get("services")
    if not isinstance(services, list):
        raise LookupResponseError("IANA bootstrap missing services list")
    parsed: list[tuple[list[str], list[str]]] = []
    for entry in services:
        if not isinstance(entry, list) or len(entry) != 2:
            continue
        keys, urls = entry
        if isinstance(keys, list) and isinstance(urls, list):
            str_keys = [str(item) for item in keys if isinstance(item, str)]
            str_urls = [str(item) for item in urls if isinstance(item, str)]
            if str_keys and str_urls:
                parsed.append((str_keys, str_urls))
    return parsed


def _preferred_url(urls: list[str]) -> str | None:
    https = [url for url in urls if url.startswith("https://")]
    if https:
        return https[0]
    http = [url for url in urls if url.startswith("http://")]
    return http[0] if http else None


def _load_bootstrap(
    kind: str,
    *,
    fetch: HttpFetcher,
    cache: TtlCache[object],
) -> tuple[dict[str, Any] | None, str]:
    cache_key = f"iana_bootstrap:{kind}"
    cached = cache.get(cache_key)
    if isinstance(cached, dict):
        return cached, f"live, {cached.get('publication', SNAPSHOT_DATE)}"

    url = IANA_BOOTSTRAP_URLS[kind]
    try:
        response = fetch(url, max_bytes=BOOTSTRAP_MAX_BYTES)
        data = json.loads(response.body.decode("utf-8", "strict"))
    except (
        LookupTransportError,
        LookupResponseError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ):
        return None, f"cached, {SNAPSHOT_DATE}"

    if not isinstance(data, dict) or "services" not in data:
        return None, f"cached, {SNAPSHOT_DATE}"

    cache.set(cache_key, data, BOOTSTRAP_TTL_S)
    publication = clean_text(str(data.get("publication", SNAPSHOT_DATE)), 32)
    return data, f"live, {publication}"


def discover_domain_rdap(
    domain: str,
    *,
    fetch: HttpFetcher = fetch_http,
    cache: TtlCache[object] | None = None,
) -> BootstrapEntry:
    """Find the RDAP base URL for a domain's TLD from IANA dns.json or the bundled snapshot."""
    tld = validate_domain(domain).rsplit(".", 1)[-1].lower()
    active_cache = cache if cache is not None else TtlCache[object]()
    payload, status = _load_bootstrap("dns", fetch=fetch, cache=active_cache)
    if payload is not None:
        try:
            for keys, urls in _parse_iana_services(payload):
                if any(item.lower() == tld for item in keys):
                    chosen = _preferred_url(urls)
                    if chosen is not None:
                        return BootstrapEntry(chosen, status)
        except LookupResponseError:
            pass
    return BootstrapEntry(_SNAPSHOT_DNS_RDAP.get(tld), f"cached, {SNAPSHOT_DATE}")


def discover_ip_rdap(
    address: str,
    *,
    fetch: HttpFetcher = fetch_http,
    cache: TtlCache[object] | None = None,
) -> BootstrapEntry:
    """Find the RDAP base URL for an IPv4 or IPv6 address."""
    parsed_ip = ipaddress.ip_address(validate_ip_address(address))
    kind = "ipv4" if parsed_ip.version == 4 else "ipv6"
    active_cache = cache if cache is not None else TtlCache[object]()
    payload, status = _load_bootstrap(kind, fetch=fetch, cache=active_cache)
    if payload is not None:
        try:
            best_prefix = -1
            best_url: str | None = None
            for keys, urls in _parse_iana_services(payload):
                for cidr in keys:
                    try:
                        net = ipaddress.ip_network(cidr, strict=False)
                    except ValueError:
                        continue
                    if parsed_ip in net and net.prefixlen > best_prefix:
                        chosen = _preferred_url(urls)
                        if chosen is not None:
                            best_prefix = net.prefixlen
                            best_url = chosen
            if best_url is not None:
                return BootstrapEntry(best_url, status)
        except LookupResponseError:
            pass
    return BootstrapEntry(_RIR_RDAP_URLS["arin"], f"cached, {SNAPSHOT_DATE}")


def discover_asn_rdap(
    asn: int,
    *,
    fetch: HttpFetcher = fetch_http,
    cache: TtlCache[object] | None = None,
) -> BootstrapEntry:
    """Find the RDAP base URL for an AS number."""
    active_cache = cache if cache is not None else TtlCache[object]()
    payload, status = _load_bootstrap("asn", fetch=fetch, cache=active_cache)
    if payload is not None:
        try:
            for keys, urls in _parse_iana_services(payload):
                for span in keys:
                    if "-" in span:
                        low_s, high_s = span.split("-", 1)
                        if (
                            low_s.isdigit()
                            and high_s.isdigit()
                            and int(low_s) <= asn <= int(high_s)
                        ):
                            chosen = _preferred_url(urls)
                            if chosen is not None:
                                return BootstrapEntry(chosen, status)
                    elif span.isdigit() and int(span) == asn:
                        chosen = _preferred_url(urls)
                        if chosen is not None:
                            return BootstrapEntry(chosen, status)
        except LookupResponseError:
            pass
    return BootstrapEntry(_RIR_RDAP_URLS["arin"], f"cached, {SNAPSHOT_DATE}")


def _vcard_text(vcard: object, prop_name: str) -> str | None:
    if not isinstance(vcard, list) or len(vcard) < 2 or not isinstance(vcard[1], list):
        return None
    for item in vcard[1]:
        if (
            isinstance(item, list)
            and len(item) >= 4
            and str(item[0]).lower() == prop_name
            and item[3] is not None
        ):
            if isinstance(item[3], list):
                joined = ", ".join(str(part) for part in item[3] if part)
                return clean_text(joined, 160) if joined else None
            text = clean_text(str(item[3]), 160).strip()
            return text or None
    return None


def _is_redacted_text(value: str | None) -> bool:
    if not value:
        return False
    lowered = value.lower()
    return any(marker in lowered for marker in _REDACT_MARKERS)


def _extract_entities(
    entities: object,
) -> tuple[str | None, str | None, str | None, tuple[str, ...]]:
    """Return `(registrar, registrant, abuse_contact, holders)` from RDAP `entities`."""
    if not isinstance(entities, list):
        return None, None, None, ()

    registrar: str | None = None
    registrant: str | None = None
    abuse_contact: str | None = None
    holders: list[str] = []

    def walk(items: list[Any]) -> None:
        nonlocal registrar, registrant, abuse_contact
        for entity in items:
            if not isinstance(entity, dict):
                continue
            roles = [str(role).lower() for role in entity.get("roles", []) if isinstance(role, str)]
            vcard = entity.get("vcardArray")
            fn = _vcard_text(vcard, "fn")
            org = _vcard_text(vcard, "org")
            email = _vcard_text(vcard, "email")
            display = fn or org or clean_text(str(entity.get("handle", "")), 120) or None

            remarks_text = " ".join(
                f"{r.get('title', '')} {' '.join(map(str, r.get('description', [])))}"
                for r in entity.get("remarks", [])
                if isinstance(r, dict)
            )
            redacted = (
                _is_redacted_text(fn) or _is_redacted_text(org) or _is_redacted_text(remarks_text)
            )

            if "registrar" in roles and registrar is None and display:
                registrar = display
            if "registrant" in roles:
                if redacted:
                    registrant = "redacted"
                elif registrant is None:
                    registrant = display or "redacted"
            if "abuse" in roles and abuse_contact is None:
                abuse_contact = email or display
            if (
                any(role in roles for role in ("registrant", "administrative", "technical", "noc"))
                and display
                and not _is_redacted_text(display)
                and display not in holders
            ):
                holders.append(display)
            if not roles and display and not _is_redacted_text(display) and display not in holders:
                holders.append(display)

            nested = entity.get("entities")
            if isinstance(nested, list):
                walk(nested)

    walk(entities)
    return registrar, registrant, abuse_contact, tuple(holders[:6])


def _extract_events(events: object) -> dict[str, str]:
    extracted: dict[str, str] = {}
    if not isinstance(events, list):
        return extracted
    for item in events:
        if not isinstance(item, dict):
            continue
        action = str(item.get("eventAction", "")).lower().strip()
        date_text = item.get("eventDate")
        if action and isinstance(date_text, str) and date_text.strip():
            extracted[action] = clean_text(date_text.strip(), 40)
    return extracted


def _extract_cidr(payload: dict[str, Any]) -> str | None:
    cidr0 = payload.get("cidr0_cidrs")
    if isinstance(cidr0, list) and cidr0:
        first = cidr0[0]
        if isinstance(first, dict):
            prefix = first.get("v4prefix") or first.get("v6prefix")
            length = first.get("length")
            if prefix is not None and length is not None:
                return clean_text(f"{prefix}/{length}", 64)
    start = payload.get("startAddress")
    end = payload.get("endAddress")
    if isinstance(start, str) and isinstance(end, str):
        return clean_text(f"{start} - {end}", 96)
    return None


def _has_rdap_redaction(payload: dict[str, Any]) -> bool:
    if isinstance(payload.get("redacted"), list) and payload["redacted"]:
        return True
    remarks = payload.get("remarks")
    if isinstance(remarks, list):
        for remark in remarks:
            if isinstance(remark, dict):
                text = (
                    f"{remark.get('title', '')} {' '.join(map(str, remark.get('description', [])))}"
                )
                if _is_redacted_text(text):
                    return True
    return False


def _extract_asn_from_payload(payload: dict[str, Any]) -> str | None:
    for key in ("arin_originas0_originautnums", "originAS", "asn"):
        value = payload.get(key)
        if isinstance(value, list) and value:
            return clean_text(f"AS{str(value[0]).lstrip('ASas')}", 20)
        if isinstance(value, (int, str)) and str(value).strip():
            return clean_text(f"AS{str(value).strip().lstrip('ASas')}", 20)
    return None


def _fetch_rdap_json(url: str, *, fetch: HttpFetcher) -> dict[str, Any]:
    response = fetch(url, max_bytes=MAX_RESPONSE_BYTES)
    if response.status_code == 404:
        raise LookupResponseError("RDAP record not found")
    try:
        parsed = json.loads(response.body.decode("utf-8", "strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LookupResponseError("RDAP reply was not valid JSON") from error
    if not isinstance(parsed, dict):
        raise LookupResponseError("RDAP reply was not an object")
    return parsed


def _whois_with_referral(
    server: str,
    query: str,
    *,
    whois_fetch: WhoisFetcher,
) -> str:
    reply = whois_fetch(server, query)
    text = reply.text()
    refer_match = re.search(
        r"(?im)^(?:refer|Registrar WHOIS Server|whois):\s*([a-z0-9.-]+)\s*$",
        text,
    )
    if refer_match is not None:
        referred = refer_match.group(1).strip().lower()
        if referred and referred != server.lower() and "." in referred:
            try:
                return whois_fetch(referred, query).text()
            except (LookupTransportError, LookupResponseError):
                return text
    return text


def _parse_whois_fields(text: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    for line in text.splitlines():
        if ":" not in line or line.lstrip().startswith(("%", "#")):
            continue
        key, val = line.split(":", 1)
        k = key.strip().lower()
        v = clean_text(val.strip(), 200)
        if k and v:
            fields.setdefault(k, []).append(v)
    return fields


def _first_field(fields: dict[str, list[str]], *keys: str) -> str | None:
    for key in keys:
        values = fields.get(key)
        if values:
            return values[0]
    return None


def _parse_whois_domain(
    domain: str, text: str, *, bootstrap: str, duration_ms: float
) -> DomainWhoisResult:
    fields = _parse_whois_fields(text)
    registrar = _first_field(fields, "registrar", "registrar name")
    created = _first_field(fields, "creation date", "created", "created on", "registered on")
    expires = _first_field(
        fields,
        "registry expiry date",
        "registrar registration expiration date",
        "expiry date",
        "expires",
        "paid-till",
    )
    updated = _first_field(fields, "updated date", "last updated", "changed")
    abuse = _first_field(fields, "registrar abuse contact email", "abuse-mailbox", "abuse email")
    registrant_raw = _first_field(
        fields, "registrant organization", "registrant name", "registrant"
    )
    if _is_redacted_text(registrant_raw) or "redacted for privacy" in text.lower():
        registrant: str | None = "redacted"
    else:
        registrant = registrant_raw

    ns_raw = fields.get("name server", []) + fields.get("nserver", [])
    name_servers = tuple(
        dict.fromkeys(
            clean_text(item.split()[0].rstrip(".").lower(), 120) for item in ns_raw if item
        )
    )[:10]
    statuses = tuple(
        dict.fromkeys(
            clean_text(item.split()[0], 80)
            for item in fields.get("domain status", []) + fields.get("status", [])
            if item
        )
    )[:10]

    return DomainWhoisResult(
        domain=domain,
        registrar=registrar,
        creation_date=created,
        expiration_date=expires,
        updated_date=updated,
        name_servers=name_servers,
        status=statuses,
        abuse_contact=abuse,
        registrant=registrant,
        source="whois43",
        bootstrap=bootstrap,
        duration_ms=duration_ms,
    )


def lookup_ip_rdap(
    address: str,
    *,
    fetch: HttpFetcher = fetch_http,
    whois_fetch: WhoisFetcher = whois_query,
    cache: TtlCache[object] | None = None,
    allow_rdap: bool = True,
    allow_whois43: bool = True,
    max_ttl: int = DEFAULT_RDAP_TTL_S,
) -> RdapIpResult:
    """Resolve IP registration data via IANA RDAP bootstrap with bounded port-43 fallback."""
    normalised = validate_ip_address(address)
    active_cache = cache if cache is not None else TtlCache[object]()
    cache_key = f"rdap_ip:{normalised}"
    cached = active_cache.get(cache_key)
    if isinstance(cached, RdapIpResult):
        return RdapIpResult(
            address=cached.address,
            handle=cached.handle,
            name=cached.name,
            country=cached.country,
            cidr=cached.cidr,
            org=cached.org,
            asn=cached.asn,
            status=cached.status,
            registration_date=cached.registration_date,
            changed_date=cached.changed_date,
            abuse_contact=cached.abuse_contact,
            source=cached.source,
            bootstrap=cached.bootstrap,
            cached=True,
            duration_ms=0.0,
            error=cached.error,
        )

    started = time.monotonic()
    bootstrap_status = f"cached, {SNAPSHOT_DATE}"
    last_error: str | None = None

    if allow_rdap:
        entry = discover_ip_rdap(normalised, fetch=fetch, cache=active_cache)
        bootstrap_status = entry.bootstrap_status
        if entry.base_url is not None:
            try:
                payload = _fetch_rdap_json(
                    _join_rdap(entry.base_url, f"ip/{normalised}"), fetch=fetch
                )
                _registrar, registrant, abuse, holders = _extract_entities(payload.get("entities"))
                events = _extract_events(payload.get("events"))
                statuses = tuple(
                    clean_text(str(item), 60)
                    for item in payload.get("status", [])
                    if isinstance(item, str)
                )[:8]
                result = RdapIpResult(
                    address=normalised,
                    handle=clean_text(str(payload["handle"]), 80)
                    if payload.get("handle")
                    else None,
                    name=clean_text(str(payload["name"]), 120) if payload.get("name") else None,
                    country=clean_text(str(payload["country"]), 16)
                    if payload.get("country")
                    else None,
                    cidr=_extract_cidr(payload),
                    org=(holders[0] if holders else registrant),
                    asn=_extract_asn_from_payload(payload),
                    status=statuses,
                    registration_date=events.get("registration"),
                    changed_date=events.get("last changed"),
                    abuse_contact=abuse,
                    source="rdap",
                    bootstrap=bootstrap_status,
                    duration_ms=round((time.monotonic() - started) * 1000, 2),
                )
                if max_ttl > 0:
                    active_cache.set(cache_key, result, max_ttl)
                return result
            except (LookupTransportError, LookupResponseError) as error:
                last_error = clean_text(str(error), 200)

    if allow_whois43:
        try:
            text = _whois_with_referral("whois.iana.org", normalised, whois_fetch=whois_fetch)
            fields = _parse_whois_fields(text)
            org = _first_field(fields, "orgname", "org-name", "organization", "descr", "owner")
            country = _first_field(fields, "country")
            cidr = _first_field(fields, "cidr", "inetnum", "netrange")
            name = _first_field(fields, "netname")
            asn = _first_field(fields, "originas", "origin")
            abuse = _first_field(fields, "orgabuseemail", "abuse-mailbox")
            result = RdapIpResult(
                address=normalised,
                handle=_first_field(fields, "nethandle"),
                name=name,
                country=country,
                cidr=cidr,
                org=org,
                asn=asn,
                abuse_contact=abuse,
                source="whois43",
                bootstrap=bootstrap_status,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
            )
            if max_ttl > 0:
                active_cache.set(cache_key, result, max_ttl)
            return result
        except (LookupTransportError, LookupResponseError) as error:
            last_error = clean_text(str(error), 200)

    return RdapIpResult(
        address=normalised,
        source="rdap" if allow_rdap else "whois43",
        bootstrap=bootstrap_status,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=last_error or "Registration data unavailable",
    )


def lookup_domain_rdap(
    domain: str,
    *,
    fetch: HttpFetcher = fetch_http,
    whois_fetch: WhoisFetcher = whois_query,
    cache: TtlCache[object] | None = None,
    allow_rdap: bool = True,
    allow_whois43: bool = True,
    max_ttl: int = DEFAULT_RDAP_TTL_S,
) -> DomainWhoisResult:
    """Resolve domain WHOIS via IANA dns.json RDAP bootstrap with bounded port-43 fallback."""
    normalised = validate_domain(domain)
    active_cache = cache if cache is not None else TtlCache[object]()
    cache_key = f"rdap_domain:{normalised}"
    cached = active_cache.get(cache_key)
    if isinstance(cached, DomainWhoisResult):
        return DomainWhoisResult(
            domain=cached.domain,
            registrar=cached.registrar,
            creation_date=cached.creation_date,
            expiration_date=cached.expiration_date,
            updated_date=cached.updated_date,
            name_servers=cached.name_servers,
            status=cached.status,
            abuse_contact=cached.abuse_contact,
            registrant=cached.registrant,
            source=cached.source,
            bootstrap=cached.bootstrap,
            cached=True,
            duration_ms=0.0,
            error=cached.error,
        )

    started = time.monotonic()
    bootstrap_status = f"cached, {SNAPSHOT_DATE}"
    last_error: str | None = None

    if allow_rdap:
        entry = discover_domain_rdap(normalised, fetch=fetch, cache=active_cache)
        bootstrap_status = entry.bootstrap_status
        if entry.base_url is not None:
            try:
                payload = _fetch_rdap_json(
                    _join_rdap(entry.base_url, f"domain/{normalised}"), fetch=fetch
                )
                registrar, registrant, abuse, _holders = _extract_entities(payload.get("entities"))
                if registrant is None and _has_rdap_redaction(payload):
                    registrant = "redacted"
                events = _extract_events(payload.get("events"))
                ns_items = payload.get("nameservers", [])
                name_servers = tuple(
                    clean_text(str(item.get("ldhName", "")).rstrip(".").lower(), 120)
                    for item in ns_items
                    if isinstance(item, dict) and item.get("ldhName")
                )[:10]
                statuses = tuple(
                    clean_text(str(item), 80)
                    for item in payload.get("status", [])
                    if isinstance(item, str)
                )[:10]
                result = DomainWhoisResult(
                    domain=normalised,
                    registrar=registrar,
                    creation_date=events.get("registration"),
                    expiration_date=events.get("expiration"),
                    updated_date=events.get("last changed")
                    or events.get("last update of rdap database"),
                    name_servers=name_servers,
                    status=statuses,
                    abuse_contact=abuse,
                    registrant=registrant,
                    source="rdap",
                    bootstrap=bootstrap_status,
                    duration_ms=round((time.monotonic() - started) * 1000, 2),
                )
                if max_ttl > 0:
                    active_cache.set(cache_key, result, max_ttl)
                return result
            except (LookupTransportError, LookupResponseError) as error:
                last_error = clean_text(str(error), 200)

    if allow_whois43:
        tld = normalised.rsplit(".", 1)[-1].lower()
        whois_server = _SNAPSHOT_TLD_WHOIS.get(tld, "whois.iana.org")
        try:
            text = _whois_with_referral(whois_server, normalised, whois_fetch=whois_fetch)
            result = _parse_whois_domain(
                normalised,
                text,
                bootstrap=bootstrap_status,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
            )
            if max_ttl > 0:
                active_cache.set(cache_key, result, max_ttl)
            return result
        except (LookupTransportError, LookupResponseError) as error:
            last_error = clean_text(str(error), 200)

    return DomainWhoisResult(
        domain=normalised,
        source="rdap" if allow_rdap else "whois43",
        bootstrap=bootstrap_status,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=last_error or "Domain registration data unavailable",
    )


def lookup_asn_rdap(
    asn_input: str | int,
    *,
    fetch: HttpFetcher = fetch_http,
    whois_fetch: WhoisFetcher = whois_query,
    cache: TtlCache[object] | None = None,
    allow_rdap: bool = True,
    allow_whois43: bool = True,
    max_ttl: int = DEFAULT_RDAP_TTL_S,
) -> AsnRdapResult:
    """Resolve ASN info and registration details from RDAP with port-43 fallback."""
    asn = asn_input if isinstance(asn_input, int) else validate_asn(asn_input)
    if asn < 1 or asn > 4294967295:
        asn = validate_asn(str(asn))

    active_cache = cache if cache is not None else TtlCache[object]()
    cache_key = f"rdap_asn:{asn}"
    cached = active_cache.get(cache_key)
    if isinstance(cached, AsnRdapResult):
        return AsnRdapResult(
            asn=cached.asn,
            handle=cached.handle,
            name=cached.name,
            description=cached.description,
            country=cached.country,
            holders=cached.holders,
            status=cached.status,
            registration_date=cached.registration_date,
            changed_date=cached.changed_date,
            abuse_contact=cached.abuse_contact,
            source=cached.source,
            bootstrap=cached.bootstrap,
            cached=True,
            duration_ms=0.0,
            error=cached.error,
        )

    started = time.monotonic()
    bootstrap_status = f"cached, {SNAPSHOT_DATE}"
    last_error: str | None = None

    if allow_rdap:
        entry = discover_asn_rdap(asn, fetch=fetch, cache=active_cache)
        bootstrap_status = entry.bootstrap_status
        if entry.base_url is not None:
            try:
                payload = _fetch_rdap_json(_join_rdap(entry.base_url, f"autnum/{asn}"), fetch=fetch)
                _registrar, _registrant, abuse, holders = _extract_entities(payload.get("entities"))
                events = _extract_events(payload.get("events"))
                statuses = tuple(
                    clean_text(str(item), 60)
                    for item in payload.get("status", [])
                    if isinstance(item, str)
                )[:8]
                name = clean_text(str(payload["name"]), 120) if payload.get("name") else None
                descr = holders[0] if holders else name
                result = AsnRdapResult(
                    asn=asn,
                    handle=clean_text(str(payload["handle"]), 80)
                    if payload.get("handle")
                    else f"AS{asn}",
                    name=name,
                    description=descr,
                    country=clean_text(str(payload["country"]), 16)
                    if payload.get("country")
                    else None,
                    holders=holders,
                    status=statuses,
                    registration_date=events.get("registration"),
                    changed_date=events.get("last changed"),
                    abuse_contact=abuse,
                    source="rdap",
                    bootstrap=bootstrap_status,
                    duration_ms=round((time.monotonic() - started) * 1000, 2),
                )
                if max_ttl > 0:
                    active_cache.set(cache_key, result, max_ttl)
                return result
            except (LookupTransportError, LookupResponseError) as error:
                last_error = clean_text(str(error), 200)

    if allow_whois43:
        try:
            text = _whois_with_referral("whois.iana.org", f"AS{asn}", whois_fetch=whois_fetch)
            fields = _parse_whois_fields(text)
            name = _first_field(fields, "asname", "as-name", "aut-num")
            descr = _first_field(fields, "orgname", "org-name", "descr", "organization")
            country = _first_field(fields, "country")
            abuse = _first_field(fields, "orgabuseemail", "abuse-mailbox")
            holders = tuple(dict.fromkeys(item for item in (descr, name) if item))
            result = AsnRdapResult(
                asn=asn,
                handle=f"AS{asn}",
                name=name,
                description=descr or name,
                country=country,
                holders=holders,
                abuse_contact=abuse,
                source="whois43",
                bootstrap=bootstrap_status,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
            )
            if max_ttl > 0:
                active_cache.set(cache_key, result, max_ttl)
            return result
        except (LookupTransportError, LookupResponseError) as error:
            last_error = clean_text(str(error), 200)

    return AsnRdapResult(
        asn=asn,
        handle=f"AS{asn}",
        source="rdap" if allow_rdap else "whois43",
        bootstrap=bootstrap_status,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=last_error or "ASN registration data unavailable",
    )


__all__ = [
    "AsnRdapResult",
    "BootstrapEntry",
    "DomainWhoisResult",
    "RdapIpResult",
    "discover_asn_rdap",
    "discover_domain_rdap",
    "discover_ip_rdap",
    "lookup_asn_rdap",
    "lookup_domain_rdap",
    "lookup_ip_rdap",
]
