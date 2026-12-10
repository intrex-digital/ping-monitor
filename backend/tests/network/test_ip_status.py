"""Tests for the ICMP status mapping."""

import pytest

from app.network.ip_status import describe_status, outcome_for_status
from app.network.results import PingOutcome


def test_success_is_a_reply() -> None:
    assert outcome_for_status(0) is PingOutcome.REPLY


def test_timed_out_is_a_timeout() -> None:
    assert outcome_for_status(11010) is PingOutcome.TIMEOUT


@pytest.mark.parametrize("status", [11002, 11003, 11013, 11050])
def test_other_statuses_are_errors(status: int) -> None:
    assert outcome_for_status(status) is PingOutcome.ERROR


@pytest.mark.parametrize(
    ("status", "name"),
    [(0, "IP_SUCCESS"), (11010, "IP_REQ_TIMED_OUT"), (11003, "IP_DEST_HOST_UNREACHABLE")],
)
def test_describe_status_uses_the_windows_name(status: int, name: str) -> None:
    assert describe_status(status) == name


def test_describe_status_stays_readable_for_an_unknown_code() -> None:
    assert describe_status(99999) == "an unknown ICMP status (99999)"
