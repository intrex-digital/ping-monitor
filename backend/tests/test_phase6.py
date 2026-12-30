"""Hermetic Phase 6 IPAM, discovery and mail-health tests."""

from datetime import UTC, datetime

import pytest

from app.models import IpReservation
from app.schemas.phase6 import DiscoveryRequest, IpReservationRead
from app.services.phase6 import Phase6Service


def test_ip_reservation_read_accepts_an_orm_row() -> None:
    now = datetime.now(UTC)
    reservation = IpReservation(
        id=1,
        subnet="192.168.10.0/24",
        address="192.168.10.12",
        vrf="default",
        name="Printer",
        kind="reserved",
        created_at=now,
        updated_at=now,
    )

    result = IpReservationRead.model_validate(reservation)

    assert result.address == "192.168.10.12"
    assert result.name == "Printer"


def test_ipam_range_calculation() -> None:
    result = Phase6Service.ipam_range("192.168.10.29/24")

    assert result.cidr == "192.168.10.0/24"
    assert result.network == "192.168.10.0"
    assert result.broadcast == "192.168.10.255"
    assert result.first_usable == "192.168.10.1"
    assert result.last_usable == "192.168.10.254"
    assert result.usable_count == 254
    assert result.total_count == 256


def test_discovery_request_requires_tcp_port() -> None:
    with pytest.raises(ValueError, match="Choose a TCP port"):
        DiscoveryRequest(cidr="192.168.1.0/24", method="tcp")


def test_ipam_request_accepts_ipv6() -> None:
    result = Phase6Service.ipam_range("2001:db8::1/64")

    assert result.network == "2001:db8::"
    assert result.broadcast == "2001:db8::ffff:ffff:ffff:ffff"
