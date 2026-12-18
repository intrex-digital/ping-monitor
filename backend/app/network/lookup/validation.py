"""Validation and classification for lookup inputs.

Every check runs before a network call. The rules come from `LOOKUP-TOOLS.md` and
`SECURITY.md`: strict addresses and domains, bounded port lists, no shell metacharacters,
and a local classification so private addresses are never handed to an external provider.
"""

from __future__ import annotations

import ipaddress
import re
import string
from typing import Literal

MAX_DOMAIN_LENGTH = 253
MAX_LABEL_LENGTH = 63
MAX_MAC_LENGTH = 17
MAX_ASN_TEXT_LENGTH = 10
MAX_ASN = 4294967295
MAX_PORT_COUNT = 100
MAX_PORTS_TEXT_LENGTH = 600
MAX_QUERY_LENGTH = 200
_MAX_IP_TEXT_LENGTH = 45

#: Small operator-facing lists. TASK-086 uses them for the Port Scanner; they live here so the
#: limits and preset names stay in one place.
PORT_PRESETS: dict[str, tuple[int, ...]] = {
    "common": (
        21,
        22,
        23,
        25,
        53,
        67,
        68,
        80,
        110,
        135,
        139,
        143,
        161,
        389,
        443,
        445,
        465,
        514,
        587,
        636,
        993,
        995,
        1433,
        1521,
        2049,
        3306,
        3389,
        5432,
        5900,
        8080,
        8443,
        9200,
        11211,
        27017,
    ),
    "web": (80, 443, 8080, 8443, 3000, 5000, 8000, 8008, 8888),
    "mail": (25, 110, 143, 465, 587, 993, 995),
}

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)
_HEX = frozenset(string.hexdigits)

AddressScope = Literal[
    "loopback", "private", "link_local", "multicast", "reserved", "unspecified", "public"
]
LOCAL_SCOPES = frozenset({"loopback", "private", "link_local", "unspecified"})


class InvalidLookupInputError(ValueError):
    """Input refused before any network call. Routes map this to `422`."""


def clean_text(value: str, max_chars: int | None = None) -> str:
    """Replace control characters and optionally truncate untrusted text for display or logging."""
    cleaned = "".join(
        character if character.isprintable() or character in "\n\t" else " " for character in value
    )
    return cleaned if max_chars is None else cleaned[:max_chars]


def validate_ip_address(value: str) -> str:
    """Return a normalised IP address, or raise `InvalidLookupInputError`."""
    candidate = value.strip()
    if not candidate or len(candidate) > 45:
        raise InvalidLookupInputError("Enter a valid IP address")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError as error:
        raise InvalidLookupInputError("Enter a valid IP address") from error


def validate_ip(value: str) -> str:
    """Return a normalised IP address, or raise `InvalidLookupInputError`.

    Accepts IPv4 or IPv6.  Strips whitespace and trusts only the standard library.
    """
    candidate = value.strip()
    if not candidate or len(candidate) > _MAX_IP_TEXT_LENGTH:
        raise InvalidLookupInputError("Enter a valid IP address")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError as error:
        raise InvalidLookupInputError("Enter a valid IP address") from error


def validate_domain(value: str) -> str:
    """Return the punycode, lower-case form of a hostname, or raise `InvalidLookupInputError`.

    A bare IP is not a domain: callers that accept both validate the IP first.
    """
    candidate = value.strip().rstrip(".")
    if not candidate or len(candidate) > MAX_DOMAIN_LENGTH:
        raise InvalidLookupInputError("Enter a valid domain name")
    if any(character.isspace() for character in candidate):
        raise InvalidLookupInputError("Enter a valid domain name")
    if any(character in candidate for character in ("@", "/", "\\", ":", "?", "#", "*")):
        raise InvalidLookupInputError("Enter a domain name, not a URL")
    try:
        ascii_form = candidate.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise InvalidLookupInputError("Enter a valid domain name") from error
    if len(ascii_form) > MAX_DOMAIN_LENGTH:
        raise InvalidLookupInputError("That domain name is too long")
    labels = ascii_form.split(".")
    if len(labels) < 2 or any(
        not label or len(label) > MAX_LABEL_LENGTH or _LABEL.fullmatch(label) is None
        for label in labels
    ):
        raise InvalidLookupInputError("Enter a valid domain name")
    return ascii_form.lower()


def validate_mac(value: str) -> str:
    """Normalise a MAC address to lower-case colon-separated octets."""
    candidate = value.strip().lower()
    if not candidate or len(candidate) > MAX_MAC_LENGTH:
        raise InvalidLookupInputError("Enter a valid MAC address")
    if ":" in candidate or "-" in candidate:
        parts = candidate.replace("-", ":").split(":")
        if len(parts) != 6 or any(
            len(part) != 2 or any(character not in _HEX for character in part) for part in parts
        ):
            raise InvalidLookupInputError("Enter a valid MAC address")
    else:
        if len(candidate) != 12 or any(character not in _HEX for character in candidate):
            raise InvalidLookupInputError("Enter a valid MAC address")
        parts = [candidate[index : index + 2] for index in range(0, 12, 2)]
    return ":".join(parts)


def validate_asn(value: str) -> int:
    """Return an AS number normalised to an integer, or raise `InvalidLookupInputError`.

    Accepts plain numbers like ``"15169"``, hex prefixed with ``"AS"`` like ``"AS15169"``,
    or zero-padded values.  Values must be in the range 1 - 4294967295.
    """
    candidate = value.strip()
    if not candidate:
        raise InvalidLookupInputError("AS number is empty")
    # strip optional "AS" or "as" prefix
    if candidate.upper().startswith("AS"):
        candidate = candidate[2:]
    try:
        value_int = int(candidate, 0)  # allow decimal, hex (0x), octal (0o)
    except ValueError as error:
        raise InvalidLookupInputError("AS number must be an integer") from error
    lo, hi = 1, 4294967295
    if not (lo <= value_int <= hi):
        raise InvalidLookupInputError(f"AS number must be between {lo} and {hi}")
    return value_int


