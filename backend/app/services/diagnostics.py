"""Persisted, rate-limited path-diagnostic jobs."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import DiagnosticJob, Target, TraceHop, TraceRun
from app.monitor.path_engine import PathEngine, PathRun
from app.monitor.tuning import auto_trace_cooldown
from app.network.dns_lookup import lookup_name
from app.network.results import PingOutcome

logger = logging.getLogger(__name__)

MAX_ACTIVE_JOBS = 4
MAX_ACTIVE_PER_TARGET = 1
MAX_JOB_QUEUE = 50


class DiagnosticError(RuntimeError):
    pass


class DiagnosticBusyError(DiagnosticError):
    pass


@dataclass(frozen=True, slots=True)
class StartedDiagnostic:
    job_id: int
    status: str


class PathDiagnosticsService:
    """Run path jobs in the background and persist their evidence."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        engine: PathEngine | None = None,
        worker_id: int = 1,
    ) -> None:
        self._session_factory = session_factory
        self._engine = engine if engine is not None else PathEngine()
        self._worker_id = worker_id
        self._active_targets: set[int] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._queued = 0

    @property
    def active(self) -> int:
        return len(self._tasks)

    async def start_mtr(
        self,
        target_id: int,
        *,
        requested_by: str,
        probes_per_hop: int = 3,
        max_hops: int = 30,
        packet_size: int = 32,
    ) -> StartedDiagnostic:
        return await self._start(
            target_id,
            tool_type="mtr",
            requested_by=requested_by,
            params={
                "mode": "icmp",
                "probes_per_hop": probes_per_hop,
                "max_hops": max_hops,
                "packet_size": packet_size,
            },
        )

    async def maybe_auto_trace(
        self,
        target_id: int,
        *,
        worker_id: int,
        incident_id: int | None,
        reason: str,
        maintenance: bool = False,
        upstream_down: bool = False,
        cooldown_seconds: int | None = None,
    ) -> StartedDiagnostic | None:
        """Capture one MTR for an anomaly if cooldown/dedup/suppression allow it."""
        if maintenance or upstream_down or target_id in self._active_targets:
            return None
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            if target is None:
                raise DiagnosticError(f"target {target_id} does not exist")
            cooldown = (
                cooldown_seconds if cooldown_seconds is not None else auto_trace_cooldown(target)
            )
            recent = await session.scalar(
                select(DiagnosticJob)
                .where(
                    DiagnosticJob.target_id == target_id,
                    DiagnosticJob.worker_id == worker_id,
                    DiagnosticJob.triggered_by == "auto_rule",
                    DiagnosticJob.created_at >= datetime.now(UTC) - timedelta(seconds=cooldown),
                )
                .order_by(DiagnosticJob.created_at.desc())
                .limit(1)
            )
            if recent is not None:
                return None
        return await self._start(
            target_id,
            tool_type="mtr",
            requested_by="auto_rule",
            triggered_by="auto_rule",
            incident_id=incident_id,
            worker_id=worker_id,
            params={
                "mode": "icmp",
                "probes_per_hop": 3,
                "max_hops": 30,
                "packet_size": 32,
                "reason": reason,
                "worker_id": worker_id,
            },
        )

    async def start_pmtud(self, target_id: int, *, requested_by: str) -> StartedDiagnostic:
        return await self._start(
            target_id,
            tool_type="pmtud",
            requested_by=requested_by,
            params={"sizes": [576, 1200, 1400, 1472, 1500]},
        )

    async def start_tcp(
        self,
        target_id: int,
        *,
        requested_by: str,
        port: int,
        timeout_ms: int = 2000,
    ) -> StartedDiagnostic:
        return await self._start(
            target_id,
            tool_type="tcp_probe",
            requested_by=requested_by,
            params={"port": port, "timeout_ms": timeout_ms},
        )

    async def _start(
        self,
        target_id: int,
        *,
        tool_type: str,
        requested_by: str,
        params: dict[str, Any],
        triggered_by: str = "manual",
        incident_id: int | None = None,
        worker_id: int | None = None,
    ) -> StartedDiagnostic:
        if self.active >= MAX_ACTIVE_JOBS or self._queued >= MAX_JOB_QUEUE:
            raise DiagnosticBusyError("diagnostic queue is full; wait for a run to finish")
        if target_id in self._active_targets:
            raise DiagnosticBusyError("a diagnostic is already running for this target")

        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            if target is None:
                raise DiagnosticError(f"target {target_id} does not exist")
            job = DiagnosticJob(
                requested_by=requested_by,
                target_id=target_id,
                worker_id=worker_id if worker_id is not None else self._worker_id,
                tool_type=tool_type,
                params_json=params,
                status="queued",
                triggered_by=triggered_by,
                incident_id=incident_id,
            )
            session.add(job)
            await session.flush()
            job_id = job.id
            address = target.host_or_ip

        self._active_targets.add(target_id)
        self._queued += 1
        task = asyncio.create_task(
            self._run(job_id, target_id, address, tool_type, params),
            name=f"diagnostic-{job_id}",
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return StartedDiagnostic(job_id=job_id, status="queued")

    async def _run(
        self,
        job_id: int,
        target_id: int,
        address: str,
        tool_type: str,
        params: dict[str, Any],
    ) -> None:
        self._queued = max(self._queued - 1, 0)
        try:
            await self._set_job(job_id, status="running", started_at=datetime.now(UTC))
            if tool_type == "mtr":
                await self._run_mtr(job_id, target_id, address, params)
            elif tool_type == "pmtud":
                await self._run_pmtud(job_id, target_id, address)
            else:
                await self._run_tcp(job_id, target_id, address, params)
        except asyncio.CancelledError:
            await self._fail_job(job_id, "cancelled")
            raise
        except Exception as error:
            logger.exception("diagnostic job %s failed", job_id)
            await self._fail_job(job_id, str(error))
        finally:
            self._active_targets.discard(target_id)

    async def _run_mtr(
        self, job_id: int, target_id: int, address: str, params: dict[str, Any]
    ) -> None:
        probes = int(params.get("probes_per_hop", 3))
        max_hops = int(params.get("max_hops", 30))
        packet_size = int(params.get("packet_size", 32))
        run_id = await self._create_run(
            job_id,
            target_id,
            mode="icmp",
            packet_size=packet_size,
            probes_per_hop=probes,
            max_hops=max_hops,
        )
        try:
            result = await asyncio.wait_for(
                self._engine.trace(
                    address,
                    mode="icmp",
                    packet_size=packet_size,
                    probes_per_hop=probes,
                    max_hops=max_hops,
                ),
                timeout=15,
            )
        except TimeoutError as error:
            await self._finish_run(run_id, status="failed", error="the trace exceeded 15 seconds")
            raise DiagnosticError("the trace exceeded 15 seconds") from error
        except Exception as error:
            await self._finish_run(run_id, status="failed", error=str(error)[:2000])
            raise

        await self._save_hops(run_id, result)
        await self._finish_run(run_id, status="completed", path_hash=result.path_hash)
        fallback: dict[str, object] | None = None
        if not result.reached:
            fallback = await self._fallback_evidence(target_id, address)
        await self._set_job(
            job_id,
            status="completed",
            finished_at=datetime.now(UTC),
            output_summary={
                "run_id": run_id,
                "reached": result.reached,
                "hops": len(result.hops),
                "path_hash": result.path_hash,
                "fallback": fallback,
            },
        )

    async def _fallback_evidence(self, target_id: int, address: str) -> dict[str, object]:
        """When ICMP is silent, attach bounded TCP/DNS reachability evidence."""
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, target_id)
            host = target.host_or_ip if target is not None else address
            configured = target.port if target is not None else None

        lookup = await asyncio.to_thread(lookup_name, host)
        ports = [configured] if configured is not None else [443, 80, 22]
        attempts: list[dict[str, object]] = []
        for port in [port for port in ports if port is not None][:3]:
            timing = await self._engine.tcp_timing(address, port=port, timeout_ms=1500)
            attempts.append(
                {
                    "port": port,
                    "outcome": timing.result.outcome.value,
                    "rtt_ms": timing.result.rtt_ms,
                    "error": timing.result.error,
                }
            )
            if timing.result.outcome is PingOutcome.REPLY:
                return {
                    "kind": "tcp",
                    "port": port,
                    "syn_to_syn_ack_ms": timing.result.rtt_ms,
                    "dns": lookup.addresses,
                    "attempts": attempts,
                }
        return {
            "kind": "dns" if lookup.addresses else "none",
            "dns": lookup.addresses,
            "dns_error": lookup.error,
            "attempts": attempts,
        }

    async def _run_pmtud(self, job_id: int, target_id: int, address: str) -> None:
        try:
            result = await asyncio.wait_for(self._engine.pmtud(address), timeout=10)
        except TimeoutError as error:
            raise DiagnosticError("the PMTUD run exceeded 10 seconds") from error
        await self._set_job(
            job_id,
            status="completed",
            finished_at=datetime.now(UTC),
            output_summary={
                "address": address,
                "path_mtu": result.path_mtu,
                "blackhole": result.blackhole,
                "classification": result.classification,
                "header_bytes": result.header_bytes,
                "probes": result.probes,
                "points": [
                    {
                        "size": point.size,
                        "result": point.result,
                        "status": point.status,
                        "error": point.error,
                        "rtt_ms": point.rtt_ms,
                        "wire_mtu": point.wire_mtu,
                        "df": point.df,
                    }
                    for point in result.points
                ],
            },
        )

    async def _run_tcp(
        self, job_id: int, target_id: int, address: str, params: dict[str, Any]
    ) -> None:
        timing = await asyncio.wait_for(
            self._engine.tcp_timing(
                address,
                port=int(params["port"]),
                timeout_ms=int(params.get("timeout_ms", 2000)),
            ),
            timeout=10,
        )
        await self._set_job(
            job_id,
            status="completed",
            finished_at=datetime.now(UTC),
            output_summary={
                "address": address,
                "port": timing.port,
                "outcome": timing.result.outcome.value,
                "rtt_ms": timing.result.rtt_ms,
                "syn_to_syn_ack_ms": timing.result.rtt_ms,
                "error": timing.result.error,
            },
        )

    async def _create_run(
        self,
        job_id: int,
        target_id: int,
        *,
        mode: str,
        packet_size: int,
        probes_per_hop: int,
        max_hops: int,
    ) -> int:
        async with session_scope(self._session_factory) as session:
            run = TraceRun(
                target_id=target_id,
                worker_id=self._worker_id,
                mode=mode,
                dest_port=None,
                max_hops=max_hops,
                packet_size=packet_size,
                df_flag=False,
                probes_per_hop=probes_per_hop,
                status="running",
                initiated_by="interactive",
                diagnostic_job_id=job_id,
            )
            session.add(run)
            await session.flush()
            return run.id

    async def _save_hops(self, run_id: int, result: PathRun) -> None:
        async with session_scope(self._session_factory) as session:
            for hop in result.hops:
                session.add(
                    TraceHop(
                        run_id=run_id,
                        hop_num=hop.hop_num,
                        hop_ip=hop.hop_ips[0] if hop.hop_ips else None,
                        hop_ip_alt=list(hop.hop_ips[1:]),
                        hop_hostname=hop.hostname,
                        asn=hop.asn,
                        as_org=hop.as_org,
                        sent_count=hop.sent_count,
                        recv_count=hop.recv_count,
                        loss_pct=Decimal(str(hop.loss_pct)),
                        rtt_min_us=hop.rtt_min_us,
                        rtt_avg_us=hop.rtt_avg_us,
                        rtt_max_us=hop.rtt_max_us,
                        jitter_us=hop.jitter_us,
                        last_rtt_us=hop.last_rtt_us,
                        probable_rate_limit=hop.probable_rate_limit,
                        statuses=list(hop.statuses),
                    )
                )

    async def _finish_run(
        self, run_id: int, *, status: str, path_hash: str | None = None, error: str | None = None
    ) -> None:
        async with session_scope(self._session_factory) as session:
            run = await session.get(TraceRun, run_id)
            if run is None:
                return
            run.status = status
            run.finished_at = datetime.now(UTC)
            if path_hash is not None:
                run.path_hash = path_hash
            if error is not None:
                run.error_detail = error

    async def _set_job(self, job_id: int, **values: object) -> None:
        async with session_scope(self._session_factory) as session:
            job = await session.get(DiagnosticJob, job_id)
            if job is None:
                return
            for key, value in values.items():
                setattr(job, key, value)

    async def _fail_job(self, job_id: int, error: str) -> None:
        await self._set_job(
            job_id,
            status="failed",
            finished_at=datetime.now(UTC),
            error_detail=error[:2000],
        )

    async def stop(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()
        self._active_targets.clear()

    async def job(self, job_id: int) -> DiagnosticJob | None:
        async with session_scope(self._session_factory) as session:
            return await session.get(DiagnosticJob, job_id)

    async def traces(self, target_id: int, *, limit: int = 20) -> list[TraceRun]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(TraceRun)
                        .where(TraceRun.target_id == target_id)
                        .order_by(TraceRun.started_at.desc())
                        .limit(limit)
                    )
                ).scalars()
            )

    async def trace(self, run_id: int) -> tuple[TraceRun | None, list[TraceHop]]:
        async with session_scope(self._session_factory) as session:
            run = await session.get(TraceRun, run_id)
            if run is None:
                return None, []
            hops = list(
                (
                    await session.execute(
                        select(TraceHop).where(TraceHop.run_id == run_id).order_by(TraceHop.hop_num)
                    )
                ).scalars()
            )
            return run, hops


__all__ = [
    "DiagnosticBusyError",
    "DiagnosticError",
    "PathDiagnosticsService",
    "StartedDiagnostic",
]
