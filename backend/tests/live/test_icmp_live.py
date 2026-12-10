"""Tests that send real packets.

They need a machine that is allowed to send ICMP, which a locked-down build agent may not be, so
they are excluded by default. Run them with `pytest -m live`.
"""

import pytest

from app.network.icmp import IcmpPinger
from app.network.results import PingOutcome

pytestmark = pytest.mark.live


def test_loopback_answers() -> None:
    result = IcmpPinger().ping("127.0.0.1", timeout_ms=1000)

    assert result.outcome is PingOutcome.REPLY, result.error
    assert result.rtt_ms is not None
    assert result.rtt_ms >= 0


def test_an_unroutable_address_does_not_answer() -> None:
    # TEST-NET-1 (RFC 5737) is reserved for documentation and never answers.
    result = IcmpPinger().ping("192.0.2.1", timeout_ms=400)

    assert result.outcome is not PingOutcome.REPLY


def test_a_rejected_address_reports_an_error_instead_of_raising() -> None:
    result = IcmpPinger().ping("300.1.2.3")

    assert result.outcome is PingOutcome.ERROR
    assert result.error is not None
