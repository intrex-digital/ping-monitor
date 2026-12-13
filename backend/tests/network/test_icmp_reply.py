"""Tests for reading the ICMP reply structure.

These run without sending a packet: the structure is filled in directly, which is also how the
Windows layout is pinned down.
"""

import ctypes
import ipaddress

import pytest

from app.network import icmp
from app.network.results import PingOutcome

LOOPBACK = ipaddress.IPv4Address("127.0.0.1")


def make_reply(
    status: int, round_trip_time: int = 0, address: ipaddress.IPv4Address | None = None
) -> icmp._IcmpEchoReply:
    reply = icmp._IcmpEchoReply()
    reply.status = status
    reply.round_trip_time = round_trip_time
    if address is not None:
        reply.address = int.from_bytes(address.packed, "little")
    return reply


def test_the_structure_matches_the_windows_layout() -> None:
    assert ctypes.sizeof(icmp._IcmpEchoReply) == 40
    assert icmp._IcmpEchoReply.address.offset == 0
    assert icmp._IcmpEchoReply.status.offset == 4
    assert icmp._IcmpEchoReply.round_trip_time.offset == 8


def test_a_successful_reply_becomes_the_latency() -> None:
    result = icmp.result_from_reply(LOOPBACK, make_reply(0, 24))

    assert result.outcome is PingOutcome.REPLY
    assert result.rtt_ms == 24.0


def test_a_timed_out_status_becomes_a_timeout() -> None:
    result = icmp.result_from_reply(LOOPBACK, make_reply(11010))

    assert result.outcome is PingOutcome.TIMEOUT
    assert result.rtt_ms is None


def test_an_expired_ttl_reply_names_the_router_for_traceroute() -> None:
    router = ipaddress.IPv4Address("10.0.0.254")
    result = icmp.result_from_reply(LOOPBACK, make_reply(11013, address=router))

    assert result.outcome is PingOutcome.ERROR
    assert result.status == 11013
    assert result.address == "10.0.0.254"
    assert "IP_TTL_EXPIRED_TRANSIT" in (result.error or "")


def test_an_expired_ttl_reply_keeps_its_round_trip_time() -> None:
    router = ipaddress.IPv4Address("10.0.0.254")
    result = icmp.result_from_reply(LOOPBACK, make_reply(11013, round_trip_time=7, address=router))

    assert result.outcome is PingOutcome.ERROR
    assert result.rtt_ms == 7


def test_a_zero_rtt_error_uses_the_measured_round_trip() -> None:
    router = ipaddress.IPv4Address("10.0.0.254")
    result = icmp.result_from_reply(LOOPBACK, make_reply(11013, address=router), measured_ms=4.25)

    assert result.outcome is PingOutcome.ERROR
    assert result.rtt_ms == 4.25


@pytest.mark.parametrize("status", [11002, 11003, 11050])
def test_an_error_status_becomes_an_error_naming_the_status(status: int) -> None:
    result = icmp.result_from_reply(LOOPBACK, make_reply(status))

    assert result.outcome is PingOutcome.ERROR
    assert result.error is not None
    assert str(status) in result.error or "IP_" in result.error


def test_an_error_message_names_the_destination() -> None:
    result = icmp.result_from_reply(LOOPBACK, make_reply(11003))

    assert result.error is not None
    assert "127.0.0.1" in result.error


def test_a_timeout_that_reports_no_replies_is_still_a_timeout() -> None:
    # Observed against iphlpapi: a real timeout returns zero replies but writes IP_REQ_TIMED_OUT
    # into the buffer, so the buffer has to win over the Win32 error.
    result = icmp.result_after_failed_send(LOOPBACK, make_reply(11010), error=0)

    assert result.outcome is PingOutcome.TIMEOUT


def test_an_untouched_buffer_falls_back_to_the_win32_error() -> None:
    result = icmp.result_after_failed_send(LOOPBACK, make_reply(0), error=5)

    assert result.outcome is PingOutcome.ERROR
    assert result.error is not None
    assert "Access is denied" in result.error


def test_a_win32_timeout_error_is_a_timeout() -> None:
    result = icmp.result_after_failed_send(LOOPBACK, make_reply(0), error=1460)

    assert result.outcome is PingOutcome.TIMEOUT


def test_an_invalid_address_returns_an_error_instead_of_raising() -> None:
    result = icmp.IcmpPinger().ping("not-an-ip")

    assert result.outcome is PingOutcome.ERROR
    assert result.error is not None
    assert "not a valid IPv4 address" in result.error


def test_a_timeout_below_one_millisecond_is_rejected() -> None:
    result = icmp.IcmpPinger().ping("127.0.0.1", timeout_ms=0)

    assert result.outcome is PingOutcome.ERROR
    assert result.error is not None
    assert "at least 1 millisecond" in result.error
