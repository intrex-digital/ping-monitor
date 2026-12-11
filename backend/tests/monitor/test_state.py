"""Tests for the Up, Suspect and Down state machine.

These are the transitions ARCHITECTURE.md specifies, checked one by one.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.monitor.state import HostState, StateTracker

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def tracker_with_host(host_id: int = 1, **kwargs: object) -> StateTracker:
    tracker = StateTracker(**kwargs)  # type: ignore[arg-type]
    tracker.register(host_id)
    return tracker


def test_a_new_host_starts_up() -> None:
    assert tracker_with_host().state_of(1) is HostState.UP


def test_one_failure_makes_a_host_suspect() -> None:
    tracker = tracker_with_host()

    transition = tracker.record_failure(1, at=NOW)

    assert tracker.state_of(1) is HostState.SUSPECT
    assert transition is not None
    assert (transition.previous, transition.current) == (HostState.UP, HostState.SUSPECT)
    assert transition.at == NOW


def test_a_suspect_host_looks_up_to_the_interface() -> None:
    tracker = tracker_with_host()
    tracker.record_failure(1, at=NOW)

    assert tracker.state_of(1) is HostState.SUSPECT
    assert tracker.display_state(1) is HostState.UP


def test_suspect_is_retried_quickly_and_up_is_not() -> None:
    tracker = tracker_with_host()
    assert tracker.should_retry_soon(1) is False

    tracker.record_failure(1, at=NOW)

    assert tracker.should_retry_soon(1) is True


def test_three_consecutive_failures_make_a_host_down() -> None:
    tracker = tracker_with_host()

    first = tracker.record_failure(1, at=NOW)
    second = tracker.record_failure(1, at=NOW)
    third = tracker.record_failure(1, at=NOW)

    assert first is not None
    assert second is None, "the second failure only counts, it does not change state"
    assert third is not None
    assert (third.previous, third.current) == (HostState.SUSPECT, HostState.DOWN)
    assert tracker.state_of(1) is HostState.DOWN
    assert tracker.failure_count(1) == 3
    assert tracker.should_retry_soon(1) is False


def test_a_host_that_is_already_down_stays_down_on_further_failures() -> None:
    tracker = tracker_with_host()
    for _ in range(3):
        tracker.record_failure(1, at=NOW)

    assert tracker.record_failure(1, at=NOW) is None
    assert tracker.state_of(1) is HostState.DOWN
    assert tracker.failure_count(1) == 4


def test_one_reply_recovers_a_suspect_host() -> None:
    tracker = tracker_with_host()
    tracker.record_failure(1, at=NOW)

    transition = tracker.record_reply(1, at=NOW, rtt_ms=12.0)

    assert transition is not None
    assert (transition.previous, transition.current) == (HostState.SUSPECT, HostState.UP)
    assert tracker.state_of(1) is HostState.UP
    assert tracker.failure_count(1) == 0


def test_one_reply_recovers_a_down_host() -> None:
    tracker = tracker_with_host()
    for _ in range(3):
        tracker.record_failure(1, at=NOW)

    transition = tracker.record_reply(1, at=NOW, rtt_ms=8.0)

    assert transition is not None
    assert transition.is_recovering
    assert tracker.state_of(1) is HostState.UP


def test_a_reply_to_a_healthy_host_changes_nothing_but_the_latency() -> None:
    tracker = tracker_with_host()

    transition = tracker.record_reply(1, at=NOW, rtt_ms=30.0)

    assert transition is None
    assert tracker.last_rtt_ms(1) == 30.0


def test_a_reply_resets_the_failure_count() -> None:
    tracker = tracker_with_host()
    tracker.record_failure(1, at=NOW)
    tracker.record_failure(1, at=NOW)

    tracker.record_reply(1, at=NOW, rtt_ms=5.0)

    assert tracker.failure_count(1) == 0
    # And the next failure starts the count again rather than continuing it.
    tracker.record_failure(1, at=NOW)
    assert tracker.state_of(1) is HostState.SUSPECT


def test_a_failure_into_down_reports_going_down() -> None:
    tracker = tracker_with_host()
    tracker.record_failure(1, at=NOW)
    tracker.record_failure(1, at=NOW)

    transition = tracker.record_failure(1, at=NOW)

    assert transition is not None
    assert transition.is_going_down
    assert not transition.is_recovering


def test_pausing_and_resuming() -> None:
    tracker = tracker_with_host()

    paused = tracker.set_paused(1, paused=True, at=NOW)
    assert paused is not None
    assert tracker.state_of(1) is HostState.PAUSED

    resumed = tracker.set_paused(1, paused=False, at=NOW)
    assert resumed is not None
    assert tracker.state_of(1) is HostState.UP


def test_pausing_a_paused_host_changes_nothing() -> None:
    tracker = tracker_with_host()
    tracker.set_paused(1, paused=True, at=NOW)

    assert tracker.set_paused(1, paused=True, at=NOW) is None


def test_resuming_a_host_that_is_not_paused_changes_nothing() -> None:
    tracker = tracker_with_host()

    assert tracker.set_paused(1, paused=False, at=NOW) is None


def test_a_paused_host_ignores_results() -> None:
    tracker = tracker_with_host()
    tracker.set_paused(1, paused=True, at=NOW)

    assert tracker.record_reply(1, at=NOW, rtt_ms=1.0) is None
    assert tracker.record_failure(1, at=NOW) is None
    assert tracker.state_of(1) is HostState.PAUSED


def test_a_paused_host_starts_paused_when_registered() -> None:
    tracker = StateTracker()
    tracker.register(7, paused=True)

    assert tracker.state_of(7) is HostState.PAUSED


def test_registering_twice_keeps_the_state() -> None:
    tracker = tracker_with_host()
    tracker.record_failure(1, at=NOW)

    tracker.register(1)

    assert tracker.state_of(1) is HostState.SUSPECT


def test_removing_a_host_forgets_its_state() -> None:
    tracker = tracker_with_host()

    tracker.remove(1)

    assert tracker.hosts() == []


def test_the_threshold_is_configurable() -> None:
    tracker = tracker_with_host(failure_threshold=2)

    tracker.record_failure(1, at=NOW)
    transition = tracker.record_failure(1, at=NOW)

    assert transition is not None
    assert tracker.state_of(1) is HostState.DOWN
    assert tracker.failure_threshold == 2


def test_a_threshold_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        StateTracker(failure_threshold=0)


def test_a_result_for_an_unknown_host_is_tracked_rather_than_crashing() -> None:
    tracker = StateTracker()

    transition = tracker.record_reply(42, at=NOW, rtt_ms=3.0)

    assert transition is None
    assert tracker.state_of(42) is HostState.UP


def test_each_host_is_tracked_separately() -> None:
    tracker = StateTracker()
    tracker.register(1)
    tracker.register(2)

    tracker.record_failure(1, at=NOW)

    assert tracker.state_of(1) is HostState.SUSPECT
    assert tracker.state_of(2) is HostState.UP


def test_loss_is_measured_over_the_warning_window() -> None:
    tracker = StateTracker(warning_window=timedelta(minutes=5))
    tracker.register(1)

    for _ in range(4):
        tracker.record_reply(1, at=NOW, rtt_ms=4.0)
    tracker.record_failure(1, at=NOW + timedelta(seconds=10))

    assert tracker.loss_percent(1, now=NOW + timedelta(seconds=20)) == 20.0


def test_old_results_leave_the_warning_window() -> None:
    tracker = StateTracker(warning_window=timedelta(minutes=1))
    tracker.register(1)

    tracker.record_failure(1, at=NOW)
    tracker.record_reply(1, at=NOW + timedelta(seconds=90), rtt_ms=4.0)

    # The failure is older than the window, so it no longer counts.
    assert tracker.loss_percent(1, now=NOW + timedelta(seconds=95)) == 0.0


def test_a_new_host_has_no_loss_to_report() -> None:
    tracker = StateTracker()
    tracker.register(1)

    assert tracker.loss_percent(1, now=datetime(2026, 12, 11, 12, 0, tzinfo=UTC)) == 0.0


def test_pausing_clears_the_warning_window() -> None:
    tracker = StateTracker()
    tracker.register(1)
    tracker.record_failure(1, at=NOW)

    tracker.set_paused(1, paused=True, at=NOW)
    tracker.set_paused(1, paused=False, at=NOW)

    assert tracker.loss_percent(1, now=NOW) == 0.0


def test_a_window_that_is_not_positive_is_refused() -> None:
    with pytest.raises(ValueError, match="warning window"):
        StateTracker(warning_window=timedelta(0))
