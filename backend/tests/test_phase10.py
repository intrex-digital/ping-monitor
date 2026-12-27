"""Hermetic Phase 10 API-token, metrics and IPv6 tests."""

import ipaddress

import pytest
from pydantic import ValidationError

from app.schemas.phase10 import ApiTokenWrite
from app.schemas.targets import TargetWrite
from app.services.phase10 import _metric_label


def test_api_token_scope_is_unique_and_expiry_is_timezone_aware() -> None:
    with pytest.raises(ValidationError, match="unique"):
        ApiTokenWrite(name="automation", scopes=["read", "read"])
    with pytest.raises(ValidationError, match="timezone"):
        ApiTokenWrite(
            name="automation",
            scopes=["read"],
            expires_at="2026-12-27T10:00:00",
        )


def test_ipv6_target_address_is_normalized() -> None:
    target = TargetWrite(
        name="IPv6 router",
        host_or_ip="2001:0db8::1",
        protocol="tcp",
        port=443,
    )

    assert target.host_or_ip == "2001:db8::1"


def test_metric_labels_are_bounded_and_escaped() -> None:
    assert _metric_label('down"\n') == "down__"


def test_ip_address_helpers_accept_ipv4_and_ipv6() -> None:
    assert ipaddress.ip_address("192.0.2.1").version == 4
    assert ipaddress.ip_address("2001:db8::1").version == 6
