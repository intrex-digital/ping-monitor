"""Create and update alert rules, maintenance windows, and dependency edges."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    DeviceGroup,
    MaintenanceWindow,
    ProbeSample,
    ProbeWorker,
    Site,
    Target,
    TargetBaseline,
    TargetDependency,
)
from app.monitor.alerts import (
    DOWN_RULE_METRIC,
    AlertEvaluator,
    _compare,
    _metric,
    _window_count,
    _window_loss,
)
from app.monitor.tuning import effective_trigger
from app.schemas.alert_config import (
    AlertRuleUpdate,
    AlertRuleWrite,
    MaintenanceWindowUpdate,
    MaintenanceWindowWrite,
    RuleTestRead,
)


class AlertConfigError(Exception):
    """A requested configuration change could not be applied."""


class AlertConfigNotFoundError(AlertConfigError):
    pass


class AlertConfigConflictError(AlertConfigError):
    pass


class AlertConfigInvalidError(AlertConfigError):
    pass


class AlertConfigService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create_rule(self, payload: AlertRuleWrite) -> AlertRule:
        values = _rule_values(payload)
        _reject_service_check_rule_name(str(values["name"]))
        async with session_scope(self._session_factory) as session:
            await _validate_scope_ids(session, values.get("group_id"), values.get("site_id"))
            rule = AlertRule(**values)
            session.add(rule)
            await _flush_conflict(session, "a rule with that name already exists")
            await session.refresh(rule)
            return rule

    async def update_rule(self, rule_id: int, changes: AlertRuleUpdate) -> AlertRule:
        async with session_scope(self._session_factory) as session:
            rule = await session.get(AlertRule, rule_id)
            if rule is None:
                raise AlertConfigNotFoundError(f"alert rule {rule_id} does not exist")
            _reject_system_rule(rule)
            merged = {
                "name": rule.name,
                "metric": rule.metric,
                "operator": rule.operator,
                "threshold_value": float(rule.threshold_value),
                "baseline_multiplier": (
                    None if rule.baseline_multiplier is None else float(rule.baseline_multiplier)
                ),
                "window_seconds": rule.window_seconds,
                "min_samples": rule.min_samples,
                "clear_window_seconds": rule.clear_window_seconds,
                "severity": rule.severity,
                "enabled": rule.enabled,
                "description": rule.description,
                "group_id": rule.group_id,
                "site_id": rule.site_id,
            }
            merged.update(changes.model_dump(exclude_unset=True))
            try:
                validated = AlertRuleWrite.model_validate(merged)
            except ValidationError as error:
                raise AlertConfigInvalidError(str(error)) from error
            _reject_service_check_rule_name(validated.name)
            values = _rule_values(validated)
            await _validate_scope_ids(session, values.get("group_id"), values.get("site_id"))
            for key, value in values.items():
                setattr(rule, key, value)
            rule.updated_at = datetime.now(UTC)
            await _flush_conflict(session, "a rule with that name already exists")
            await session.refresh(rule)
            return rule

    async def copy_rule(self, rule_id: int, name: str | None = None) -> AlertRule:
        async with session_scope(self._session_factory) as session:
            rule = await session.get(AlertRule, rule_id)
            if rule is None:
                raise AlertConfigNotFoundError(f"alert rule {rule_id} does not exist")
            _reject_system_rule(rule)
            chosen_name = (
                name.strip() if name is not None else await _available_copy_name(session, rule.name)
            )
            if not chosen_name:
                raise AlertConfigInvalidError("Enter a name for the copied rule")
            _reject_service_check_rule_name(chosen_name)
            copy = AlertRule(
                name=chosen_name,
                metric=rule.metric,
                operator=rule.operator,
                threshold_value=rule.threshold_value,
                baseline_multiplier=rule.baseline_multiplier,
                window_seconds=rule.window_seconds,
                min_samples=rule.min_samples,
                clear_window_seconds=rule.clear_window_seconds,
                severity=rule.severity,
                enabled=False,
                description=rule.description,
                group_id=rule.group_id,
                site_id=rule.site_id,
            )
            session.add(copy)
            await _flush_conflict(session, "a rule with that name already exists")
            await session.refresh(copy)
            return copy

    async def delete_rule(self, rule_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            rule = await session.get(AlertRule, rule_id)
            if rule is None:
                raise AlertConfigNotFoundError(f"alert rule {rule_id} does not exist")
            _reject_system_rule(rule)
            incident_count = int(
                await session.scalar(
                    select(func.count())
                    .select_from(AlertIncident)
                    .where(AlertIncident.rule_id == rule_id)
                )
                or 0
            )
            if incident_count:
                raise AlertConfigConflictError(
                    "This rule has incident history; disable it instead of deleting it"
                )
            await session.delete(rule)

    async def test_rule(self, rule_id: int, target_id: int, *, now: datetime) -> RuleTestRead:
        async with session_scope(self._session_factory) as session:
            rule = await session.get(AlertRule, rule_id)
            if rule is None:
                raise AlertConfigNotFoundError(f"alert rule {rule_id} does not exist")
            _reject_system_rule(rule)
            target = await session.get(Target, target_id)
            if target is None:
                raise AlertConfigNotFoundError(f"target {target_id} does not exist")
            worker_id = await session.scalar(
                select(ProbeWorker.id)
                .where(ProbeWorker.status == "active")
                .order_by(ProbeWorker.id)
                .limit(1)
            )
            worker_id = int(worker_id or 1)
            effective = effective_trigger(target, rule)
            cutoff = now - timedelta(seconds=max(effective.window_seconds, 300))
            samples = list(
                (
                    await session.execute(
                        select(ProbeSample)
                        .where(
                            ProbeSample.target_id == target_id,
                            ProbeSample.worker_id == worker_id,
                            ProbeSample.ts >= cutoff,
                            ProbeSample.ts <= now,
                        )
                        .order_by(ProbeSample.ts)
                    )
                ).scalars()
            )
            baseline = await session.get(TargetBaseline, (target_id, worker_id))
            flap_count = await AlertEvaluator()._flap_count(session, target_id, worker_id, now)
            metric = _metric(
                rule,
                samples,
                flap_count=flap_count,
                now=now,
                window_seconds=effective.window_seconds,
                min_samples=effective.min_samples,
            )
            threshold = effective.threshold
            if effective.baseline_multiplier is not None and baseline is not None:
                threshold = max(threshold, effective.baseline_multiplier * baseline.p50_us)
            triggered = False
            if metric.eligible and metric.value is not None:
                triggered = _compare(metric.value, rule.operator, threshold)
                if rule.metric == DOWN_RULE_METRIC:
                    triggered = metric.value >= threshold or (
                        _window_loss(samples, effective.window_seconds, now) >= 95
                        and _window_count(samples, effective.window_seconds, now) >= 10
                    )
            return RuleTestRead(
                target_id=target_id,
                eligible=metric.eligible,
                triggered=triggered,
                value=metric.value,
                threshold=threshold,
                sample_count=metric.sample_count,
            )

    async def maintenance_windows(self) -> list[MaintenanceWindow]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(MaintenanceWindow).order_by(MaintenanceWindow.starts_at.desc())
                    )
                ).scalars()
            )

    async def create_maintenance(self, payload: MaintenanceWindowWrite) -> MaintenanceWindow:
        async with session_scope(self._session_factory) as session:
            await _validate_maintenance_scope(session, payload)
            window = MaintenanceWindow(
                name=payload.name,
                starts_at=payload.starts_at.astimezone(UTC),
                ends_at=payload.ends_at.astimezone(UTC),
                target_id=payload.target_id,
                site=_clean(payload.site),
                site_id=payload.site_id,
                group_id=payload.group_id,
            )
            session.add(window)
            await session.flush()
            await session.refresh(window)
            return window

    async def update_maintenance(
        self, window_id: int, changes: MaintenanceWindowUpdate
    ) -> MaintenanceWindow:
        async with session_scope(self._session_factory) as session:
            window = await session.get(MaintenanceWindow, window_id)
            if window is None:
                raise AlertConfigNotFoundError(f"maintenance window {window_id} does not exist")
            values = changes.model_dump(exclude_unset=True)
            name = values.get("name", window.name)
            starts_at = values.get("starts_at", window.starts_at)
            ends_at = values.get("ends_at", window.ends_at)
            target_id = values.get("target_id", window.target_id)
            site = values.get("site", window.site)
            site_id = values.get("site_id", window.site_id)
            group_id = values.get("group_id", window.group_id)
            try:
                checked = MaintenanceWindowWrite.model_validate(
                    {
                        "name": name,
                        "starts_at": starts_at,
                        "ends_at": ends_at,
                        "target_id": target_id,
                        "site": site,
                        "site_id": site_id,
                        "group_id": group_id,
                    }
                )
            except ValueError as error:
                raise AlertConfigInvalidError(str(error)) from error
            await _validate_maintenance_scope(session, checked)
            window.name = checked.name
            window.starts_at = checked.starts_at.astimezone(UTC)
            window.ends_at = checked.ends_at.astimezone(UTC)
            window.target_id = checked.target_id
            window.site = _clean(checked.site)
            window.site_id = checked.site_id
            window.group_id = checked.group_id
            await session.flush()
            await session.refresh(window)
            return window

    async def delete_maintenance(self, window_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            window = await session.get(MaintenanceWindow, window_id)
            if window is None:
                raise AlertConfigNotFoundError(f"maintenance window {window_id} does not exist")
            await session.delete(window)

    async def dependencies(self, target_id: int) -> list[tuple[TargetDependency, Target]]:
        async with session_scope(self._session_factory) as session:
            if await session.get(Target, target_id) is None:
                raise AlertConfigNotFoundError(f"target {target_id} does not exist")
            rows = (
                await session.execute(
                    select(TargetDependency, Target)
                    .join(Target, Target.id == TargetDependency.depends_on_target_id)
                    .where(TargetDependency.target_id == target_id)
                    .order_by(Target.name, Target.id)
                )
            ).all()
            return [(row[0], row[1]) for row in rows]

    async def add_dependency(self, target_id: int, depends_on_target_id: int) -> TargetDependency:
        if target_id == depends_on_target_id:
            raise AlertConfigInvalidError("A target cannot depend on itself")
        async with session_scope(self._session_factory) as session:
            existing = set(
                (
                    await session.execute(
                        select(Target.id).where(Target.id.in_((target_id, depends_on_target_id)))
                    )
                ).scalars()
            )
            missing = {target_id, depends_on_target_id} - existing
            if missing:
                raise AlertConfigNotFoundError(f"target {min(missing)} does not exist")
            edge_rows = (
                await session.execute(
                    select(TargetDependency.target_id, TargetDependency.depends_on_target_id)
                )
            ).all()
            edges = [(int(row[0]), int(row[1])) for row in edge_rows]
            if _would_create_dependency_cycle(target_id, depends_on_target_id, edges):
                raise AlertConfigConflictError("This dependency would create a cycle")
            edge = TargetDependency(target_id=target_id, depends_on_target_id=depends_on_target_id)
            session.add(edge)
            try:
                await session.flush()
            except IntegrityError as error:
                raise AlertConfigConflictError("That dependency already exists") from error
            return edge

    async def remove_dependency(self, target_id: int, depends_on_target_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            removed_target_id = await session.scalar(
                delete(TargetDependency)
                .where(
                    TargetDependency.target_id == target_id,
                    TargetDependency.depends_on_target_id == depends_on_target_id,
                )
                .returning(TargetDependency.target_id)
            )
            if removed_target_id is None:
                raise AlertConfigNotFoundError("That dependency does not exist")


def _reject_service_check_rule_name(name: str) -> None:
    if name.startswith("service-check:"):
        raise AlertConfigInvalidError("that alert rule name is reserved for service checks")


def _reject_system_rule(rule: AlertRule) -> None:
    if rule.name.startswith("service-check:"):
        raise AlertConfigNotFoundError("alert rule does not exist")


def _rule_values(payload: AlertRuleWrite) -> dict[str, object]:
    values = payload.model_dump()
    values["threshold_value"] = Decimal(str(payload.threshold_value))
    values["baseline_multiplier"] = (
        None if payload.baseline_multiplier is None else Decimal(str(payload.baseline_multiplier))
    )
    return values


async def _flush_conflict(session: AsyncSession, message: str) -> None:
    try:
        await session.flush()
    except IntegrityError as error:
        raise AlertConfigConflictError(message) from error


async def _available_copy_name(session: AsyncSession, name: str) -> str:
    suffix = 1
    while True:
        label = "copy" if suffix == 1 else f"copy {suffix}"
        candidate = f"{name[: 120 - len(label) - 3]} ({label})"
        exists = await session.scalar(select(AlertRule.id).where(AlertRule.name == candidate))
        if exists is None:
            return candidate
        suffix += 1


def _clean(value: str | None) -> str | None:
    return value.strip() if value is not None and value.strip() else None


async def _validate_scope_ids(
    session: AsyncSession, group_id: int | None, site_id: int | None
) -> None:
    if group_id is not None and await session.get(DeviceGroup, group_id) is None:
        raise AlertConfigNotFoundError(f"group {group_id} does not exist")
    if site_id is not None and await session.get(Site, site_id) is None:
        raise AlertConfigNotFoundError(f"site {site_id} does not exist")


async def _validate_maintenance_scope(
    session: AsyncSession, payload: MaintenanceWindowWrite
) -> None:
    if payload.target_id is not None and await session.get(Target, payload.target_id) is None:
        raise AlertConfigNotFoundError(f"target {payload.target_id} does not exist")
    await _validate_scope_ids(session, payload.group_id, payload.site_id)


def _would_create_dependency_cycle(
    target_id: int,
    depends_on_target_id: int,
    edges: list[tuple[int, int]] | tuple[tuple[int, int], ...],
) -> bool:
    upstreams: dict[int, list[int]] = defaultdict(list)
    for downstream, upstream in edges:
        upstreams[downstream].append(upstream)
    pending = deque([depends_on_target_id])
    visited: set[int] = set()
    while pending:
        current = pending.popleft()
        if current == target_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(upstreams[current])
    return False


__all__ = [
    "AlertConfigConflictError",
    "AlertConfigError",
    "AlertConfigInvalidError",
    "AlertConfigNotFoundError",
    "AlertConfigService",
    "_would_create_dependency_cycle",
]
