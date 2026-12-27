"""Lifecycle manager for v2 Target probing, sample ingestion, rollups, and state evaluation."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    ProbeRollup1h,
    ProbeRollup1m,
    ProbeSample,
    ProbeWorker,
    Target,
    TargetHealthEvent,
    TargetState,
)
from app.monitor.alerts import AlertEvaluator
from app.monitor.ingest import IngestionWriter
from app.monitor.leases import LOCAL_WORKER_ID, LeaseManager
from app.monitor.live import HostStatus, LiveHub, snapshot_of
from app.monitor.probe_assembly import load_probe_targets
from app.monitor.probe_scheduler import ProbeScheduler
from app.monitor.probe_worker import LocalProbeWorker, ProbeOutcome
from app.network.probes import HostProbe, ProbeExecutor

logger = logging.getLogger(__name__)

DEFAULT_EVAL_INTERVAL_SECONDS = 2.0
DEFAULT_FALLBACK_DOWN_STREAK = 3


class AutoTraceService(Protocol):
    async def maybe_auto_trace(
        self,
        target_id: int,
        *,
        worker_id: int,
        incident_id: int | None,
        reason: str,
    ) -> object: ...


class TargetProbeRunner:
    """Runs v2 Target probes, writes samples/rollups, and keeps TargetState up to date."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        probe: HostProbe | None = None,
        diagnostics: AutoTraceService | None = None,
        hub: LiveHub | None = None,
        eval_interval_seconds: float = DEFAULT_EVAL_INTERVAL_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._probe: HostProbe = probe if probe is not None else ProbeExecutor()
        self._eval_interval = eval_interval_seconds
        self._diagnostics = diagnostics
        self._hub = hub
        self._statuses: list[HostStatus] = []
        self._totals: dict[int, tuple[int, int]] = {}
        self._legacy_target_ids: dict[int, int] = {}
        self._auto_trace_requests: list[tuple[int, int, int, str]] = []

        self._worker_id = LOCAL_WORKER_ID
        self._scheduler = ProbeScheduler()
        self._leases = LeaseManager(session_factory, worker_id=self._worker_id)
        self._writer = IngestionWriter(session_factory, flush_seconds=1.0)
        self._evaluator = AlertEvaluator(auto_trace=self._queue_auto_trace)
        self._worker: LocalProbeWorker | None = None
        self._worker_stop: asyncio.Event | None = None
        self._worker_task: asyncio.Task[None] | None = None

        self._running = False
        self._eval_task: asyncio.Task[None] | None = None
        self._start_lock = asyncio.Lock()
        self._last_evaluation_at: datetime | None = None
        self._evaluation_duration_seconds = 0.0
        self._evaluation_errors = 0

    @property
    def running(self) -> bool:
        return self._running

    @property
    def scheduled_targets(self) -> int:
        return len(self._scheduler)

    def operational_status(
        self,
    ) -> dict[str, int | float | bool | datetime | str | None]:
        return {
            "running": self._running,
            "scheduled_targets": self.scheduled_targets,
            "due_probe_backlog": self._scheduler.due_after(0, now=time.monotonic()),
            "probe_in_flight": 0 if self._worker is None else self._worker.in_flight,
            "evaluation_interval_seconds": self._eval_interval,
            "evaluation_duration_seconds": self._evaluation_duration_seconds,
            "evaluation_errors": self._evaluation_errors,
            "last_evaluation_at": self._last_evaluation_at,
            "ingest_queue_depth": len(self._writer),
            "ingest_dropped": self._writer.dropped,
            "ingest_failed_flushes": self._writer.failed_flushes,
            "ingest_last_success_at": self._writer.last_flush_success_at,
            "ingest_last_error": self._writer.last_flush_error,
        }

    def statuses(self) -> list[HostStatus]:
        """Current status snapshots for Console hosts linked to targets."""
        return list(self._statuses)

    async def _ensure_local_worker(self) -> int:
        """Ensure an active ProbeWorker row exists and return its id."""
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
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
            else:
                worker.status = "active"
                worker.last_heartbeat_at = now
            return worker.id

    async def _on_outcome(self, outcome: ProbeOutcome) -> None:
        sent, received = self._totals.get(outcome.target.id, (0, 0))
        self._totals[outcome.target.id] = (
            sent + 1,
            received + int(outcome.result.outcome == "reply"),
        )
        self._writer.enqueue(
            ProbeOutcome(
                target=outcome.target,
                result=outcome.result,
                started_at=outcome.started_at,
                finished_at=outcome.finished_at,
                worker_id=self._worker_id,
            )
        )

    async def start(self) -> None:
        """Start the v2 Target probe worker, ingestion writer, and state evaluator."""
        async with self._start_lock:
            if self._running:
                return

            try:
                self._worker_id = await self._ensure_local_worker()
            except Exception as error:
                logger.warning(
                    "target probe worker could not initialize local worker yet: %s", error
                )
                return

            self._leases = LeaseManager(self._session_factory, worker_id=self._worker_id)
            targets = await load_probe_targets(self._session_factory)
            self._scheduler.set_targets(targets, now=time.monotonic())
            await self._load_status_totals()

            await self._writer.start()
            self._worker_stop = asyncio.Event()
            self._worker = LocalProbeWorker(
                scheduler=self._scheduler,
                leases=self._leases,
                probe=self._probe,
                on_result=self._on_outcome,
                worker_id=self._worker_id,
            )
            self._worker_task = asyncio.create_task(
                self._worker.run(self._worker_stop),
                name="target-probe-worker",
            )
            self._running = True
            self._eval_task = asyncio.create_task(self._eval_loop(), name="target-state-evaluator")
            logger.info(
                "target probe runner started with %d target(s) on worker %d",
                len(targets),
                self._worker_id,
            )

    async def stop(self) -> None:
        """Stop the evaluator, probe worker, and flush the ingestion writer."""
        async with self._start_lock:
            if not self._running:
                return
            self._running = False
            if self._eval_task is not None:
                self._eval_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._eval_task
                self._eval_task = None
            if self._worker_stop is not None:
                self._worker_stop.set()
            if self._worker_task is not None:
                with contextlib.suppress(asyncio.CancelledError):
                    await self._worker_task
                self._worker_task = None
            self._worker_stop = None
            self._worker = None
            await self._writer.stop()
            self._statuses = []
            if self._hub is not None:
                self._hub.publish_snapshot(snapshot_of(self._statuses))

    async def reload(self) -> int:
        """Re-read enabled Targets from the database and update the scheduler."""
        if not self._running:
            return 0
        targets = await load_probe_targets(self._session_factory)
        self._scheduler.set_targets(targets, now=time.monotonic())
        await self._load_legacy_target_ids()
        logger.info("target probe runner reloaded %d target(s)", len(targets))
        return len(targets)

    async def _load_status_totals(self) -> None:
        cutoff = datetime.now(UTC) - timedelta(days=7)
        await self._load_legacy_target_ids()
        async with session_scope(self._session_factory) as session:
            minute_rows = (
                await session.execute(
                    select(
                        ProbeRollup1m.target_id,
                        func.sum(ProbeRollup1m.sent_count),
                        func.sum(ProbeRollup1m.ok_count),
                    )
                    .where(
                        ProbeRollup1m.worker_id == self._worker_id,
                        ProbeRollup1m.bucket_start >= cutoff,
                    )
                    .group_by(ProbeRollup1m.target_id)
                )
            ).all()
            hour_rows = (
                await session.execute(
                    select(
                        ProbeRollup1h.target_id,
                        func.sum(ProbeRollup1h.sent_count),
                        func.sum(ProbeRollup1h.ok_count),
                    )
                    .where(
                        ProbeRollup1h.worker_id == self._worker_id,
                        ProbeRollup1h.bucket_start < cutoff,
                    )
                    .group_by(ProbeRollup1h.target_id)
                )
            ).all()
        self._totals = {
            target_id: (int(sent), int(received))
            for target_id, sent, received in [*minute_rows, *hour_rows]
        }

    async def _load_legacy_target_ids(self) -> None:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(Target.id, Target.legacy_host_id).where(
                        Target.legacy_host_id.is_not(None)
                    )
                )
            ).all()
        self._legacy_target_ids = {
            host_id: target_id for target_id, host_id in rows if host_id is not None
        }

    def reset_stats(self, host_id: int | None) -> None:
        """Reset in-memory totals for one Console host, or every Console host."""
        target_ids = (
            list(self._legacy_target_ids.values())
            if host_id is None
            else [self._legacy_target_ids[host_id]]
            if host_id in self._legacy_target_ids
            else []
        )
        for target_id in target_ids:
            self._totals[target_id] = (0, 0)

    async def _eval_loop(self) -> None:
        while self._running:
            try:
                await self.evaluate_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("target state evaluation pass failed")
            await asyncio.sleep(self._eval_interval)

    async def evaluate_once(self) -> None:
        started = time.perf_counter()
        try:
            await self._evaluate_once()
        except Exception:
            self._evaluation_errors += 1
            raise
        finally:
            self._evaluation_duration_seconds = time.perf_counter() - started
            self._last_evaluation_at = datetime.now(UTC)

    async def _evaluate_once(self) -> None:
        """Run alert rules and sync TargetState for targets without active alert rules."""
        now = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            worker = await session.get(ProbeWorker, self._worker_id)
            if worker is not None:
                worker.last_heartbeat_at = now
                worker.status = "active"

            report = await self._evaluator.evaluate(session, now=now)
            if report.rules == 0:
                await self._sync_states_from_samples(session, now=now)
            if self._hub is not None:
                await self._publish_console_statuses(session, now=now)

        requests, self._auto_trace_requests = self._auto_trace_requests, []
        if self._diagnostics is not None:
            for target_id, worker_id, incident_id, reason in requests:
                try:
                    await self._diagnostics.maybe_auto_trace(
                        target_id,
                        worker_id=worker_id,
                        incident_id=incident_id,
                        reason=reason,
                    )
                except Exception:
                    logger.exception("auto-trace trigger failed for target %s", target_id)

    async def _publish_console_statuses(self, session: AsyncSession, *, now: datetime) -> None:
        rows = (
            await session.execute(
                select(Target, TargetState)
                .outerjoin(
                    TargetState,
                    (TargetState.target_id == Target.id)
                    & (TargetState.worker_id == self._worker_id),
                )
                .where(Target.legacy_host_id.is_not(None))
                .order_by(Target.legacy_host_id)
            )
        ).all()
        loss_rows = (
            await session.execute(
                select(
                    ProbeRollup1m.target_id,
                    ProbeRollup1m.sent_count,
                    ProbeRollup1m.ok_count,
                ).where(
                    ProbeRollup1m.worker_id == self._worker_id,
                    ProbeRollup1m.bucket_start >= now - timedelta(minutes=10),
                )
            )
        ).all()
        totals: dict[int, tuple[int, int]] = {}
        for target_id, sent, ok in loss_rows:
            previous_sent, previous_ok = totals.get(target_id, (0, 0))
            totals[target_id] = (previous_sent + sent, previous_ok + ok)

        statuses: list[HostStatus] = []
        for target, state in rows:
            if target.legacy_host_id is None:
                continue
            sent, received = self._totals.get(target.id, (0, 0))
            sent_10m, received_10m = totals.get(target.id, (0, 0))
            loss = (sent - received) / sent * 100 if sent else 0.0
            loss_10m = (sent_10m - received_10m) / sent_10m * 100 if sent_10m else 0.0
            statuses.append(
                HostStatus(
                    host_id=target.legacy_host_id,
                    state=(
                        "paused"
                        if not target.enabled
                        else "unknown"
                        if state is None
                        else state.health_state
                    ),
                    rtt_ms=(
                        None
                        if state is None or state.last_rtt_us is None
                        else state.last_rtt_us / 1000
                    ),
                    failures=0 if state is None else state.current_loss_streak,
                    loss_percent=loss,
                    state_since=None if state is None else state.state_since,
                    sent=sent,
                    received=received,
                    sent_10m=sent_10m,
                    received_10m=received_10m,
                    loss_10m=loss_10m,
                )
            )
        self._statuses = statuses
        if self._hub is not None:
            self._hub.publish_snapshot(snapshot_of(statuses))

    async def _queue_auto_trace(
        self, target_id: int, worker_id: int, incident_id: int, reason: str
    ) -> None:
        self._auto_trace_requests.append((target_id, worker_id, incident_id, reason))

    async def _sync_states_from_samples(self, session: AsyncSession, *, now: datetime) -> None:
        """Update TargetState from recent samples when no AlertRules are configured yet."""
        targets = (
            (await session.execute(select(Target).where(Target.enabled.is_(True)))).scalars().all()
        )
        if not targets:
            return

        since_10m = now - timedelta(minutes=10)
        target_ids = [target.id for target in targets]
        recent_rows = (
            (
                await session.execute(
                    select(ProbeSample)
                    .where(
                        ProbeSample.target_id.in_(target_ids),
                        ProbeSample.worker_id == self._worker_id,
                        ProbeSample.ts >= since_10m,
                    )
                    .order_by(ProbeSample.target_id, ProbeSample.ts.asc())
                )
            )
            .scalars()
            .all()
        )
        samples_by_target: dict[int, list[ProbeSample]] = {}
        for sample in recent_rows:
            samples_by_target.setdefault(sample.target_id, []).append(sample)

        missing_ids = set(target_ids) - samples_by_target.keys()
        latest_by_target: dict[int, ProbeSample] = {}
        if missing_ids:
            ranked = (
                select(
                    ProbeSample.target_id.label("target_id"),
                    ProbeSample.worker_id.label("worker_id"),
                    ProbeSample.ts.label("ts"),
                    func.row_number()
                    .over(
                        partition_by=(ProbeSample.target_id, ProbeSample.worker_id),
                        order_by=ProbeSample.ts.desc(),
                    )
                    .label("sample_rank"),
                )
                .where(
                    ProbeSample.target_id.in_(missing_ids),
                    ProbeSample.worker_id == self._worker_id,
                )
                .subquery()
            )
            latest_rows = (
                (
                    await session.execute(
                        select(ProbeSample)
                        .join(
                            ranked,
                            (ranked.c.target_id == ProbeSample.target_id)
                            & (ranked.c.worker_id == ProbeSample.worker_id)
                            & (ranked.c.ts == ProbeSample.ts),
                        )
                        .where(ranked.c.sample_rank == 1)
                    )
                )
                .scalars()
                .all()
            )
            latest_by_target = {sample.target_id: sample for sample in latest_rows}

        state_rows = (
            await session.execute(
                select(TargetState).where(
                    TargetState.target_id.in_(target_ids),
                    TargetState.worker_id == self._worker_id,
                )
            )
        ).scalars().all()
        states_by_target = {state.target_id: state for state in state_rows}

        for target in targets:
            samples = samples_by_target.get(target.id)
            if not samples:
                latest_sample = latest_by_target.get(target.id)
                if latest_sample is None:
                    continue
                samples = [latest_sample]

            loss_streak = 0
            for sample in reversed(samples):
                if sample.status == 0:
                    break
                loss_streak += 1

            latest = samples[-1]
            if latest.status == 0:
                health = "up"
            elif loss_streak >= DEFAULT_FALLBACK_DOWN_STREAK:
                health = "down"
            else:
                health = "degraded"

            state = states_by_target.get(target.id)
            previous = state.health_state if state is not None else "unknown"
            if state is None:
                state = TargetState(
                    target_id=target.id,
                    worker_id=self._worker_id,
                    health_state=health,
                    state_since=now,
                )
                session.add(state)
                states_by_target[target.id] = state
            elif state.health_state != health:
                state.health_state = health
                state.state_since = now
                session.add(
                    TargetHealthEvent(
                        target_id=target.id,
                        worker_id=self._worker_id,
                        from_state=previous,
                        to_state=health,
                        at=now,
                        reason="sample-sync",
                    )
                )

            state.last_sample_at = latest.ts
            state.last_rtt_us = latest.rtt_us
            state.current_loss_streak = loss_streak
            state.updated_at = now


__all__ = ["TargetProbeRunner"]
