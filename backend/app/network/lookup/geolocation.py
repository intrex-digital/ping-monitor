"""Offline IP geolocation reader and local/private address classifier (ADR-041).

Private, loopback, link-local, multicast, reserved and unspecified addresses are classified locally
and are never sent to an external provider. When a bundled or configured GeoIP TSV/CSV file is
present, lookups use in-memory binary search with zero extra Python dependencies; when absent, a
readable reason and attribution string are returned without raising.
"""

from __future__ import annotations

import ipaddress
import json
import time
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.network.lookup.validation import (
    AddressScope,
    classify_address,
    clean_text,
    validate_ip_address,
)

GEOIP_ATTRIBUTION = "IP Geolocation by DB-IP (https://db-ip.com, CC BY 4.0)"


class GeoIpRegistryError(Exception):
    """The configured geolocation database could not be parsed."""


@dataclass(frozen=True, slots=True)
class GeoIpRecord:
    """One sorted IP integer range mapped to location/ASN metadata."""

    version: int
    start_int: int
    end_int: int
    country: str | None = None
    region: str | None = None
    city: str | None = None
    asn: str | None = None
    isp: str | None = None


@dataclass(frozen=True, slots=True)
class GeoIpLookup:
    """Result of checking local scope and (for public addresses) the offline GeoIP database."""

    address: str
    scope: AddressScope
    available: bool
    country: str | None = None
    region: str | None = None
    city: str | None = None
    asn: str | None = None
    isp: str | None = None
    attribution: str = GEOIP_ATTRIBUTION
    reason: str | None = None
    duration_ms: float = 0.0


def _read_attribution(path: Path | None) -> str:
    if path is None:
        return GEOIP_ATTRIBUTION
    meta_path = path.with_suffix(".meta.json")
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(meta, dict) and isinstance(meta.get("attribution"), str):
                return clean_text(meta["attribution"], 200)
        except (OSError, json.JSONDecodeError):
            pass
    return GEOIP_ATTRIBUTION


def _parse_range_line(line: str) -> GeoIpRecord | None:
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    if "\t" in text:
        parts = text.split("\t")
        if len(parts) < 3:
            return None
        try:
            start_ip = (
                ipaddress.ip_address(parts[0]) if "." in parts[0] or ":" in parts[0] else None
            )
            if start_ip is not None:
                start_int = int(start_ip)
                end_int = int(ipaddress.ip_address(parts[1]))
                version = start_ip.version
            else:
                start_int = int(parts[0])
                end_int = int(parts[1])
                version = 4 if end_int <= 0xFFFFFFFF else 6
        except ValueError:
            return None
        country = clean_text(parts[2], 80) or None if len(parts) > 2 else None
        region = clean_text(parts[3], 80) or None if len(parts) > 3 else None
        city = clean_text(parts[4], 80) or None if len(parts) > 4 else None
        asn = clean_text(parts[5], 24) or None if len(parts) > 5 else None
        isp = clean_text(parts[6], 120) or None if len(parts) > 6 else None
        return GeoIpRecord(version, start_int, end_int, country, region, city, asn, isp)

    # Fallback: DB-IP CSV line (`ip_start,ip_end,continent,country[,stateprov,city]`)
    csv_parts = [part.strip().strip('"') for part in text.split(",")]
    if len(csv_parts) < 4:
        return None
    try:
        start_ip = ipaddress.ip_address(csv_parts[0])
        end_ip = ipaddress.ip_address(csv_parts[1])
    except ValueError:
        return None
    if start_ip.version != end_ip.version:
        return None
    country = clean_text(csv_parts[3], 80) or None
    region = clean_text(csv_parts[4], 80) or None if len(csv_parts) > 4 else None
    city = clean_text(csv_parts[5], 80) or None if len(csv_parts) > 5 else None
    return GeoIpRecord(start_ip.version, int(start_ip), int(end_ip), country, region, city)


class GeoIpRegistry:
    """Lazy, dependency-free reader for compact IP range TSV/CSV files."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        records: Sequence[GeoIpRecord] | None = None,
        attribution: str | None = None,
    ) -> None:
        self._path = path
        self._attribution = attribution or _read_attribution(path)
        self._loaded = records is not None
        self._v4_starts: list[int] = []
        self._v4_records: list[GeoIpRecord] = []
        self._v6_starts: list[int] = []
        self._v6_records: list[GeoIpRecord] = []
        if records is not None:
            self._index(records)

    @property
    def attribution(self) -> str:
        return self._attribution

    def _index(self, records: Sequence[GeoIpRecord]) -> None:
        v4 = sorted((r for r in records if r.version == 4), key=lambda r: r.start_int)
        v6 = sorted((r for r in records if r.version == 6), key=lambda r: r.start_int)
        self._v4_records = v4
        self._v4_starts = [r.start_int for r in v4]
        self._v6_records = v6
        self._v6_starts = [r.start_int for r in v6]
        self._loaded = True

    def _ensure_loaded(self) -> str | None:
        if self._loaded:
            return None
        if self._path is None:
            return "no geolocation database is configured"
        if not self._path.is_file():
            return "the configured geolocation database was not found"
        try:
            text = self._path.read_text(encoding="utf-8")
        except OSError:
            return "the geolocation database could not be read"

        parsed: list[GeoIpRecord] = []
        for line in text.splitlines():
            record = _parse_range_line(line)
            if record is not None:
                parsed.append(record)
        self._index(parsed)
        return None

    def lookup(self, address: str) -> GeoIpLookup:
        """Classify `address` locally, and resolve public addresses from the offline DB."""
        started = time.monotonic()
        normalised = validate_ip_address(address)
        ip_obj = ipaddress.ip_address(normalised)
        scope = classify_address(ip_obj)
        if scope != "public":
            return GeoIpLookup(
                address=normalised,
                scope=scope,
                available=True,
                attribution=self._attribution,
                reason=f"Classified locally as {scope}; not sent to external providers",
                duration_ms=round((time.monotonic() - started) * 1000, 2),
            )

        unavailable_reason = self._ensure_loaded()
        if unavailable_reason is not None:
            return GeoIpLookup(
                address=normalised,
                scope=scope,
                available=False,
                attribution=self._attribution,
                reason=unavailable_reason,
                duration_ms=round((time.monotonic() - started) * 1000, 2),
            )

        ip_int = int(ip_obj)
        starts = self._v4_starts if ip_obj.version == 4 else self._v6_starts
        records = self._v4_records if ip_obj.version == 4 else self._v6_records
        pos = bisect_right(starts, ip_int) - 1
        if pos >= 0:
            candidate = records[pos]
            if candidate.start_int <= ip_int <= candidate.end_int:
                return GeoIpLookup(
                    address=normalised,
                    scope=scope,
                    available=True,
                    country=candidate.country,
                    region=candidate.region,
                    city=candidate.city,
                    asn=candidate.asn,
                    isp=candidate.isp,
                    attribution=self._attribution,
                    duration_ms=round((time.monotonic() - started) * 1000, 2),
                )

        return GeoIpLookup(
            address=normalised,
            scope=scope,
            available=True,
            attribution=self._attribution,
            reason="Address not found in geolocation database",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
        )


__all__ = [
    "GEOIP_ATTRIBUTION",
    "GeoIpLookup",
    "GeoIpRecord",
    "GeoIpRegistry",
    "GeoIpRegistryError",
]
