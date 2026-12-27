"""Hermetic Phase 5 scope and schedule behavior."""

from datetime import UTC, datetime, time

from app.schemas.reports import ReportScheduleWrite
from app.services.reports import next_schedule_time, schedule_period
from app.services.scope import ancestors, primary_root_group


def test_hierarchical_ancestor_chain_is_stable() -> None:
    parents = {10: None, 20: 10, 30: 20}

    assert ancestors(30, parents) == (30, 20, 10)
    assert primary_root_group(frozenset({30}), parents) == 10


def test_next_daily_schedule_is_in_the_future() -> None:
    schedule = ReportScheduleWrite(
        name="Daily SLA",
        cadence="daily",
        period="24h",
        scope_type="all",
        sla_target_pct=99.9,
        channels=["email", "chat"],
        timezone="UTC",
        delivery_time=time(hour=8),
    )

    now = datetime(2026, 1, 10, 7, tzinfo=UTC)
    next_run = next_schedule_time(schedule, now)

    assert next_run == datetime(2026, 1, 10, 8, tzinfo=UTC)


def test_monthly_schedule_period_uses_previous_calendar_month() -> None:
    schedule = ReportScheduleWrite(
        name="Monthly SLA",
        cadence="monthly",
        period="calendar_month",
        scope_type="all",
        sla_target_pct=99.9,
        channels=["email"],
        timezone="UTC",
        delivery_time=time(hour=8),
        day_of_month=1,
    )

    start, end = schedule_period(
        schedule,
        datetime(2026, 3, 1, 8, tzinfo=UTC),
    )

    assert start == datetime(2026, 2, 1, tzinfo=UTC)
    assert end == datetime(2026, 3, 1, tzinfo=UTC)
