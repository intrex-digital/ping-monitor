"""Parsing of the addresses the network layer accepts."""

import ipaddress


def parse_ipv4(address: str) -> ipaddress.IPv4Address:
    """Return `address` as an IPv4 address.

    Version 1 supports IPv4 only, so anything else is rejected instead of being guessed at. The
    message is written for a person reading it in the interface.
    """
    try:
        return ipaddress.IPv4Address(address.strip())
    except ValueError as exc:
        raise ValueError(f"{address!r} is not a valid IPv4 address") from exc
