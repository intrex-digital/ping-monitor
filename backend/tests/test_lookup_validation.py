"""Input validation and address classification for lookups; no network is touched."""

import ipaddress

import pytest

from app.network.lookup.validation import (
    LOCAL_SCOPES,
    MAX_PORT_COUNT,
    AddressScope,
    InvalidLookupInputError,
    classify_address,
    clean_text,
    is_local_scope,
    validate_asn,
    validate_domain,
    validate_ip_address,
    validate_mac,
    validate_ports,
)


def test_an_ip_address_is_normalised() -> None:
    assert validate_ip_address(" 10.0.0.1 ") == "10.0.0.1"


@pytest.mark.parametrize("value", ["", "nope", "999.1.1.1", "a" * 50])
def test_an_invalid_ip_address_is_refused(value: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_ip_address(value)


def test_a_domain_is_lowercased_and_the_trailing_dot_removed() -> None:
    assert validate_domain(" Example.COM. ") == "example.com"


def test_an_idn_domain_is_converted_to_punycode() -> None:
    assert validate_domain("bücher.example") == "xn--bcher-kva.example"


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com",
        "user@example.com",
        "a b.example",
        "-bad.example",
        "a..example",
        "localhost",
        "x" * 254,
    ],
)
def test_an_invalid_domain_is_refused(value: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_domain(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("AA-BB-CC-DD-EE-FF", "aa:bb:cc:dd:ee:ff"),
        ("001122334455", "00:11:22:33:44:55"),
        (" aa:bb:cc:dd:ee:ff ", "aa:bb:cc:dd:ee:ff"),
    ],
)
def test_a_mac_address_is_normalised(value: str, expected: str) -> None:
    assert validate_mac(value) == expected


@pytest.mark.parametrize("value", ["", "aa:bb:cc:dd:ee", "zz:bb:cc:dd:ee:ff", "aabb.ccdd.eeff"])
def test_an_invalid_mac_address_is_refused(value: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_mac(value)


@pytest.mark.parametrize(("value", "expected"), [("AS15169", 15169), (" 65535 ", 65535)])
def test_an_asn_is_normalised(value: str, expected: int) -> None:
    assert validate_asn(value) == expected


@pytest.mark.parametrize("value", ["", "AS", "0", "4294967296", "abc"])
def test_an_invalid_asn_is_refused(value: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_asn(value)


def test_a_port_preset_is_bounded() -> None:
    ports = validate_ports(preset="common")
    assert 443 in ports
    assert len(ports) <= MAX_PORT_COUNT
    assert ports == tuple(sorted(ports))


def test_an_explicit_port_list_is_sorted_and_deduplicated() -> None:
    assert validate_ports("443, 80,443") == (80, 443)
    assert validate_ports([443, 80]) == (80, 443)


@pytest.mark.parametrize(
    "value",
    ["80,abc", "", ",".join(str(port) for port in range(1, MAX_PORT_COUNT + 2)), "0", "65536"],
)
def test_an_invalid_port_list_is_refused(value: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_ports(value)


def test_an_unknown_preset_is_refused() -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_ports(preset="everything")


@pytest.mark.parametrize(
    ("address", "scope"),
    [
        ("127.0.0.1", "loopback"),
        ("0.0.0.0", "unspecified"),
        ("10.0.0.1", "private"),
        ("169.254.1.1", "link_local"),
        ("224.0.0.1", "multicast"),
        ("240.0.0.1", "reserved"),
        ("8.8.8.8", "public"),
    ],
)
def test_addresses_are_classified(address: str, scope: AddressScope) -> None:
    assert classify_address(address) == scope
    assert is_local_scope(classify_address(address)) == (scope in LOCAL_SCOPES)


def test_a_parsed_address_can_be_classified() -> None:
    assert classify_address(ipaddress.ip_address("192.168.1.1")) == "private"


def test_an_invalid_address_cannot_be_classified() -> None:
    with pytest.raises(InvalidLookupInputError):
        classify_address("not an address")


def test_control_characters_are_removed_and_text_can_be_truncated() -> None:
    assert clean_text("a\x00b\nc") == "a b\nc"
    assert clean_text("abcdef", 3) == "abc"
