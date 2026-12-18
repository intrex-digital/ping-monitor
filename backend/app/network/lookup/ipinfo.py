"""IPinfo.io Lite and Free plan adapter for IP geolocation and ASN enrichment."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from app.network.lookup.cache import TtlCache
from app.network.lookup.client import DEFAULT_TIMEOUT_S, TextResponse, fetch_http
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import classify_address, clean_text, validate_ip_address

IPINFO_FREE_URL = "https://ipinfo.io/{ip}/json"
IPINFO_LITE_URL = "https://api.ipinfo.io/lite/{ip}"
IPINFO_ATTRIBUTION = "IP data by IPinfo (https://ipinfo.io)"
IPINFO_MAX_BYTES = 16384

_ASN_PREFIX_RE = re.compile(r"^(AS\d+)\s*(.*)$", re.IGNORECASE)


class IpInfoFetcher(Protocol):
    def __call__(
        self,
        endpoint: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = DEFAULT_TIMEOUT_S,
        max_bytes: int = IPINFO_MAX_BYTES,
    ) -> TextResponse: ...


@dataclass(frozen=True, slots=True)
class IpInfoResult:
    """Combined IPinfo Lite (ASN/country/continent) and Free JSON (city/region/coords) result."""

    address: str
    country: str | None = None
    country_code: str | None = None
    continent: str | None = None
    region: str | None = None
    city: str | None = None
    postal: str | None = None
    coordinates: str | None = None
    timezone: str | None = None
    hostname: str | None = None
    anycast: bool | None = None
    asn: str | None = None
    org: str | None = None
    as_domain: str | None = None
    sources: tuple[str, ...] = ()
    cached: bool = False
    duration_ms: float = 0.0
    error: str | None = None


def _clean_field(payload: Mapping[str, Any], key: str, limit: int = 120) -> str | None:
    raw = payload.get(key)
    if not isinstance(raw, str):
        return None
    cleaned = clean_text(raw, limit).strip()
    return cleaned or None


def _parse_org(raw_org: str | None) -> tuple[str | None, str | None]:
    """Split IPinfo `org` (for example `'AS15169 Google LLC'`) into `(asn, org_name)`."""
    if not raw_org:
        return None, None
    match = _ASN_PREFIX_RE.match(raw_org.strip())
    if not match:
        return None, clean_text(raw_org, 160).strip() or None
    asn = match.group(1).upper()
    org = clean_text(match.group(2), 160).strip() or None
    return asn, org


def _fetch_json(
    endpoint: str,
    *,
    headers: Mapping[str, str] | None,
    fetch: IpInfoFetcher,
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        response = fetch(
            endpoint,
            headers=headers,
            timeout=DEFAULT_TIMEOUT_S,
            max_bytes=IPINFO_MAX_BYTES,
        )
        parsed = json.loads(response.body.decode("utf-8", "strict"))
    except (
        LookupTransportError,
        LookupResponseError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as error:
        return None, clean_text(str(error), 160)

    if not isinstance(parsed, dict):
        return None, "IPinfo response was not a JSON object"
    return parsed, None


def lookup_ipinfo(
    address: str,
    *,
    token: str | None = None,
    fetch: IpInfoFetcher = fetch_http,
    cache: TtlCache[object] | None = None,
    max_ttl: int = 3600,
) -> IpInfoResult:
    """Query IPinfo Free JSON and (when a token is configured) IPinfo Lite for a public IP."""
    ip = validate_ip_address(address)
    if classify_address(ip) != "public":
        return IpInfoResult(address=ip, error="Address is not public")

    clean_token = token.strip() if isinstance(token, str) and token.strip() else None
    cache_key = f"ipinfo:{ip}:{'auth' if clean_token else 'anon'}"
    if cache is not None:
        cached = cache.get(cache_key)
        if isinstance(cached, IpInfoResult):
            return IpInfoResult(
                address=cached.address,
                country=cached.country,
                country_code=cached.country_code,
                continent=cached.continent,
                region=cached.region,
                city=cached.city,
                postal=cached.postal,
                coordinates=cached.coordinates,
                timezone=cached.timezone,
                hostname=cached.hostname,
                anycast=cached.anycast,
                asn=cached.asn,
                org=cached.org,
                as_domain=cached.as_domain,
                sources=cached.sources,
                cached=True,
                duration_ms=0.0,
                error=cached.error,
            )

    started = time.monotonic()
    headers = {"Authorization": f"Bearer {clean_token}"} if clean_token else None

    free_data, free_err = _fetch_json(
        IPINFO_FREE_URL.format(ip=ip),
        headers=headers,
        fetch=fetch,
    )
    lite_data: dict[str, Any] | None = None
    lite_err: str | None = None
    if clean_token is not None:
        lite_data, lite_err = _fetch_json(
            IPINFO_LITE_URL.format(ip=ip),
            headers=headers,
            fetch=fetch,
        )

    duration_ms = round((time.monotonic() - started) * 1000, 2)

    active_sources: list[str] = []
    errors: list[str] = []

    free_asn: str | None = None
    free_org: str | None = None
    free_country: str | None = None
    region: str | None = None
    city: str | None = None
    postal: str | None = None
    coordinates: str | None = None
    timezone: str | None = None
    hostname: str | None = None
    anycast: bool | None = None

    if free_data is not None and not free_data.get("bogon"):
        active_sources.append("ipinfo_free")
        free_country = _clean_field(free_data, "country", 16)
        region = _clean_field(free_data, "region", 100)
        city = _clean_field(free_data, "city", 100)
        postal = _clean_field(free_data, "postal", 32)
        coordinates = _clean_field(free_data, "loc", 64)
        timezone = _clean_field(free_data, "timezone", 80)
        hostname = _clean_field(free_data, "hostname", 253)
        raw_anycast = free_data.get("anycast")
        if isinstance(raw_anycast, bool):
            anycast = raw_anycast
        free_asn, free_org = _parse_org(_clean_field(free_data, "org", 180))
    elif free_err:
        errors.append(f"free: {free_err}")

    lite_asn: str | None = None
    lite_org: str | None = None
    lite_as_domain: str | None = None
    lite_country: str | None = None
    lite_country_code: str | None = None
    continent: str | None = None

    if lite_data is not None and not lite_data.get("bogon"):
        active_sources.append("ipinfo_lite")
        raw_asn = _clean_field(lite_data, "asn", 32)
        if raw_asn:
            lite_asn = raw_asn.upper() if raw_asn.upper().startswith("AS") else f"AS{raw_asn}"
        lite_org = _clean_field(lite_data, "as_name", 160)
        lite_as_domain = _clean_field(lite_data, "as_domain", 253)
        lite_country = _clean_field(lite_data, "country", 100)
        lite_country_code = _clean_field(lite_data, "country_code", 16)
        continent_name = _clean_field(lite_data, "continent", 64)
        continent_code = _clean_field(lite_data, "continent_code", 16)
        if continent_name and continent_code:
            continent = f"{continent_name} ({continent_code})"
        else:
            continent = continent_name or continent_code
    elif lite_err:
        errors.append(f"lite: {lite_err}")

    if not active_sources:
        return IpInfoResult(
            address=ip,
            duration_ms=duration_ms,
            error="; ".join(errors) if errors else "IPinfo returned no data",
        )

    result = IpInfoResult(
        address=ip,
        country=lite_country or free_country,
        country_code=lite_country_code or free_country,
        continent=continent,
        region=region,
        city=city,
        postal=postal,
        coordinates=coordinates,
        timezone=timezone,
        hostname=hostname,
        anycast=anycast,
        asn=lite_asn or free_asn,
        org=lite_org or free_org,
        as_domain=lite_as_domain,
        sources=tuple(active_sources),
        duration_ms=duration_ms,
    )
    if cache is not None and max_ttl > 0:
        cache.set(cache_key, result, max_ttl)
    return result


__all__ = [
    "IPINFO_ATTRIBUTION",
    "IPINFO_FREE_URL",
    "IPINFO_LITE_URL",
    "IpInfoFetcher",
    "IpInfoResult",
    "lookup_ipinfo",
]
