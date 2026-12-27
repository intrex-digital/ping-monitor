"""Integration tests for durable alert evaluation."""

from datetime import UTC, datetime, timedelta
from itertools import count

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AlertIncident,
    AlertRule,
    MaintenanceWindow,
    ProbeSample,
    Target,
    TargetDependency,
    TargetHealthEvent,
    TargetState,
)
from app.monitor.alerts import AlertEvaluator

pytestmark = pytest.mark.integration

_TARGET_NUMBERS = count(1)


async def _target(session: AsyncSession, name: str = "alert-target") -> Target:
    target = Target(name=name, host_or_ip=f"10.88.0.{next(_TARGET_NUMBERS)}")
    session.add(target)
    await session.flush()
    return target


async def _samples(
    session: AsyncSession,
    target: Target,
    *,
    now: datetime,
    statuses: list[int],
    step_seconds: int = 5,
) -> None:
    count = len(statuses)
    for index, status in enumerate(statuses):
        ts = now - timedelta(seconds=(count - index - 1) * step_seconds)
        session.add(
            ProbeSample(
                target_id=target.id,
                worker_id=1,
                ts=ts,
                status=status,
                rtt_us=10_000 if status == 0 else None,
                error_detail="timeout" if status else None,
            )
        )
    await session.flush()


async def _incidents(session: AsyncSession, target: Target) -> list[tuple[str, bool, int | None]]:
    rows = (
        await session.execute(
            select(AlertRule.name, AlertIncident.suppressed, AlertIncident.suppressed_by)
            .join(AlertIncident, AlertIncident.rule_id == AlertRule.id)
            .where(AlertIncident.target_id == target.id, AlertIncident.state == "firing")
        )
    ).all()
    return [(row[0], row[1], row[2]) for row in rows]


async def test_five_timeouts_open_one_down_incident_and_set_down_health(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])

    report = await AlertEvaluator().evaluate(session, now=now)

    assert report.opened == 1
    incidents = await _incidents(session, target)
    assert incidents == [("Host / Link Down", False, None)]
    state = await session.get(TargetState, (target.id, 1))
    assert state is not None
    assert state.health_state == "down"

    # Re-evaluation is idempotent: no second firing incident.
    second = await AlertEvaluator().evaluate(session, now=now)
    assert second.opened == 0
    assert len(await _incidents(session, target)) == 1


async def test_a_new_incident_invokes_the_auto_trace_hook(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])
    seen: list[tuple[int, int, int, str]] = []

    async def auto_trace(target_id: int, worker_id: int, incident_id: int, reason: str) -> None:
        seen.append((target_id, worker_id, incident_id, reason))

    await AlertEvaluator(auto_trace=auto_trace).evaluate(session, now=now)
    assert len(seen) == 1
    assert seen[0][0:2] == (target.id, 1)
    assert seen[0][2] > 0
    assert seen[0][3] == "consecutive_timeouts"


async def test_the_down_rule_needs_five_samples_and_clear_hysteresis(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(
        session,
        target,
        now=now - timedelta(seconds=30),
        statuses=[1, 1, 1],
    )
    await AlertEvaluator().evaluate(session, now=now)
    assert await _incidents(session, target) == []

    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])
    await AlertEvaluator().evaluate(session, now=now)
    assert len(await _incidents(session, target)) == 1

    await _samples(
        session,
        target,
        now=now + timedelta(seconds=50),
        statuses=[0, 0, 0, 0, 0],
    )
    await AlertEvaluator().evaluate(session, now=now + timedelta(seconds=55))
    assert len(await _incidents(session, target)) == 1

    await _samples(
        session,
        target,
        now=now + timedelta(seconds=80),
        statuses=[0, 0, 0, 0, 0],
    )
    await AlertEvaluator().evaluate(session, now=now + timedelta(seconds=86))
    assert await _incidents(session, target) == []
    state = await session.get(TargetState, (target.id, 1))
    assert state is not None
    assert state.health_state == "up"


async def test_maintenance_suppresses_an_existing_incident(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])
    await AlertEvaluator().evaluate(session, now=now)
    assert (await _incidents(session, target))[0][1] is False

    session.add(
        MaintenanceWindow(
            name="maintenance",
            starts_at=now - timedelta(minutes=1),
            ends_at=now + timedelta(minutes=10),
            target_id=target.id,
        )
    )
    await session.flush()
    await AlertEvaluator().evaluate(session, now=now + timedelta(seconds=1))

    assert (await _incidents(session, target))[0][1] is True


async def test_a_maintenance_window_prevents_opening_a_new_incident(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])
    session.add(
        MaintenanceWindow(
            name="planned",
            starts_at=now - timedelta(minutes=1),
            ends_at=now + timedelta(minutes=10),
            target_id=target.id,
        )
    )
    await session.flush()

    await AlertEvaluator().evaluate(session, now=now)

    assert await _incidents(session, target) == []


async def test_global_maintenance_window_suppresses_every_target(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[1, 1, 1, 1, 1])
    session.add(
        MaintenanceWindow(
            name="global maintenance",
            starts_at=now - timedelta(minutes=1),
            ends_at=now + timedelta(minutes=10),
        )
    )
    await session.flush()

    report = await AlertEvaluator().evaluate(session, now=now)

    assert report.opened == 0
    assert await _incidents(session, target) == []


async def test_a_downstream_incident_is_suppressed_by_its_upstream(
    session: AsyncSession,
) -> None:
    upstream = await _target(session, "upstream")
    downstream = await _target(session, "downstream")
    now = datetime.now(UTC)
    await _samples(session, upstream, now=now, statuses=[1, 1, 1, 1, 1])
    await _samples(session, downstream, now=now, statuses=[1, 1, 1, 1, 1])
    session.add(TargetDependency(target_id=downstream.id, depends_on_target_id=upstream.id))
    await session.flush()

    await AlertEvaluator().evaluate(session, now=now)

    downstream_incidents = await _incidents(session, downstream)
    assert len(downstream_incidents) == 1
    assert downstream_incidents[0][0] == "Host / Link Down"
    assert downstream_incidents[0][1] is True
    assert downstream_incidents[0][2] == upstream.id


async def test_route_flapping_uses_the_health_event_count(
    session: AsyncSession,
) -> None:
    target = await _target(session)
    now = datetime.now(UTC)
    await _samples(session, target, now=now, statuses=[0])
    for index in range(6):
        session.add(
            TargetHealthEvent(
                target_id=target.id,
                worker_id=1,
                from_state="up" if index % 2 == 0 else "down",
                to_state="down" if index % 2 == 0 else "up",
                at=now - timedelta(minutes=30) + timedelta(minutes=index),
            )
        )
    await session.flush()

    report = await AlertEvaluator().evaluate(session, now=now)

    assert report.opened == 1
    incidents = await _incidents(session, target)
    assert any(name == "Route Flapping" for name, _suppressed, _by in incidents)
    state = await session.get(TargetState, (target.id, 1))
    assert state is not None
    assert state.flap_count_1h >= 6
