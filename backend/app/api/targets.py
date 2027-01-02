"""Version 2 target, state, sample and series routes."""

from __future__ import annotations

from datetime import datetime
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.api.deps import get_current_user
from app.monitor.target_runner import TargetProbeRunner
from app.schemas.inventory import BulkTargetsRead, BulkTargetsWrite
from app.schemas.targets import (
    SeriesPoint,
    SeriesRead,
    TargetRead,
    TargetSampleRead,
    TargetStateRead,
    TargetSummary,
    TargetUpdate,
    TargetWrite,
    WorkerRead,
)
from app.services.targets import (
    TargetConflictError,
    TargetError,
    TargetInvalidError,
    TargetNotFoundError,
    TargetService,
)

router = APIRouter(prefix="/targets", tags=["targets"], dependencies=[Depends(get_current_user)])
workers_router = APIRouter(
    prefix="/workers", tags=["workers"], dependencies=[Depends(get_current_user)]
)


def get_target_service(request: Request) -> TargetService:
    service = getattr(request.app.state, "targets", None)
    if service is None:
        raise RuntimeError("the application was built without a target service")
    return cast(TargetService, service)


def _problem(error: TargetError) -> HTTPException:
    if isinstance(error, TargetNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, TargetConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, TargetInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("", response_model=list[TargetSummary], summary="List version 2 targets")
async def list_targets(service: TargetService = Depends(get_target_service)) -> list[TargetSummary]:
    rows = await service.list_targets()
    return [
        TargetSummary(
            **TargetRead.model_validate(row.target).model_dump(),
            state=None if row.state is None else TargetStateRead.model_validate(row.state),
            loss_10m=row.loss_10m,
            firing_incidents=row.firing_incidents,
            highest_severity=row.highest_severity,
        )
        for row in rows
    ]


async def _reload_target_runner(request: Request) -> None:
    target_runner = cast(
        TargetProbeRunner | None, getattr(request.app.state, "target_runner", None)
    )
    if target_runner is not None:
        await target_runner.reload()
    if not bool(getattr(request.app.state, "v2_runtime", False)):
        legacy_runner = getattr(request.app.state, "runner", None)
        reload_legacy = getattr(legacy_runner, "reload", None)
        if callable(reload_legacy):
            await reload_legacy()


@router.post("", response_model=TargetRead, status_code=status.HTTP_201_CREATED)
async def create_target(
    request: Request,
    payload: TargetWrite,
    service: TargetService = Depends(get_target_service),
) -> TargetRead:
    try:
        target = await service.create(payload)
    except TargetError as error:
        raise _problem(error) from error
    await _reload_target_runner(request)
    return TargetRead.model_validate(target)


@router.post("/bulk", response_model=BulkTargetsRead)
async def bulk_targets(
    request: Request,
    payload: BulkTargetsWrite,
    service: TargetService = Depends(get_target_service),
) -> BulkTargetsRead:
    try:
        result = await service.bulk(payload)
    except TargetError as error:
        raise _problem(error) from error
    await _reload_target_runner(request)
    return result


@router.get("/export.csv", response_class=Response)
@router.get("/export.pdf", response_class=Response)
async def export_targets(
    service: TargetService = Depends(get_target_service),
) -> Response:
    return Response(
        content=await service.export_csv(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="pingmonitor-targets.pdf"'},
    )


@router.get("/workers", response_model=list[WorkerRead], summary="Probe workers")
async def list_workers(service: TargetService = Depends(get_target_service)) -> list[WorkerRead]:
    workers = await service.workers()
    return [
        WorkerRead(
            id=worker.id,
            name=worker.name,
            region_or_site=worker.region_or_site,
            status=worker.status,
            last_heartbeat_at=worker.last_heartbeat_at,
        )
        for worker in workers
    ]


@workers_router.get("", response_model=list[WorkerRead], summary="Probe workers")
async def list_workers_alias(
    service: TargetService = Depends(get_target_service),
) -> list[WorkerRead]:
    return await list_workers(service)


@router.get("/{target_id}", response_model=TargetSummary, summary="One target and its state")
async def get_target(
    target_id: int, service: TargetService = Depends(get_target_service)
) -> TargetSummary:
    rows = await service.list_targets()
    for row in rows:
        if row.target.id == target_id:
            return TargetSummary(
                **TargetRead.model_validate(row.target).model_dump(),
                state=None if row.state is None else TargetStateRead.model_validate(row.state),
                loss_10m=row.loss_10m,
                firing_incidents=row.firing_incidents,
                highest_severity=row.highest_severity,
            )
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="target not found")


@router.patch("/{target_id}", response_model=TargetRead, summary="Edit or pause a target")
async def update_target(
    request: Request,
    target_id: int,
    payload: TargetUpdate,
    service: TargetService = Depends(get_target_service),
) -> TargetRead:
    try:
        target = await service.update(target_id, payload.model_dump(exclude_unset=True))
    except TargetError as error:
        raise _problem(error) from error
    await _reload_target_runner(request)
    return TargetRead.model_validate(target)


@router.delete("/{target_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove a target")
async def delete_target(
    request: Request,
    target_id: int,
    service: TargetService = Depends(get_target_service),
) -> None:
    try:
        await service.delete(target_id)
    except TargetError as error:
        raise _problem(error) from error
    await _reload_target_runner(request)


@router.get("/{target_id}/state", response_model=TargetStateRead | None)
async def target_state(
    target_id: int, service: TargetService = Depends(get_target_service)
) -> TargetStateRead | None:
    state = await service.state(target_id)
    return None if state is None else TargetStateRead.model_validate(state)


@router.get("/{target_id}/samples", response_model=list[TargetSampleRead])
async def target_samples(
    target_id: int,
    limit: int = Query(default=200, ge=1, le=1000),
    before: datetime | None = None,
    service: TargetService = Depends(get_target_service),
) -> list[TargetSampleRead]:
    rows = await service.samples(target_id, limit=limit, before=before)
    return [TargetSampleRead.model_validate(row) for row in rows]


@router.get("/{target_id}/series", response_model=SeriesRead)
async def target_series(
    target_id: int,
    range_key: str = Query(default="24h", alias="range", pattern="^(1h|24h|7d)$"),
    step: str | None = Query(default=None, pattern="^(1m|1h)$"),
    service: TargetService = Depends(get_target_service),
) -> SeriesRead:
    rows = await service.series(target_id, range_key=range_key, step=step)
    return SeriesRead(
        target_id=target_id,
        range=range_key,
        step=step or ("1h" if range_key == "7d" else "1m"),
        points=[
            SeriesPoint(
                bucket_start=row.bucket_start,
                sent_count=row.sent_count,
                ok_count=row.ok_count,
                loss_pct=row.loss_pct,
                rtt_avg_us=row.rtt_avg_us,
                rtt_p95_us=row.rtt_p95_us,
                rtt_p99_us=row.rtt_p99_us,
                jitter_us=row.jitter_us,
            )
            for row in rows
        ],
    )


__all__ = ["get_target_service", "router", "workers_router"]
