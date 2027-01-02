import ipaddress
from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app.core.database import create_engine
from app.models.inventory_phase6 import IpReservation
from app.models.ipam import IpamPrefix
from app.schemas.ipam import IpamMonitoringSettings, IpamPrefixWrite
from app.services.ipam import (
    IpamInvalidError,
    _best_fit_subnet,
    _block_address_usage_counts,
    _collapse_networks,
    _expiry_alert,
    _first_free_subnet,
    _largest_free_prefix,
    _parse_iana_csv,
    _prefix_read,
    _reservation_snapshot,
    _split_prefix_name,
    _system_address_state,
    _union_address_count,
    _usable_address_count,
)


def test_split_prefix_name_uses_exact_name_for_one_child() -> None:
    assert _split_prefix_name("Office", 1, 1) == "Office"


def test_split_prefix_name_suffixes_multiple_children() -> None:
    assert _split_prefix_name("Office", 4, 2) == "Office 2"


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


def test_best_fit_allocator_chooses_smallest_gap_that_fits() -> None:
    allocated = _best_fit_subnet(
        ipaddress.ip_network("10.0.0.0/20"),
        24,
        [_prefix("10.0.8.0/24"), _prefix("10.0.10.0/23")],
    )

    assert str(allocated) == "10.0.9.0/24"


def test_best_fit_allocator_skips_recorded_host_addresses() -> None:
    parent = ipaddress.ip_network("10.0.0.0/24")
    recorded_address = ipaddress.ip_network("10.0.0.1/32")
    allocated = _best_fit_subnet(
        parent,
        30,
        [recorded_address],
    )

    assert str(allocated) == "10.0.0.4/30"
    assert _largest_free_prefix(parent, [recorded_address]) == "10.0.0.128/25"


def test_largest_free_prefix_and_union_counts_do_not_double_count() -> None:
    parent = ipaddress.ip_network("192.0.2.0/24")
    children = [_prefix("192.0.2.0/26"), _prefix("192.0.2.64/26")]

    assert _largest_free_prefix(parent, children) == "192.0.2.128/25"
    assert (
        _union_address_count(
            [
                ipaddress.ip_network("192.0.2.0/25"),
                ipaddress.ip_network("192.0.2.64/26"),
            ]
        )
        == 128
    )


def test_block_report_counts_hosts_without_double_counting_prefixes() -> None:
    now = datetime.now(UTC)
    root = ipaddress.ip_network("192.0.2.0/24")
    assigned = [ipaddress.ip_network("192.0.2.0/26")]
    reserved = [ipaddress.ip_network("192.0.2.0/25")]
    records = [
        IpReservation(
            subnet=str(root),
            address="192.0.2.10",
            vrf="default",
            name="Inside assigned prefix",
            kind="allocated",
            custom_fields={},
            created_at=now,
            updated_at=now,
        ),
        IpReservation(
            subnet=str(root),
            address="192.0.2.70",
            vrf="default",
            name="Inside reserved prefix",
            kind="reserved",
            custom_fields={},
            created_at=now,
            updated_at=now,
        ),
        IpReservation(
            subnet=str(root),
            address="192.0.2.200",
            vrf="default",
            name="Allocated host",
            kind="dhcp",
            custom_fields={},
            created_at=now,
            updated_at=now,
        ),
        IpReservation(
            subnet=str(root),
            address="192.0.2.201",
            vrf="default",
            name="Reserved host",
            kind="reserved",
            custom_fields={},
            created_at=now,
            updated_at=now,
        ),
    ]

    used, held, host_networks = _block_address_usage_counts(root, assigned, reserved, records)

    assert (used, held) == (65, 65)
    assert {str(network) for network in host_networks} == {
        "192.0.2.200/32",
        "192.0.2.201/32",
    }


def test_route_collapse_requires_aligned_contiguous_blocks() -> None:
    assert [
        str(network)
        for network in _collapse_networks(
            [
                ipaddress.ip_network("203.0.112.0/24"),
                ipaddress.ip_network("203.0.113.0/24"),
            ]
        )
    ] == ["203.0.112.0/23"]
    assert (
        len(
            _collapse_networks(
                [
                    ipaddress.ip_network("203.0.113.0/24"),
                    ipaddress.ip_network("203.0.114.0/24"),
                ]
            )
        )
        == 2
    )


@pytest.mark.parametrize("cidr", ["192.0.2.0/31", "192.0.2.1/32"])
def test_point_to_point_and_host_routes_have_no_network_or_broadcast(
    cidr: str,
) -> None:
    network = ipaddress.ip_network(cidr)

    assert all(
        _system_address_state(network, offset) is None for offset in range(network.num_addresses)
    )


async def test_prefix_cidr_from_asyncpg_is_normalized_before_serialization() -> None:
    engine = create_engine("postgresql+asyncpg://pingmonitor:pingmonitor@127.0.0.1/pingmonitor")
    try:
        result_processor = IpamPrefix.__table__.c.cidr.type.result_processor(
            engine.dialect,
            None,
        )
        assert result_processor is not None
        cidr = result_processor(ipaddress.ip_network("192.0.2.0/24"))
        assert isinstance(cidr, str)

        now = datetime.now(UTC)
        row = IpamPrefix(
            id=1,
            cidr=cidr,
            name="Managed test prefix",
            status="active",
            source="internal",
            kind="pool",
            vrf="default",
            tags=[],
            created_at=now,
            updated_at=now,
        )

        assert _prefix_read(row).cidr == "192.0.2.0/24"
    finally:
        await engine.dispose()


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


def test_quarantine_period_defaults_to_ninety_days_and_is_bounded() -> None:
    assert IpamMonitoringSettings().quarantine_days == 90

    with pytest.raises(ValidationError, match="quarantine_days"):
        IpamMonitoringSettings(quarantine_days=0)


def test_released_address_snapshot_keeps_its_release_timestamp() -> None:
    released_at = datetime(2026, 5, 1, tzinfo=UTC)
    row = IpReservation(
        subnet="192.0.2.0/24",
        address="192.0.2.12",
        vrf="default",
        kind="allocated",
        name="Customer gateway",
        released_at=released_at,
    )

    assert _reservation_snapshot(row)["released_at"] == released_at.isoformat()


def test_iana_is_not_accepted_as_a_managed_prefix_source() -> None:
    with pytest.raises(ValidationError, match="source"):
        IpamPrefixWrite(cidr="192.0.2.0/24", name="Docs", source="iana", vrf="default")
