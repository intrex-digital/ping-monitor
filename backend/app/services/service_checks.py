"""Configuration, execution and incident lifecycle for service checks."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import session_scope
from app.models import (
    AlertIncident,
    AlertRule,
    MaintenanceWindow,
    ProbeWorker,
    ServiceCheck,
    ServiceCheckResult,
    ServiceCheckRollup,
    Target,
    TargetDependency,
)
from app.network.service_checks import ServiceCheckOutcome, run_service_check
from app.schemas.service_checks import ServiceCheckCreate, validate_check_config
from app.services.notifications import enqueue_initial_notifications, enqueue_recovery_notification
from app.services.scope import (
    TargetScopes,
    load_target_scopes,
    maintenance_applies,
    primary_root_group,
)

logger = logging.getLogger(__name__)
SERVICE_CHECK_RETENTION_DAYS = 90
_CHECK_NOT_FOUND = "service check does not exist"


class ServiceCheckError(Exception):
    """A service check operation was refused."""


class ServiceCheckNotFoundError(ServiceCheckError):
    pass


class ServiceCheckConflictError(ServiceCheckError):
    pass


class ServiceCheckInvalidError(ServiceCheckError):
    pass


@dataclass(frozen=True, slots=True)
class ServiceCheckSnapshot:
    id: int
    target_id: int
    name: str
    kind: str
    config: dict[str, object]
    interval_seconds: int
    target_host: str


class ServiceCheckService:
    """Persist checks/results and send state transitions through the alert outbox."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._settings = get_settings()

    def apply_external_http_checks(self, enabled: bool) -> None:
        """Compatibility wrapper for callers that only change the HTTP policy."""
        self.apply_service_check_settings(
            external_http_checks=enabled,
            external_lookups=self._settings.external_lookups,
            dns_resolver=self._settings.dns_resolver or "",
            dns_resolver_secondary=self._settings.dns_resolver_secondary or "",
        )

    def apply_service_check_settings(
        self,
        *,
        external_http_checks: bool,
        external_lookups: bool,
        dns_resolver: str,
        dns_resolver_secondary: str,
    ) -> None:
        """Apply live policy and resolver settings to manual and scheduled checks."""
        self._settings = replace(
            self._settings,
            external_http_checks=external_http_checks,
            external_lookups=external_lookups,
            dns_resolver=dns_resolver.strip() or None,
            dns_resolver_secondary=dns_resolver_secondary.strip() or None,
        )

    async def list_checks(self, target_id: int | None = None) -> list[ServiceCheck]:
        async with session_scope(self._session_factory) as session:
            statement = select(ServiceCheck).order_by(ServiceCheck.target_id, ServiceCheck.id)
            if target_id is not None:
                statement = statement.where(ServiceCheck.target_id == target_id)
            return list((await session.execute(statement)).scalars())

    async def create(self, payload: ServiceCheckCreate) -> ServiceCheck:
        async with session_scope(self._session_factory) as session:
            if await session.get(Target, payload.target_id) is None:
                raise ServiceCheckNotFoundError("target does not exist")
            row = ServiceCheck(
                target_id=payload.target_id,
                name=payload.name.strip(),
                kind=payload.kind,
                config_json=payload.config,
                interval_seconds=payload.interval_seconds,
                enabled=payload.enabled,
                next_run_at=datetime.now(UTC) if payload.enabled else None,
            )
            session.add(row)
            try:
                await session.flush()
            except IntegrityError as error:
                raise ServiceCheckConflictError("the service check could not be created") from error
            await session.refresh(row)
            return row

    async def update(self, check_id: int, changes: dict[str, Any]) -> ServiceCheck:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ServiceCheck, check_id)
            if row is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            if "config" in changes:
                try:
                    changes["config_json"] = validate_check_config(row.kind, changes.pop("config"))
                except ValueError as error:
                    raise ServiceCheckInvalidError(str(error)) from error
            for key, value in changes.items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            if "enabled" in changes:
                row.next_run_at = datetime.now(UTC) if row.enabled else None
                if not row.enabled:
                    incident = await self._open_incident(session, check_id)
                    if incident is not None:
                        await self._resolve_incident(session, incident, datetime.now(UTC))
            await session.flush()
            await session.refresh(row)
            return row

    async def delete(self, check_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(ServiceCheck, check_id)
            if row is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            incident = await self._open_incident(session, check_id)
            if incident is not None:
                await self._resolve_incident(session, incident, datetime.now(UTC))
            await session.delete(row)

    async def results(self, check_id: int, *, limit: int = 100) -> list[ServiceCheckResult]:
        async with session_scope(self._session_factory) as session:
            if await session.get(ServiceCheck, check_id) is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            rows = (
                await session.execute(
                    select(ServiceCheckResult)
                    .where(ServiceCheckResult.check_id == check_id)
                    .order_by(ServiceCheckResult.checked_at.desc())
                    .limit(limit)
                )
            ).scalars()
            return list(rows)

    async def rollups(self, check_id: int, *, hours: int = 24) -> list[ServiceCheckRollup]:
        async with session_scope(self._session_factory) as session:
            if await session.get(ServiceCheck, check_id) is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            since = datetime.now(UTC) - timedelta(hours=hours)
            rows = await session.execute(
                select(ServiceCheckRollup)
                .where(
                    ServiceCheckRollup.check_id == check_id,
                    ServiceCheckRollup.bucket_start >= since,
                )
                .order_by(ServiceCheckRollup.bucket_start)
            )
            return list(rows.scalars())

    async def run(self, check_id: int) -> ServiceCheckResult:
        async with session_scope(self._session_factory) as session:
            check = await session.get(ServiceCheck, check_id)
            if check is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            target = await session.get(Target, check.target_id)
            if target is None:
                raise ServiceCheckNotFoundError("target does not exist")
            snapshot = ServiceCheckSnapshot(
                id=check.id,
                target_id=check.target_id,
                name=check.name,
                kind=check.kind,
                config=dict(check.config_json),
                interval_seconds=check.interval_seconds,
                target_host=target.host_or_ip,
            )

        started = time.perf_counter()
        outcome = await asyncio.to_thread(
            run_service_check,
            snapshot.kind,
            snapshot.config,
            snapshot.target_host,
            settings=self._settings,
        )
        elapsed_ms = max(0, round((time.perf_counter() - started) * 1000))
        return await self._record(snapshot, outcome, elapsed_ms)

    async def claim_due(self, *, limit: int = 64) -> list[int]:
        """Advance due times before returning ids so overlapping ticks cannot duplicate runs."""
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            rows = (
                (
                    await session.execute(
                        select(ServiceCheck)
                        .join(Target, Target.id == ServiceCheck.target_id)
                        .where(
                            ServiceCheck.enabled.is_(True),
                            Target.enabled.is_(True),
                            (
                                ServiceCheck.next_run_at.is_(None)
                                | (ServiceCheck.next_run_at <= now)
                            ),
                        )
                        .order_by(ServiceCheck.next_run_at, ServiceCheck.id)
                        .limit(limit)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                row.next_run_at = now + timedelta(seconds=row.interval_seconds)
            return [row.id for row in rows]

    async def _record(
        self, snapshot: ServiceCheckSnapshot, outcome: ServiceCheckOutcome, duration_ms: int
    ) -> ServiceCheckResult:
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            check = await session.scalar(
                select(ServiceCheck).where(ServiceCheck.id == snapshot.id).with_for_update()
            )
            target = await session.get(Target, snapshot.target_id)
            if check is None or target is None:
                raise ServiceCheckNotFoundError(_CHECK_NOT_FOUND)
            result = ServiceCheckResult(
                check_id=check.id,
                target_id=target.id,
                checked_at=now,
                ok=outcome.ok,
                duration_ms=duration_ms,
                status=outcome.status,
                details_json=outcome.details,
                error_detail=outcome.error,
            )
            session.add(result)
            check.last_run_at = now
            if check.enabled:
                check.next_run_at = now + timedelta(seconds=check.interval_seconds)
            await session.flush()
            worker = (
                await session.execute(select(ProbeWorker).order_by(ProbeWorker.id).limit(1))
            ).scalar_one_or_none()
            if worker is None:
                worker = ProbeWorker(
                    name="local",
                    region_or_site="local",
                    status="active",
                    last_heartbeat_at=now,
                )
                session.add(worker)
                await session.flush()
            bucket = now.replace(minute=0, second=0, microsecond=0)
            statement = insert(ServiceCheckRollup).values(
                check_id=check.id,
                target_id=target.id,
                bucket_start=bucket,
                sent_count=1,
                ok_count=int(outcome.ok),
                total_duration_ms=duration_ms,
                max_duration_ms=duration_ms,
            )
            statement = statement.on_conflict_do_update(
                index_elements=[
                    ServiceCheckRollup.check_id,
                    ServiceCheckRollup.bucket_start,
                ],
                set_={
                    "sent_count": ServiceCheckRollup.sent_count + 1,
                    "ok_count": ServiceCheckRollup.ok_count + int(outcome.ok),
                    "total_duration_ms": ServiceCheckRollup.total_duration_ms + duration_ms,
                    "max_duration_ms": func.greatest(
                        ServiceCheckRollup.max_duration_ms, duration_ms
                    ),
                },
            )
            await session.execute(statement)
            await self._sync_incident(
                session,
                check,
                target,
                outcome,
                worker.id,
                now,
            )
            await session.refresh(result)
            return result

    async def _sync_incident(
        self,
        session: AsyncSession,
        check: ServiceCheck,
        target: Target,
        outcome: ServiceCheckOutcome,
        worker_id: int,
        now: datetime,
    ) -> None:
        is_alerting = not outcome.ok or outcome.severity is not None
        incident = await self._open_incident(session, check.id)
        rule = await self._system_rule(session, check)
        rule.severity = outcome.severity or "warning"
        rule.description = (outcome.error or outcome.status)[:1000]
        scopes = await load_target_scopes(session, [target])
        root_group = primary_root_group(
            scopes.groups.get(target.id, frozenset()),
            scopes.group_parents,
        )
        group_key = (
            f"group:{root_group}:service-check:{check.kind}"
            if root_group is not None
            else f"target:{target.id}:service-check:{check.id}"
        )
        suppressed, suppressed_by, parent_incident_id = await self._suppression(
            session, target, worker_id, group_key, scopes, now
        )

        if is_alerting:
            if incident is None:
                incident = AlertIncident(
                    rule_id=rule.id,
                    target_id=target.id,
                    worker_id=worker_id,
                    state="firing",
                    opened_at=now,
                    resolved_at=None,
                    peak_value=Decimal(1),
                    last_value=Decimal(1),
                    sample_count=1,
                    suppressed=suppressed,
                    suppressed_by=suppressed_by,
                    dedup_key=f"service-check:{check.id}",
                    group_key=group_key,
                    parent_incident_id=parent_incident_id,
                    last_seen_at=now,
                )
                session.add(incident)
                await session.flush()
                incident.escalation_tier = self._alert_tier(outcome)
                if suppressed_by is not None:
                    incident.notification_state = "suppressed"
                else:
                    enqueue_initial_notifications(
                        session, incident, rule, target, value=1.0, threshold=1.0
                    )
            else:
                was_suppressed = incident.suppressed
                incident.last_seen_at = now
                incident.last_value = Decimal(1)
                incident.sample_count += 1
                incident.suppressed = suppressed
                incident.suppressed_by = suppressed_by
                incident.parent_incident_id = parent_incident_id
                tier = self._alert_tier(outcome)
                if was_suppressed and not suppressed:
                    tier = max(tier, incident.escalation_tier + 1)
                if tier > incident.escalation_tier:
                    incident.escalation_tier = tier
                    incident.notification_state = "pending"
                    enqueue_initial_notifications(
                        session, incident, rule, target, value=1.0, threshold=1.0
                    )
        elif incident is not None:
            await self._resolve_incident(session, incident, now, rule=rule, target=target)

    @staticmethod
    async def _suppression(
        session: AsyncSession,
        target: Target,
        worker_id: int,
        group_key: str,
        scopes: TargetScopes,
        now: datetime,
    ) -> tuple[bool, int | None, int | None]:
        active_windows = (
            await session.execute(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.starts_at <= now,
                    MaintenanceWindow.ends_at > now,
                )
            )
        ).scalars()
        if any(maintenance_applies(window, target, scopes) for window in active_windows):
            return True, None, None

        upstream_ids = (
            await session.execute(
                select(TargetDependency.depends_on_target_id).where(
                    TargetDependency.target_id == target.id
                )
            )
        ).scalars().all()
        if upstream_ids:
            upstream_incident = await session.execute(
                select(AlertIncident.target_id, AlertIncident.id)
                .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
                .where(
                    AlertIncident.target_id.in_(upstream_ids),
                    AlertIncident.worker_id == worker_id,
                    AlertIncident.state == "firing",
                    AlertIncident.suppressed.is_(False),
                    AlertRule.metric == "consecutive_timeouts",
                )
                .order_by(AlertIncident.opened_at.desc())
                .limit(1)
            )
            row = upstream_incident.first()
            if row is not None:
                return True, row[0], row[1]

        group_incident = await session.execute(
            select(AlertIncident.target_id, AlertIncident.id)
            .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
            .where(
                AlertIncident.group_key == group_key,
                AlertIncident.target_id != target.id,
                AlertIncident.worker_id == worker_id,
                AlertIncident.state == "firing",
                AlertIncident.suppressed.is_(False),
                AlertRule.metric == "service_check_failure",
            )
            .order_by(AlertIncident.opened_at, AlertIncident.id)
            .limit(1)
        )
        row = group_incident.first()
        return (False, None, None) if row is None else (True, row[0], row[1])

    @staticmethod
    def _alert_tier(outcome: ServiceCheckOutcome) -> int:
        warning_window = outcome.details.get("warning_window")
        if warning_window == 7:
            return 3
        if warning_window == 14:
            return 2
        if warning_window == 30:
            return 1
        return 1 if outcome.severity == "critical" else 0

    @staticmethod
    async def _open_incident(session: AsyncSession, check_id: int) -> AlertIncident | None:
        result = await session.execute(
            select(AlertIncident).where(
                AlertIncident.dedup_key == f"service-check:{check_id}",
                AlertIncident.resolved_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def _system_rule(session: AsyncSession, check: ServiceCheck) -> AlertRule:
        name = f"service-check:{check.id}:{check.name[:80]}"
        result = await session.execute(
            select(AlertRule).where(AlertRule.name.like(f"service-check:{check.id}:%"))
        )
        rule = result.scalar_one_or_none()
        if rule is None:
            rule = AlertRule(
                name=name,
                metric="service_check_failure",
                operator="gte",
                threshold_value=Decimal(1),
                baseline_multiplier=None,
                window_seconds=10,
                min_samples=1,
                clear_window_seconds=10,
                severity="warning",
                enabled=False,
                description=check.name,
            )
            session.add(rule)
            await session.flush()
        else:
            rule.name = name
        return rule

    @staticmethod
    async def _resolve_incident(
        session: AsyncSession,
        incident: AlertIncident,
        now: datetime,
        *,
        rule: AlertRule | None = None,
        target: Target | None = None,
    ) -> None:
        if rule is None:
            rule = await session.get(AlertRule, incident.rule_id)
        if target is None:
            target = await session.get(Target, incident.target_id)
        incident.state = "resolved"
        incident.resolved_at = now
        incident.last_seen_at = now
        if rule is not None and target is not None:
            enqueue_recovery_notification(session, incident, rule, target)

    async def delete_expired_data(
        self, *, now: datetime | None = None
    ) -> tuple[int, int]:
        from sqlalchemy import delete

        moment = (now or datetime.now(UTC)).astimezone(UTC)
        cutoff = moment - timedelta(days=SERVICE_CHECK_RETENTION_DAYS)
        async with session_scope(self._session_factory) as session:
            results = await session.execute(
                delete(ServiceCheckResult).where(ServiceCheckResult.checked_at < cutoff)
            )
            rollups = await session.execute(
                delete(ServiceCheckRollup).where(ServiceCheckRollup.bucket_start < cutoff)
            )
            return (
                int(getattr(results, "rowcount", 0) or 0),
                int(getattr(rollups, "rowcount", 0) or 0),
            )


class ServiceCheckRunner:
    """Poll due checks and execute them with a bounded concurrency limit."""

    def __init__(
        self,
        service: ServiceCheckService,
        *,
        tick_seconds: float = 1.0,
        concurrency: int = 16,
    ) -> None:
        if tick_seconds <= 0 or concurrency < 1:
            raise ValueError("service check runner limits must be positive")
        self._service = service
        self._tick_seconds = tick_seconds
        self._concurrency = concurrency
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._in_flight = 0
        self._last_error: str | None = None
        self._last_run_at: datetime | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def operational_status(self) -> dict[str, object]:
        return {
            "running": self.running,
            "in_flight": self._in_flight,
            "last_run_at": self._last_run_at,
            "last_error": self._last_error,
        }

    async def start(self) -> None:
        if self.running:
            return
        self._stop = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="service-check-runner")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop.set()
        await self._task
        self._task = None

    async def _run(self) -> None:
        while not self._stop.is_set():
            delay = self._tick_seconds
            try:
                ids = await self._service.claim_due()
                if ids:
                    self._in_flight = len(ids)
                    semaphore = asyncio.Semaphore(self._concurrency)
                    await asyncio.gather(
                        *(self._run_check(check_id, semaphore) for check_id in ids),
                        return_exceptions=True,
                    )
                    self._in_flight = 0
                    self._last_run_at = datetime.now(UTC)
                self._last_error = None
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self._last_error = str(error)[:1000]
                logger.exception("scheduled service-check pass failed")
                delay = min(30.0, max(5.0, self._tick_seconds * 5))
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=delay)

    async def _run_check(self, check_id: int, semaphore: asyncio.Semaphore) -> None:
        async with semaphore:
            try:
                await self._service.run(check_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("service check %d failed to execute", check_id)


__all__ = [
    "ServiceCheckConflictError",
    "ServiceCheckError",
    "ServiceCheckInvalidError",
    "ServiceCheckNotFoundError",
    "ServiceCheckRunner",
    "ServiceCheckService",
]
