import ipaddress
from datetime import date

import pytest
from pydantic import ValidationError

from app.models.ipam import IpamPrefix
from app.schemas.ipam import IpamMonitoringSettings, IpamPrefixWrite
from app.services.ipam import (
    IpamInvalidError,
    _expiry_alert,
    _first_free_subnet,
    _parse_iana_csv,
    _system_address_state,
    _usable_address_count,
)


def _prefix(cidr: str) -> IpamPrefix:
    return IpamPrefix(
        cidr=cidr,
        name="Existing prefix",
        status="active",
        source="internal",
        vrf="default",
        tags=[],
    )


def test_first_free_subnet_skips_an_occupied_sibling_block() -> None:
    allocated = _first_free_subnet(
        ipaddress.ip_network("10.20.0.0/16"),
        23,
        [_prefix("10.20.0.0/24")],
    )

    assert str(allocated) == "10.20.2.0/23"


def test_first_free_ipv6_subnet_does_not_enumerate_the_parent() -> None:
    allocated = _first_free_subnet(
        ipaddress.ip_network("2001:db8:20::/48"),
        64,
        [],
    )

    assert str(allocated) == "2001:db8:20::/64"


@pytest.mark.parametrize("cidr", ["192.0.2.0/31", "192.0.2.1/32"])
def test_point_to_point_and_host_routes_have_no_network_or_broadcast(
    cidr: str,
) -> None:
    network = ipaddress.ip_network(cidr)

    assert all(
        _system_address_state(network, offset) is None for offset in range(network.num_addresses)
    )


def test_iana_csv_parser_expands_blocks_and_preserves_flags() -> None:
    content = (
        "Address Block,Name,RFC,Allocation Date,Termination Date,Source,Destination,"
        "Forwardable,Globally Reachable,Reserved-by-Protocol\n"
        '"192.0.0.0/24, 192.0.2.0/24",Documentation, RFC 9999,2024-01-01,,True,False,'
        "False,False,True\n"
    )

    entries = _parse_iana_csv(
        content,
        family=4,
        source_url="https://www.iana.org/example.csv",
    )

    assert [entry["prefix"] for entry in entries] == ["192.0.0.0/24", "192.0.2.0/24"]
    assert entries[0]["name"] == "Documentation"
    assert entries[0]["source_allowed"] is True
    assert entries[0]["destination_allowed"] is False
    assert entries[0]["reserved_by_protocol"] is True


def test_iana_csv_parser_rejects_mixed_address_families() -> None:
    content = "Address Block,Name\n2001:db8::/32,Documentation\n"

    with pytest.raises(IpamInvalidError, match="wrong family"):
        _parse_iana_csv(
            content,
            family=4,
            source_url="https://www.iana.org/example.csv",
        )


@pytest.mark.parametrize(
    ("cidr", "usable"),
    [
        ("192.0.2.0/30", 2),
        ("192.0.2.0/31", 2),
        ("192.0.2.1/32", 1),
        ("2001:db8::/126", 4),
    ],
)
def test_usable_address_count_respects_ipv4_point_to_point_and_ipv6(cidr: str, usable: int) -> None:
    assert _usable_address_count(ipaddress.ip_network(cidr)) == usable


def test_expired_prefix_lease_is_critical() -> None:
    alert = _expiry_alert(
        kind="prefix_expiry",
        object_type="prefix",
        object_id=4,
        prefix_id=4,
        cidr="192.0.2.0/24",
        address=None,
        customer_name="Example ISP",
        expiry_date=date(2025, 1, 1),
        days_remaining=-1,
        critical_days=7,
    )

    assert alert.severity == "critical"
    assert alert.title == "Allocation expired"


def test_monitoring_critical_window_must_not_exceed_warning_window() -> None:
    with pytest.raises(ValidationError, match="Critical expiry days"):
        IpamMonitoringSettings(expiry_warning_days=7, expiry_critical_days=30)


def test_iana_is_not_accepted_as_a_managed_prefix_source() -> None:
    with pytest.raises(ValidationError, match="source"):
        IpamPrefixWrite(cidr="192.0.2.0/24", name="Docs", source="iana", vrf="default")
