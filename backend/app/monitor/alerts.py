"""Durable alert evaluation for the version 2 rules.

The evaluator batches samples and other shared inputs once per caller-supplied `now`, then computes
rule metrics and updates alert/health state in the caller's transaction.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AlertIncident,
    AlertRule,
    AlertRuleState,
    MaintenanceWindow,
    ProbeSample,
    ProbeWorker,
    Target,
    TargetBaseline,
    TargetDependency,
    TargetHealthEvent,
    TargetState,
)
from app.monitor.tuning import effective_trigger
from app.services.notifications import (
    enqueue_initial_notifications,
    enqueue_recovery_notification,
)
from app.services.scope import (
    TargetScopes,
    alert_scope_matches,
    load_target_scopes,
    maintenance_applies,
    primary_root_group,
)

FLAP_WINDOW = timedelta(hours=1)
DOWN_RULE_METRIC = "consecutive_timeouts"
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Metric:
    value: float | None
    sample_count: int
    eligible: bool
    trailing_oks: int = 0


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    targets: int
    rules: int
    opened: int
    updated: int
    resolved: int
    suppressed: int
    duration_seconds: float = 0.0


class AlertEvaluator:
    """Evaluate all enabled rules for the active local worker."""

    def __init__(
        self,
        auto_trace: Callable[[int, int, int, str], Awaitable[None]] | None = None,
    ) -> None:
        self._auto_trace = auto_trace

    async def evaluate(self, session: AsyncSession, *, now: datetime) -> EvaluationReport:
        started = time.perf_counter()
        moment = now.astimezone(UTC)
        rules = (
            (
                await session.execute(
                    select(AlertRule).where(AlertRule.enabled.is_(True)).order_by(AlertRule.id)
                )
            )
            .scalars()
            .all()
        )
        targets = (
            (
                await session.execute(
                    select(Target).where(Target.enabled.is_(True)).order_by(Target.id)
                )
            )
            .scalars()
            .all()
        )
        workers = (
            (await session.execute(select(ProbeWorker.id).where(ProbeWorker.status == "active")))
            .scalars()
            .all()
        )
        if not workers:
            workers = [1]
        if not rules or not targets:
            return EvaluationReport(
                0,
                len(rules),
                0,
                0,
                0,
                0,
                duration_seconds=time.perf_counter() - started,
            )

        opened = updated = resolved = suppressed = 0
        max_window = max(max(rule.window_seconds for rule in rules), 300)
        target_ids = [target.id for target in targets]
        target_scopes = await load_target_scopes(session, targets)
        since = moment - timedelta(seconds=max_window)
        sample_rows = (
            await session.execute(
                select(ProbeSample)
                .where(
                    ProbeSample.target_id.in_(target_ids),
                    ProbeSample.worker_id.in_(workers),
                    ProbeSample.ts >= since,
                    ProbeSample.ts <= moment,
                )
                .order_by(ProbeSample.target_id, ProbeSample.worker_id, ProbeSample.ts)
            )
        ).scalars()
        samples_by_pair: dict[tuple[int, int], list[ProbeSample]] = defaultdict(list)
        for sample in sample_rows:
            samples_by_pair[(sample.target_id, sample.worker_id)].append(sample)

        baseline_rows = (
            await session.execute(
                select(TargetBaseline).where(
                    TargetBaseline.target_id.in_(target_ids),
                    TargetBaseline.worker_id.in_(workers),
                )
            )
        ).scalars()
        baselines = {
            (baseline.target_id, baseline.worker_id): baseline for baseline in baseline_rows
        }

        state_rows = (
            await session.execute(
                select(AlertRuleState).where(
                    AlertRuleState.rule_id.in_([rule.id for rule in rules]),
                    AlertRuleState.target_id.in_(target_ids),
                    AlertRuleState.worker_id.in_(workers),
                )
            )
        ).scalars()
        rule_states = {
            (state.rule_id, state.target_id, state.worker_id): state for state in state_rows
        }

        incident_rows = (
            await session.execute(
                select(AlertIncident).where(
                    AlertIncident.rule_id.in_([rule.id for rule in rules]),
                    AlertIncident.target_id.in_(target_ids),
                    AlertIncident.worker_id.in_(workers),
                    AlertIncident.resolved_at.is_(None),
                )
            )
        ).scalars()
        open_incidents = {incident.dedup_key: incident for incident in incident_rows}

        maintenance_rows = (
            await session.execute(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.starts_at <= moment,
                    MaintenanceWindow.ends_at > moment,
                )
            )
        ).scalars().all()
        maintenance_targets = {
            target.id
            for target in targets
            if any(
                maintenance_applies(window, target, target_scopes)
                for window in maintenance_rows
            )
        }

        event_rows = (
            await session.execute(
                select(
                    TargetHealthEvent.target_id,
                    TargetHealthEvent.worker_id,
                    func.count(),
                )
                .where(
                    TargetHealthEvent.target_id.in_(target_ids),
                    TargetHealthEvent.worker_id.in_(workers),
                    TargetHealthEvent.at >= moment - FLAP_WINDOW,
                    or_(
                        and_(
                            TargetHealthEvent.from_state == "up",
                            TargetHealthEvent.to_state.in_(("down", "degraded")),
                        ),
                        and_(
                            TargetHealthEvent.from_state.in_(("down", "degraded")),
                            TargetHealthEvent.to_state == "up",
                        ),
                    ),
                )
                .group_by(TargetHealthEvent.target_id, TargetHealthEvent.worker_id)
            )
        ).all()
        flap_counts = {(row[0], row[1]): int(row[2]) for row in event_rows}

        for target in targets:
            maintenance = target.id in maintenance_targets
            for worker_id in workers:
                pair = (target.id, worker_id)
                samples = samples_by_pair.get(pair, [])
                if not samples:
                    continue
                baseline = baselines.get(pair)
                flap_count = flap_counts.get(pair, 0)
                for rule in rules:
                    if not _rule_matches_target(rule, target.id, target_scopes):
                        continue
                    group_root = primary_root_group(
                        target_scopes.groups.get(target.id, frozenset()),
                        target_scopes.group_parents,
                    )
                    group_key = (
                        f"group:{group_root}:rule:{rule.id}:worker:{worker_id}"
                        if group_root is not None
                        else _group_key(target.id, moment)
                    )
                    outcome = await self._evaluate_rule(
                        session,
                        rule=rule,
                        target=target,
                        worker_id=worker_id,
                        samples=samples,
                        flap_count=flap_count,
                        baseline=baseline,
                        maintenance=maintenance,
                        group_key=group_key,
                        rule_states=rule_states,
                        open_incidents=open_incidents,
                        now=moment,
                    )
                    opened += outcome[0]
                    updated += outcome[1]
                    resolved += outcome[2]
                    suppressed += outcome[3]
                await self._update_health(
                    session,
                    target=target,
                    worker_id=worker_id,
                    samples=samples,
                    flap_count=flap_count,
                    now=moment,
                )
        return EvaluationReport(
            targets=len(targets),
            rules=len(rules),
            opened=opened,
            updated=updated,
            resolved=resolved,
            suppressed=suppressed,
            duration_seconds=time.perf_counter() - started,
        )

    async def _evaluate_rule(
        self,
        session: AsyncSession,
        *,
        rule: AlertRule,
        target: Target,
        worker_id: int,
        samples: list[ProbeSample],
        flap_count: int,
        baseline: TargetBaseline | None,
        maintenance: bool,
        group_key: str,
        rule_states: dict[tuple[int, int, int], AlertRuleState],
        open_incidents: dict[str, AlertIncident],
        now: datetime,
    ) -> tuple[int, int, int, int]:
        effective = effective_trigger(target, rule)
        metric = _metric(
            rule,
            samples,
            flap_count=flap_count,
            now=now,
            window_seconds=effective.window_seconds,
            min_samples=effective.min_samples,
        )
        if not metric.eligible or metric.value is None:
            return 0, 0, 0, 0

        state_key = (rule.id, target.id, worker_id)
        state = rule_states.get(state_key)
        if state is None:
            state = AlertRuleState(
                rule_id=rule.id,
                target_id=target.id,
                worker_id=worker_id,
            )
            session.add(state)
            rule_states[state_key] = state

        threshold = effective.threshold
        if effective.baseline_multiplier is not None and baseline is not None:
            threshold = max(threshold, effective.baseline_multiplier * baseline.p50_us)
        triggered = _compare(metric.value, rule.operator, threshold)
        if rule.metric == DOWN_RULE_METRIC:
            triggered = metric.value >= threshold or (
                _window_loss(samples, effective.window_seconds, now) >= 95
                and _window_count(samples, effective.window_seconds, now) >= 10
            )

        state.last_value = _decimal(metric.value)
        state.last_evaluated_at = now
        dedup_key = _dedup_key(rule.id, target.id, worker_id)
        incident = open_incidents.get(dedup_key)

        opened = updated = resolved = suppressed = 0
        if triggered:
            if state.condition_since is None:
                state.condition_since = now
            state.clear_since = None
            due = (
                rule.metric in {DOWN_RULE_METRIC, "flap_count_1h"}
                or (now - state.condition_since).total_seconds() >= effective.window_seconds
            )
            if incident is not None:
                self._update_incident(incident, metric, rule)
                incident.last_seen_at = now
                incident.group_key = incident.group_key or group_key
                updated += 1
                if maintenance:
                    incident.suppressed = True
                    incident.suppressed_by = None
                    suppressed += 1
                else:
                    await self._set_dependency_suppression(
                        session,
                        incident=incident,
                        target=target,
                        worker_id=worker_id,
                        rule=rule,
                        group_key=group_key,
                    )
                    if incident.suppressed:
                        suppressed += 1
            elif due and not maintenance:
                suppressed_by = await self._dependency_suppressor(
                    session, target_id=target.id, worker_id=worker_id
                )
                group_parent = (
                    None
                    if suppressed_by is not None
                    else _group_parent_incident(
                        open_incidents.values(),
                        group_key=group_key,
                        target_id=target.id,
                        worker_id=worker_id,
                    )
                )
                parent_id = (
                    await self._parent_incident_id(
                        session, target_id=suppressed_by, worker_id=worker_id
                    )
                    if suppressed_by is not None
                    else None if group_parent is None else group_parent.id
                )
                if group_parent is not None:
                    suppressed_by = group_parent.target_id
                incident = AlertIncident(
                    rule_id=rule.id,
                    target_id=target.id,
                    worker_id=worker_id,
                    state="firing",
                    opened_at=now,
                    last_seen_at=now,
                    dedup_key=dedup_key,
                    group_key=group_key,
                    parent_incident_id=parent_id,
                    peak_value=_decimal(metric.value),
                    last_value=_decimal(metric.value),
                    sample_count=metric.sample_count,
                    suppressed=suppressed_by is not None,
                    suppressed_by=suppressed_by,
                    escalation_tier=1 if rule.metric == "flap_count_1h" else 0,
                    next_escalation_at=_next_escalation(now, rule.severity),
                )
                session.add(incident)
                await session.flush()
                open_incidents[dedup_key] = incident
                if group_parent is not None:
                    incident.notification_state = "suppressed"
                else:
                    enqueue_initial_notifications(
                        session,
                        incident,
                        rule,
                        target,
                        value=metric.value,
                        threshold=threshold,
                    )
                opened += 1
                if suppressed_by is not None:
                    suppressed += 1
                elif self._auto_trace is not None:
                    try:
                        await self._auto_trace(target.id, worker_id, incident.id, rule.metric)
                    except Exception:
                        logger.exception("auto-trace trigger failed for target %s", target.id)
        else:
            state.condition_since = None
            clear_ok = True
            if rule.metric == DOWN_RULE_METRIC:
                clear_ok = metric.trailing_oks >= int(effective.threshold)
            if incident is not None:
                if not clear_ok:
                    state.clear_since = None
                else:
                    if state.clear_since is None:
                        state.clear_since = now
                    if (now - state.clear_since).total_seconds() >= rule.clear_window_seconds:
                        incident.state = "resolved"
                        incident.resolved_at = now
                        incident.next_escalation_at = None
                        incident.last_seen_at = now
                        incident.notification_state = "pending"
                        incident.recovery_summary = {
                            "last_value": _optional_float(incident.last_value),
                            "peak_value": _optional_float(incident.peak_value),
                            "sample_count": incident.sample_count,
                            "resolved_at": now.isoformat(),
                        }
                        enqueue_recovery_notification(session, incident, rule, target)
                        state.clear_since = None
                        resolved += 1
            else:
                state.clear_since = None

        if incident is not None and incident.state == "firing" and maintenance:
            incident.suppressed = True
            incident.suppressed_by = None
            suppressed += 1

        return opened, updated, resolved, suppressed

    @staticmethod
    def _update_incident(incident: AlertIncident, metric: Metric, rule: AlertRule) -> None:
        value = _decimal(metric.value)
        incident.last_value = value
        incident.sample_count = metric.sample_count
        if value is not None:
            if rule.operator in {"gt", "gte"}:
                incident.peak_value = (
                    value if incident.peak_value is None else max(incident.peak_value, value)
                )
            else:
                incident.peak_value = (
                    value if incident.peak_value is None else min(incident.peak_value, value)
                )

    async def _set_dependency_suppression(
        self,
        session: AsyncSession,
        *,
        incident: AlertIncident,
        target: Target,
        worker_id: int,
        rule: AlertRule,
        group_key: str,
    ) -> None:
        was_suppressed = incident.suppressed
        suppressed_by = await self._dependency_suppressor(
            session, target_id=target.id, worker_id=worker_id
        )
        parent_incident = (
            None
            if suppressed_by is not None
            else await _query_group_parent_incident(
                session,
                group_key=group_key,
                target_id=target.id,
                worker_id=worker_id,
            )
        )
        incident.suppressed = suppressed_by is not None or parent_incident is not None
        incident.suppressed_by = (
            suppressed_by
            if suppressed_by is not None
            else None if parent_incident is None else parent_incident.target_id
        )
        incident.parent_incident_id = (
            await self._parent_incident_id(
                session, target_id=suppressed_by, worker_id=worker_id
            )
            if suppressed_by is not None
            else None if parent_incident is None else parent_incident.id
        )
        if was_suppressed and not incident.suppressed:
            incident.escalation_tier = max(1, incident.escalation_tier + 1)
            incident.notification_state = "pending"
            enqueue_initial_notifications(
                session,
                incident,
                rule,
                target,
                value=_optional_float(incident.last_value),
                threshold=float(rule.threshold_value),
            )

    async def _parent_incident_id(
        self, session: AsyncSession, *, target_id: int | None, worker_id: int
    ) -> int | None:
        if target_id is None:
            return None
        return await session.scalar(
            select(AlertIncident.id)
            .where(
                AlertIncident.target_id == target_id,
                AlertIncident.worker_id == worker_id,
                AlertIncident.resolved_at.is_(None),
                AlertIncident.suppressed.is_(False),
            )
            .order_by(AlertIncident.opened_at.desc())
            .limit(1)
        )

    async def _dependency_suppressor(
        self, session: AsyncSession, *, target_id: int, worker_id: int
    ) -> int | None:
        upstream_ids = (
            (
                await session.execute(
                    select(TargetDependency.depends_on_target_id).where(
                        TargetDependency.target_id == target_id
                    )
                )
            )
            .scalars()
            .all()
        )
        if not upstream_ids:
            return None
        row = await session.execute(
            select(AlertIncident.target_id)
            .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
            .where(
                AlertIncident.target_id.in_(upstream_ids),
                AlertIncident.worker_id == worker_id,
                AlertIncident.state == "firing",
                AlertRule.metric == DOWN_RULE_METRIC,
            )
            .limit(1)
        )
        return row.scalar_one_or_none()

    async def _flap_count(
        self, session: AsyncSession, target_id: int, worker_id: int, now: datetime
    ) -> int:
        row = await session.scalar(
            select(func.count())
            .select_from(TargetHealthEvent)
            .where(
                TargetHealthEvent.target_id == target_id,
                TargetHealthEvent.worker_id == worker_id,
                TargetHealthEvent.at >= now - FLAP_WINDOW,
                or_(
                    and_(
                        TargetHealthEvent.from_state == "up",
                        TargetHealthEvent.to_state.in_(("down", "degraded")),
                    ),
                    and_(
                        TargetHealthEvent.from_state.in_(("down", "degraded")),
                        TargetHealthEvent.to_state == "up",
                    ),
                ),
            )
        )
        return int(row or 0)

    async def _update_health(
        self,
        session: AsyncSession,
        *,
        target: Target,
        worker_id: int,
        samples: list[ProbeSample],
        flap_count: int,
        now: datetime,
    ) -> None:
        incidents = (
            await session.execute(
                select(AlertIncident, AlertRule.metric)
                .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
                .where(
                    AlertIncident.target_id == target.id,
                    AlertIncident.worker_id == worker_id,
                    AlertIncident.state == "firing",
                )
            )
        ).all()
        has_down = any(metric == DOWN_RULE_METRIC for _incident, metric in incidents)
        if has_down:
            health = "down"
        elif incidents:
            health = "degraded"
        else:
            health = "up"

        state = await session.get(TargetState, (target.id, worker_id))
        previous = state.health_state if state is not None else "unknown"
        if state is None:
            state = TargetState(
                target_id=target.id,
                worker_id=worker_id,
                health_state=health,
                state_since=now,
            )
            session.add(state)
        elif state.health_state != health:
            state.health_state = health
            state.state_since = now
            session.add(
                TargetHealthEvent(
                    target_id=target.id,
                    worker_id=worker_id,
                    from_state=previous,
                    to_state=health,
                    at=now,
                    reason="alert-evaluator",
                )
            )

        latest = samples[-1] if samples else None
        state.last_sample_at = latest.ts if latest is not None else state.last_sample_at
        state.last_rtt_us = latest.rtt_us if latest is not None else state.last_rtt_us
        state.current_loss_streak = _trailing_losses(samples)
        state.flap_count_1h = flap_count
        state.updated_at = now


def _metric(
    rule: AlertRule,
    samples: list[ProbeSample],
    *,
    flap_count: int,
    now: datetime,
    window_seconds: int | None = None,
    min_samples: int | None = None,
) -> Metric:
    seconds = window_seconds if window_seconds is not None else rule.window_seconds
    minimum = min_samples if min_samples is not None else rule.min_samples
    window = _window(samples, seconds, now)
    if rule.metric == DOWN_RULE_METRIC:
        trailing = _trailing_losses(samples)
        return Metric(
            value=float(trailing),
            sample_count=len(window),
            eligible=len(window) >= minimum,
            trailing_oks=_trailing_oks(samples),
        )

    if rule.metric == "flap_count_1h":
        return Metric(
            value=float(flap_count),
            sample_count=flap_count,
            eligible=True,
        )

    sent = len(window)
    successes = [
        sample.rtt_us for sample in window if sample.status == 0 and sample.rtt_us is not None
    ]
    if rule.metric == "loss_pct":
        if sent < minimum:
            return Metric(None, sent, False)
        loss = (sent - len(successes)) / sent * 100.0
        return Metric(loss, sent, True)

    if rule.metric == "rtt_p95_us":
        if len(successes) < minimum:
            return Metric(None, len(successes), False)
        return Metric(_percentile(successes, 0.95), len(successes), True)

    if rule.metric == "jitter_us":
        if len(successes) < max(2, minimum):
            return Metric(None, len(successes), False)
        value = _jitter(successes)
        return Metric(value, len(successes), True)

    return Metric(None, sent, False)


def _window(samples: list[ProbeSample], seconds: int, now: datetime) -> list[ProbeSample]:
    cutoff = now - timedelta(seconds=seconds)
    return [sample for sample in samples if cutoff <= sample.ts <= now]


def _window_count(samples: list[ProbeSample], seconds: int, now: datetime) -> int:
    return len(_window(samples, seconds, now))


def _window_loss(samples: list[ProbeSample], seconds: int, now: datetime) -> float:
    window = _window(samples, seconds, now)
    if not window:
        return 0.0
    ok = sum(1 for sample in window if sample.status == 0)
    return (len(window) - ok) / len(window) * 100.0


def _trailing_losses(samples: list[ProbeSample]) -> int:
    count = 0
    for sample in reversed(samples):
        if sample.status == 0:
            break
        count += 1
    return count


def _trailing_oks(samples: list[ProbeSample]) -> int:
    count = 0
    for sample in reversed(samples):
        if sample.status != 0:
            break
        count += 1
    return count


def _percentile(values: list[int], fraction: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _jitter(values: list[int]) -> float:
    differences = [abs(right - left) for left, right in pairwise(values)]
    return sum(differences) / len(differences) if differences else 0.0


def _compare(value: float, operator: str, threshold: float) -> bool:
    if operator == "gt":
        return value > threshold
    if operator == "gte":
        return value >= threshold
    if operator == "lt":
        return value < threshold
    return value <= threshold


def _decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(value, 3)))


def _dedup_key(rule_id: int, target_id: int, worker_id: int) -> str:
    return f"{rule_id}:{target_id}:{worker_id}"


def _group_key(target_id: int, now: datetime) -> str:
    bucket = int(now.timestamp()) // 120
    return f"target:{target_id}:{bucket}"


def _rule_matches_target(rule: AlertRule, target_id: int, scopes: TargetScopes) -> bool:
    return alert_scope_matches(rule.group_id, rule.site_id, target_id, scopes)


def _group_parent_incident(
    incidents: Iterable[AlertIncident],
    *,
    group_key: str,
    target_id: int,
    worker_id: int,
) -> AlertIncident | None:
    candidates = sorted(
        (
            incident
            for incident in incidents
            if incident.group_key == group_key
            and incident.target_id != target_id
            and incident.worker_id == worker_id
            and incident.state == "firing"
            and not incident.suppressed
        ),
        key=lambda incident: (incident.opened_at, incident.id),
    )
    return candidates[0] if candidates else None


async def _query_group_parent_incident(
    session: AsyncSession,
    *,
    group_key: str,
    target_id: int,
    worker_id: int,
) -> AlertIncident | None:
    return await session.scalar(
        select(AlertIncident)
        .where(
            AlertIncident.group_key == group_key,
            AlertIncident.target_id != target_id,
            AlertIncident.worker_id == worker_id,
            AlertIncident.state == "firing",
            AlertIncident.resolved_at.is_(None),
            AlertIncident.suppressed.is_(False),
        )
        .order_by(AlertIncident.opened_at, AlertIncident.id)
        .limit(1)
    )


def _next_escalation(now: datetime, severity: str) -> datetime:
    delay = 10 if severity == "critical" else 15
    return now + timedelta(minutes=delay)


def _optional_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


__all__ = ["AlertEvaluator", "EvaluationReport"]
