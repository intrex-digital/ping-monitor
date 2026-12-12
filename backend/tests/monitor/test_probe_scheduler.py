"""Scheduling rules for per-target intervals and jitter."""

import pytest

from app.monitor.probe_scheduler import MIN_DELAY_SECONDS, ProbeScheduler, ProbeTarget


def zero_jitter(_target_id: int, _round: int) -> float:
    return 0.0


def target(target_id: int, interval_ms: int = 5000, **overrides: object) -> ProbeTarget:
    values: dict[str, object] = {
        "id": target_id,
        "name": f"target-{target_id}",
        "address": f"10.0.0.{target_id}",
        "interval_ms": interval_ms,
    }
    values.update(overrides)
    return ProbeTarget(**values)  # type: ignore[arg-type]


def test_new_targets_are_spread_inside_their_own_interval() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1, 1000), target(2, 5000)], now=100.0)

    assert scheduler.due(now=100.0) == []
    assert scheduler.due(now=101.0) == [scheduler.target(1)]
    assert scheduler.due(now=105.0) == [scheduler.target(2)]


def test_each_target_keeps_its_own_interval() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1, 1000), target(2, 5000)], now=0.0)

    due = scheduler.due(now=100.0, limit=2)
    assert {item.id for item in due} == {1, 2}

    for item in due:
        scheduler.finish(item.id, now=100.0)

    assert [item.id for item in scheduler.due(now=100.999)] == []
    assert [item.id for item in scheduler.due(now=101.0)] == [1]
    assert [item.id for item in scheduler.due(now=105.0)] == [2]


def test_default_jitter_stays_within_the_configured_ratio() -> None:
    scheduler = ProbeScheduler(jitter_ratio=0.08)
    scheduler.set_targets([target(1, 1000)], now=0.0)
    scheduler.due(now=1.0)
    scheduler.finish(1, now=1.0)

    due_at = scheduler.next_due_at()
    assert due_at is not None
    assert 1.0 + 0.920 <= due_at <= 1.0 + 1.080


def test_a_failed_probe_returns_on_the_normal_interval() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1, 1000)], now=0.0)
    scheduler.due(now=1.0)
    scheduler.finish(1, now=1.0, failed=True)

    assert scheduler.next_due_at() == pytest.approx(2.0)


def test_defer_and_limit() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1), target(2), target(3)], now=0.0)

    due = scheduler.due(now=10.0, limit=2)
    assert len(due) == 2
    remaining = {1, 2, 3} - {item.id for item in due}
    deferred_id = remaining.pop()
    scheduler.defer(deferred_id, now=10.0, seconds=2.0)
    assert scheduler.next_due_at() == pytest.approx(12.0)
    assert scheduler.due_count() == 1


def test_removed_target_is_not_scheduled() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1)], now=0.0)
    scheduler.remove(1)

    assert len(scheduler) == 0
    assert scheduler.due(now=10.0) == []


def test_a_shorter_interval_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least 1000"):
        target(1, 999)


def test_delay_has_a_floor() -> None:
    scheduler = ProbeScheduler(jitter=zero_jitter)
    scheduler.set_targets([target(1)], now=0.0)
    scheduler.due(now=10.0)
    scheduler.defer(1, now=10.0, seconds=0)
    assert scheduler.next_due_at() == pytest.approx(10.0 + MIN_DELAY_SECONDS)
