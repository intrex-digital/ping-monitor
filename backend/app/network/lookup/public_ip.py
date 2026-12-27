"""Public egress address checks using ipify's family-specific endpoints."""

from __future__ import annotations

import ipaddress
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from app.network.lookup.client import DEFAULT_TIMEOUT_S, TextResponse, fetch_http
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import InvalidLookupInputError, validate_ip_address

PUBLIC_IP_ENDPOINTS: Mapping[str, str] = {
    "IPv4": "https://api.ipify.org",
    "IPv6": "https://api6.ipify.org",
}
PUBLIC_IP_SOURCE = "ipify"
PUBLIC_IP_MAX_BYTES = 64


class PublicIpFetcher(Protocol):
    def __call__(
        self,
        endpoint: str,
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        max_bytes: int = PUBLIC_IP_MAX_BYTES,
    ) -> TextResponse: ...


@dataclass(frozen=True, slots=True)
class PublicIpObservation:
    """One address-family result from the server's public egress path."""

    family: str
    address: str | None
    status: str
    source: str = PUBLIC_IP_SOURCE
    duration_ms: float = 0.0
    error: str | None = None


def query_public_ip(
    family: str,
    *,
    fetch: PublicIpFetcher = fetch_http,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> PublicIpObservation:
    """Fetch and validate the server's public address for one IP family."""
    endpoint = PUBLIC_IP_ENDPOINTS.get(family)
    if endpoint is None:
        raise ValueError("family must be IPv4 or IPv6")

    started = time.monotonic()
    try:
        response = fetch(endpoint, timeout=timeout, max_bytes=PUBLIC_IP_MAX_BYTES)
        raw_address = response.body.decode("ascii", "strict").strip()
        address = validate_ip_address(raw_address)
    except (LookupResponseError, LookupTransportError, UnicodeDecodeError) as error:
        return PublicIpObservation(
            family=family,
            address=None,
            status="unavailable",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            error=str(error),
        )
    except InvalidLookupInputError:
        return PublicIpObservation(
            family=family,
            address=None,
            status="unavailable",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            error=f"ipify returned an invalid {family} address",
        )

    parsed = ipaddress.ip_address(address)
    expected_version = 4 if family == "IPv4" else 6
    if parsed.version != expected_version:
        return PublicIpObservation(
            family=family,
            address=None,
            status="unavailable",
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            error=f"ipify returned an address that is not {family}",
        )

    return PublicIpObservation(
        family=family,
        address=address,
        status="available",
        duration_ms=round((time.monotonic() - started) * 1000, 2),
    )


__all__ = [
    "PUBLIC_IP_ENDPOINTS",
    "PUBLIC_IP_SOURCE",
    "PublicIpFetcher",
    "PublicIpObservation",
    "query_public_ip",
]
