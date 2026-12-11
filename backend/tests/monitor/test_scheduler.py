"""Tests for the scheduler."""

import pytest

from app.monitor.scheduler import Scheduler
from app.monitor.targets import HostTarget


def make_targets(count: int) -> list[HostTarget]:
    return [
        HostTarget(id=index, name=f"host-{index}", address=f"10.0.0.{index}")
        for index in range(1, count + 1)
    ]


def test_the_first_round_is_spread_across_the_interval() -> None:
    scheduler = Scheduler()
    targets = make_targets(500)

    scheduler.set_targets(targets, now=0.0, interval_seconds=5.0)

    spacing = 5.0 / 500
    assert scheduler.due_at(1) == pytest.approx(0.0)
    assert scheduler.due_at(2) == pytest.approx(spacing)
    assert scheduler.due_at(500) == pytest.approx(499 * spacing)
    # Nothing fires twice and nothing fires late.
    assert max(scheduler.due_at(target.id) or 0 for target in targets) < 5.0


def test_only_hosts_that_are_due_are_handed_out() -> None:
    scheduler = Scheduler()
    scheduler.set_targets(make_targets(3), now=0.0, interval_seconds=3.0)

    assert len(scheduler.due(0.0)) == 1
    assert [target.id for target in scheduler.due(0.5)] == []


def test_a_dispatched_host_is_not_handed_out_again_until_it_is_rescheduled() -> None:
    scheduler = Scheduler()
    scheduler.set_targets(make_targets(1), now=0.0)

    assert len(scheduler.due(0.0)) == 1
    assert scheduler.due(0.0) == []

    scheduler.schedule(1, now=0.0, delay_seconds=5.0)
    assert scheduler.due(4.9) == []
    assert len(scheduler.due(5.0)) == 1


def test_every_host_comes_round_once_per_interval() -> None:
    scheduler = Scheduler()
    targets = make_targets(10)
    scheduler.set_targets(targets, now=0.0, interval_seconds=5.0)
    seen: list[int] = []

    for step in range(0, 50):  # 0.0 to 4.9 seconds, one interval
        now = step * 0.1
        for target in scheduler.due(now):
            seen.append(target.id)
            scheduler.schedule(target.id, now=now, delay_seconds=5.0)

    assert sorted(seen) == sorted(target.id for target in targets)


def test_adding_hosts_later_keeps_the_existing_schedule() -> None:
    scheduler = Scheduler()
    scheduler.set_targets(make_targets(4), now=0.0, interval_seconds=4.0)
    before = scheduler.due_at(1)

    scheduler.set_targets([*make_targets(4), *make_targets(8)[4:]], now=0.0, interval_seconds=4.0)

    assert scheduler.due_at(1) == before
    assert len(scheduler) == 8


def test_a_disabled_host_is_not_scheduled() -> None:
    scheduler = Scheduler()
    targets = [
        HostTarget(id=1, name="on", address="10.0.0.1", enabled=True),
        HostTarget(id=2, name="off", address="10.0.0.2", enabled=False),
    ]

    scheduler.set_targets(targets, now=0.0, interval_seconds=5.0)

    assert len(scheduler) == 1
    assert scheduler.has(1)
    assert not scheduler.has(2)


def test_disabling_a_host_that_was_scheduled_removes_it() -> None:
    scheduler = Scheduler()
    scheduler.set_targets(make_targets(2), now=0.0, interval_seconds=5.0)

    scheduler.set_targets(
        [
            HostTarget(id=1, name="host-1", address="10.0.0.1"),
            HostTarget(id=2, name="host-2", address="10.0.0.2", enabled=False),
        ],
        now=1.0,
        interval_seconds=5.0,
    )

    assert len(scheduler) == 1
    assert scheduler.due_at(2) is None


def test_removing_a_host_forgets_it() -> None:
    scheduler = Scheduler()
    scheduler.set_targets(make_targets(2), now=0.0, interval_seconds=5.0)

    scheduler.remove(1)

    assert not scheduler.has(1)
    assert scheduler.due_at(1) is None


def test_scheduling_a_host_that_is_not_known_does_nothing() -> None:
    scheduler = Scheduler()

    scheduler.schedule(99, now=0.0, delay_seconds=1.0)

    assert scheduler.due_at(99) is None


def test_a_zero_interval_is_refused() -> None:
    with pytest.raises(ValueError, match="interval must be positive"):
        Scheduler().set_targets(make_targets(1), now=0.0, interval_seconds=0)