def classify_address(address: str | ipaddress.IPv4Address | ipaddress.IPv6Address) -> AddressScope:
    """Classify an IP address into its scope category.

    Returns one of: ``loopback``, ``private``, ``link_local``,
    ``multicast``, ``reserved``, ``unspecified``, ``public``.
    Raises ``InvalidLookupInputError`` if the address cannot be parsed.
    """
    if isinstance(address, str):
        try:
            address = ipaddress.ip_address(address)
        except ValueError as error:
            raise InvalidLookupInputError(f"Invalid IP address: {address}") from error
    # loopback
    if address.is_loopback:
        return "loopback"
    # unspecified
    if address.is_unspecified:
        return "unspecified"
    # link-local (IPv4 169.254.0.0/16, IPv6 fe8::/10)
    if address.is_link_local:
        return "link_local"
    # multicast
    if address.is_multicast:
        return "multicast"
    # reserved (IPv6)
    if address.is_reserved:
        return "reserved"
    # private (IPv4 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16; IPv6 fc0::/7)
    if address.is_private:
        return "private"
    # everything else is public
    return "public"


def is_local_scope(scope: AddressScope) -> bool:
    """Return ``True`` when the scope is local (not public/external)."""
    return scope in LOCAL_SCOPES


def validate_ports(
    value: str | list[int] | tuple[int, ...] | None = None, /, *, preset: str | None = None
) -> tuple[int, ...]:
    """Validate and normalise a port list or preset.

    Returns a sorted, deduplicated tuple of port numbers.
    Accepts:
      - a preset name (``"common"``, ``"web"``, ``"mail"``) — ``value`` is omitted
      - a comma-separated string of port numbers
      - a list or tuple of port numbers
    Raises ``InvalidLookupInputError`` for invalid input.
    """
    # ---- preset only -------------------------------------------------------
    if preset is not None and value is None:
        if preset not in PORT_PRESETS:
            raise InvalidLookupInputError(f"Unknown port preset: {preset!r}")
        preset_ports = PORT_PRESETS[preset]
        if len(preset_ports) > MAX_PORT_COUNT:
            raise InvalidLookupInputError(
                f"Preset has too many ports ({len(preset_ports)} > {MAX_PORT_COUNT})"
            )
        return tuple(sorted(preset_ports))

    # ---- normalise to a sorted tuple ----------------------------------
    if value is None:
        raise InvalidLookupInputError("Port list is required when no preset is given")

    raw_ports: list[int] | tuple[int, ...]
    if isinstance(value, (list, tuple)):
        raw_ports = value
    elif isinstance(value, str):
        trimmed = value.strip()
        if not trimmed:
            raise InvalidLookupInputError("Port list is empty")
        if trimmed.lower() in PORT_PRESETS:
            return tuple(sorted(PORT_PRESETS[trimmed.lower()]))
        try:
            raw_ports = [int(part.strip()) for part in trimmed.split(",")]
        except ValueError as error:
            raise InvalidLookupInputError("Port numbers must be integers") from error
    else:
        raise InvalidLookupInputError("Port list must be a string, list, or tuple")

    # validate each port
    for p in raw_ports:
        if not isinstance(p, int):
            raise InvalidLookupInputError("Port numbers must be integers")
        if p < 1 or p > 65535:
            raise InvalidLookupInputError(f"Port {p} is out of range 1-65535")

    # deduplicate and sort
    unique_ports = tuple(sorted(set(raw_ports)))

    if len(unique_ports) > MAX_PORT_COUNT:
        raise InvalidLookupInputError(f"Too many ports ({len(unique_ports)} > {MAX_PORT_COUNT})")

    return unique_ports


def validate_scan_target(value: str) -> str:
    """Validate and normalise a scan target IP or hostname.

    Accepts a strict IP address (IPv4 or IPv6) or a domain-like string.
    Returns the normalised form, or raises ``InvalidLookupInputError``.
    """
    candidate = value.strip()
    if not candidate:
        raise InvalidLookupInputError("Scan target is empty")
    # Try IP first
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        pass
    # Try domain normalisation
    try:
        return validate_domain(candidate)
    except InvalidLookupInputError as error:
        raise InvalidLookupInputError(f"Invalid scan target: {candidate!r}") from error


def validate_ip_or_domain(value: str) -> tuple[str, bool]:
    """Validate either a strict IP address or a domain name.

    Returns ``(normalised_value, is_ip)``.
    """
    candidate = value.strip()
    if not candidate:
        raise InvalidLookupInputError("Enter an IP address or domain name")
    try:
        return validate_ip_address(candidate), True
    except InvalidLookupInputError:
        pass
    try:
        return validate_domain(candidate), False
    except InvalidLookupInputError as error:
        raise InvalidLookupInputError("Enter a valid IP address or domain name") from error


__all__ = [
    "LOCAL_SCOPES",
    "MAX_PORT_COUNT",
    "MAX_QUERY_LENGTH",
    "PORT_PRESETS",
    "AddressScope",
    "InvalidLookupInputError",
    "classify_address",
    "clean_text",
    "is_local_scope",
    "validate_asn",
    "validate_domain",
    "validate_ip",
    "validate_ip_address",
    "validate_ip_or_domain",
    "validate_mac",
    "validate_ports",
    "validate_scan_target",
]
