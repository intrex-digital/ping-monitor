"""Tests for the result types."""

from app.network.results import PingOutcome, PingResult


def test_a_reply_carries_only_a_latency() -> None:
    result = PingResult.reply(12.5)

    assert result.outcome is PingOutcome.REPLY
    assert result.rtt_ms == 12.5
    assert result.error is None
    assert result.is_reply


def test_a_timeout_carries_no_latency_and_no_error() -> None:
    result = PingResult.timeout()

    assert result.outcome is PingOutcome.TIMEOUT
    assert result.rtt_ms is None
    assert result.error is None
    assert not result.is_reply


def test_an_error_carries_a_reason() -> None:
    result = PingResult.failed("Access is denied.")

    assert result.outcome is PingOutcome.ERROR
    assert result.rtt_ms is None
    assert result.error == "Access is denied."
    assert not result.is_reply
