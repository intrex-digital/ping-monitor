"""Tests for address parsing and the Windows byte order."""

import ipaddress

import pytest

from app.network.addresses import parse_ipv4
from app.network.icmp import to_ipaddr


@pytest.mark.parametrize("address", ["127.0.0.1", "192.168.1.10", "203.0.113.255"])
def test_parse_ipv4_accepts_an_ipv4_address(address: str) -> None:
    assert parse_ipv4(address) == ipaddress.IPv4Address(address)


def test_parse_ipv4_ignores_surrounding_space() -> None:
    assert parse_ipv4("  10.0.0.1  ") == ipaddress.IPv4Address("10.0.0.1")


@pytest.mark.parametrize(
    "address",
    ["", "   ", "not-an-ip", "::1", "256.0.0.1", "10.0.0", "10.0.0.1/24", "example.com"],
)
def test_parse_ipv4_rejects_anything_else(address: str) -> None:
    with pytest.raises(ValueError, match="is not a valid IPv4 address"):
        parse_ipv4(address)


def test_to_ipaddr_uses_network_byte_order() -> None:
    # Verified against IcmpSendEcho itself: 0x0100007F reaches 127.0.0.1, while the plain integer
    # 0x7F000001 reaches 1.0.0.127.
    assert to_ipaddr(ipaddress.IPv4Address("127.0.0.1")) == 0x0100007F
    assert to_ipaddr(ipaddress.IPv4Address("192.0.2.1")) == 0x010200C0
    assert to_ipaddr(ipaddress.IPv4Address("8.8.8.8")) == 0x08080808
