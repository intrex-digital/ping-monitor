"""Path-diagnostic job and trace-history routes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.models import TraceHop, TraceRun, User
from app.services.diagnostics import (
    DiagnosticBusyError,
    DiagnosticError,
    PathDiagnosticsService,
)

router = APIRouter(
    prefix="/diagnostics", tags=["diagnostics"], dependencies=[Depends(get_current_user)]
)
target_router = APIRouter(
    prefix="/targets", tags=["diagnostics"], dependencies=[Depends(get_current_user)]
)


def get_diagnostics(request: Request) -> PathDiagnosticsService:
    service = getattr(request.app.state, "diagnostics", None)
    if service is None:
        raise RuntimeError("the application was built without a diagnostics service")
    return cast(PathDiagnosticsService, service)


class TraceStart(BaseModel):
    target_id: int
    mode: Literal["icmp", "udp", "tcp"] = "icmp"
    probes_per_hop: int = Field(default=3, ge=1, le=10)
    max_hops: int = Field(default=30, ge=1, le=30)
    packet_size: int = Field(default=32, ge=0, le=1400)


class PmtudStart(BaseModel):
    target_id: int


class TcpStart(BaseModel):
    target_id: int
    port: int = Field(ge=1, le=65535)
    timeout_ms: int = Field(default=2000, ge=1, le=10000)


class Started(BaseModel):
    job_id: int
    status: str


class JobRead(BaseModel):
    id: int
    requested_by: str
    target_id: int | None
    worker_id: int
    tool_type: str
    params_json: dict[str, object]
    status: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    output_summary: dict[str, object] | None
    triggered_by: str
    incident_id: int | None
    error_detail: str | None


class HopRead(BaseModel):
    hop_num: int
    hop_ip: str | None
    hop_ip_alt: list[str] | None
    hop_hostname: str | None
    asn: int | None
    as_org: str | None
    sent_count: int
    recv_count: int
    loss_pct: float
    rtt_min_us: int | None
    rtt_avg_us: int | None
    rtt_max_us: int | None
    jitter_us: int | None
    last_rtt_us: int | None
    probable_rate_limit: bool
    statuses: list[str] | None


class RunRead(BaseModel):
    id: int
    target_id: int | None
    worker_id: int
    started_at: datetime
    finished_at: datetime | None
    mode: str
    probe_impl: str
    dest_port: int | None
    max_hops: int
    packet_size: int
    df_flag: bool
    probes_per_hop: int
    path_hash: str | None
    status: str
    error_detail: str | None
    hops: list[HopRead]


def _error(error: Exception) -> HTTPException:
    if isinstance(error, DiagnosticBusyError):
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        )
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))


@router.post("/traces", response_model=Started, status_code=status.HTTP_202_ACCEPTED)
async def start_trace(
    payload: TraceStart,
    request: Request,
    user: User = Depends(get_current_user),
    service: PathDiagnosticsService = Depends(get_diagnostics),
) -> Started:
    if payload.mode != "icmp":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"{payload.mode.upper()} path tracing needs raw-socket capability; "
                "ICMP MTR is available, and TCP timing is a separate action"
            ),
        )
    try:
        job = await service.start_mtr(
            payload.target_id,
            requested_by=user.username,
            probes_per_hop=payload.probes_per_hop,
            max_hops=payload.max_hops,
            packet_size=payload.packet_size,
        )
    except DiagnosticError as error:
        raise _error(error) from error
    audit("diagnostic.mtr", client=client_key(request), target_id=payload.target_id, job=job.job_id)
    return Started(job_id=job.job_id, status=job.status)


@router.post("/pmtud", response_model=Started, status_code=status.HTTP_202_ACCEPTED)
async def start_pmtud(
    payload: PmtudStart,
    request: Request,
    user: User = Depends(get_current_user),
    service: PathDiagnosticsService = Depends(get_diagnostics),
) -> Started:
    try:
        job = await service.start_pmtud(payload.target_id, requested_by=user.username)
    except DiagnosticError as error:
        raise _error(error) from error
    audit(
        "diagnostic.pmtud", client=client_key(request), target_id=payload.target_id, job=job.job_id
    )
    return Started(job_id=job.job_id, status=job.status)


@router.post("/tcp", response_model=Started, status_code=status.HTTP_202_ACCEPTED)
async def start_tcp(
    payload: TcpStart,
    request: Request,
    user: User = Depends(get_current_user),
    service: PathDiagnosticsService = Depends(get_diagnostics),
) -> Started:
    try:
        job = await service.start_tcp(
            payload.target_id,
            requested_by=user.username,
            port=payload.port,
            timeout_ms=payload.timeout_ms,
        )
    except DiagnosticError as error:
        raise _error(error) from error
    audit("diagnostic.tcp", client=client_key(request), target_id=payload.target_id, job=job.job_id)
    return Started(job_id=job.job_id, status=job.status)


@router.get("/jobs/{job_id}", response_model=JobRead)
async def read_job(
    job_id: int, service: PathDiagnosticsService = Depends(get_diagnostics)
) -> JobRead:
    job = await service.job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job not found")
    return JobRead(
        id=job.id,
        requested_by=job.requested_by,
        target_id=job.target_id,
        worker_id=job.worker_id,
        tool_type=job.tool_type,
        params_json=job.params_json,
        status=job.status,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        output_summary=job.output_summary,
        triggered_by=job.triggered_by,
        incident_id=job.incident_id,
        error_detail=job.error_detail,
    )


@target_router.get("/{target_id}/traces", response_model=list[RunRead])
async def list_traces(
    target_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    service: PathDiagnosticsService = Depends(get_diagnostics),
) -> list[RunRead]:
    runs = await service.traces(target_id, limit=limit)
    return [await _run_read(service, run) for run in runs]


@target_router.get("/{target_id}/traces/{run_id}", response_model=RunRead)
async def read_trace(
    target_id: int,
    run_id: int,
    service: PathDiagnosticsService = Depends(get_diagnostics),
) -> RunRead:
    run, hops = await service.trace(run_id)
    if run is None or run.target_id != target_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="trace not found")
    return _run_with_hops(run, hops)


async def _run_read(service: PathDiagnosticsService, run: TraceRun) -> RunRead:
    run_id = run.id
    loaded, hops = await service.trace(run_id)
    if loaded is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="trace not found")
    return _run_with_hops(loaded, hops)


def _run_with_hops(run: TraceRun, hops: list[TraceHop]) -> RunRead:
    return RunRead(
        id=run.id,
        target_id=run.target_id,
        worker_id=run.worker_id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        mode=run.mode,
        probe_impl=run.probe_impl,
        dest_port=run.dest_port,
        max_hops=run.max_hops,
        packet_size=run.packet_size,
        df_flag=run.df_flag,
        probes_per_hop=run.probes_per_hop,
        path_hash=run.path_hash,
        status=run.status,
        error_detail=run.error_detail,
        hops=[
            HopRead(
                hop_num=hop.hop_num,
                hop_ip=None if hop.hop_ip is None else str(hop.hop_ip),
                hop_ip_alt=None
                if hop.hop_ip_alt is None
                else [str(value) for value in hop.hop_ip_alt],
                hop_hostname=hop.hop_hostname,
                asn=hop.asn,
                as_org=hop.as_org,
                sent_count=hop.sent_count,
                recv_count=hop.recv_count,
                loss_pct=float(hop.loss_pct),
                rtt_min_us=hop.rtt_min_us,
                rtt_avg_us=hop.rtt_avg_us,
                rtt_max_us=hop.rtt_max_us,
                jitter_us=hop.jitter_us,
                last_rtt_us=hop.last_rtt_us,
                probable_rate_limit=hop.probable_rate_limit,
                statuses=hop.statuses,
            )
            for hop in hops
        ],
    )


__all__ = ["router", "target_router"]
