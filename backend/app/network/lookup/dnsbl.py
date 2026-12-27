"""Metadata and address transformation for supported IP DNS blocklists."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from app.network.lookup.validation import InvalidLookupInputError, validate_ip_address


@dataclass(frozen=True, slots=True)
class DnsblSource:
    """A DNSBL zone with documented address-family coverage."""

    id: str
    name: str
    zone: str
    documentation_url: str
    supports_ipv4: bool = True
    supports_ipv6: bool = False


DNSBL_SOURCES: tuple[DnsblSource, ...] = (
    DnsblSource(
        id="spamcop",
        name="SpamCop SCBL",
        zone="bl.spamcop.net",
        documentation_url="https://www.spamcop.net/bl.shtml",
    ),
    DnsblSource(
        id="psbl",
        name="Passive Spam Block List (PSBL)",
        zone="psbl.surriel.com",
        documentation_url="https://psbl.org/howto",
    ),
)


def reverse_query_name(address: str, zone: str) -> str:
    """Build a DNSBL query name from a normalized IPv4 or IPv6 address."""
    try:
        parsed = ipaddress.ip_address(validate_ip_address(address))
    except ValueError as error:
        raise InvalidLookupInputError("Enter a valid IP address") from error
    return f"{parsed.reverse_pointer.rstrip('.').lower()}.{zone.lower().rstrip('.')}"


__all__ = ["DNSBL_SOURCES", "DnsblSource", "reverse_query_name"]
