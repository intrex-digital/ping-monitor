"""The counters and status duration behind the dashboard grid."""

from datetime import UTC, datetime, timedelta

from app.monitor.state import HostState, StateTracker

START = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def test_totals_and_the_ten_minute_window() -> None:
    tracker = StateTracker()
    tracker.register(1)

    tracker.record_reply(1, at=START, rtt_ms=10)
    tracker.record_reply(1, at=START + timedelta(seconds=5), rtt_ms=11)
    tracker.record_failure(1, at=START + timedelta(seconds=10))

    assert tracker.totals(1) == (3, 2)
    assert tracker.window_counts(1, now=START + timedelta(seconds=10)) == (3, 2)
    assert tracker.loss_percent(1, now=START + timedelta(seconds=10)) == 33.33

    # Older than the ten-minute window, so it is gone from both the counts and the loss.
    later = START + timedelta(minutes=11)
    assert tracker.window_counts(1, now=later) == (0, 0)
    assert tracker.loss_percent(1, now=later) == 0.0


def test_reset_clears_the_counters_and_restarts_the_duration() -> None:
    tracker = StateTracker()
    tracker.register(1)
    tracker.record_reply(1, at=START, rtt_ms=10)

    reset_at = START + timedelta(minutes=2)
    tracker.reset(1, at=reset_at)

    assert tracker.totals(1) == (0, 0)
    assert tracker.window_counts(1, now=reset_at) == (0, 0)
    assert tracker.state_since(1) == reset_at
    assert tracker.display_state(1) is HostState.UP


def test_suspect_keeps_the_up_duration_and_down_restarts_it() -> None:
    tracker = StateTracker(failure_threshold=3)
    tracker.register(1)

    # Going UP -> SUSPECT is still shown as UP, so its duration keeps running from registration.
    tracker.record_failure(1, at=START + timedelta(seconds=5))
    assert tracker.display_state(1) is HostState.UP
    assert tracker.state_since(1) != START + timedelta(seconds=5)

    down_at = START + timedelta(seconds=10)
    tracker.record_failure(1, at=down_at)
    tracker.record_failure(1, at=down_at + timedelta(seconds=2))
    assert tracker.display_state(1) is HostState.DOWN
    assert tracker.state_since(1) == down_at + timedelta(seconds=2)
