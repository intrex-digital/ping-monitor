"""Authenticated SLA report and schedule routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.api.deps import get_current_user
from app.schemas.reports import (
    ReportFormat,
    ReportScheduleRead,
    ReportScheduleUpdate,
    ReportScheduleWrite,
    SlaReportQuery,
    SlaReportRead,
)
from app.services.reports import (
    ReportConflictError,
    ReportError,
    ReportNotFoundError,
    ReportService,
)

router = APIRouter(prefix="/reports", tags=["reports"], dependencies=[Depends(get_current_user)])


def get_report_service(request: Request) -> ReportService:
    service = getattr(request.app.state, "reports", None)
    if service is None:
        raise RuntimeError("the application was built without a report service")
    return cast(ReportService, service)


def _problem(error: ReportError) -> HTTPException:
    if isinstance(error, ReportNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, ReportConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("/sla", response_model=SlaReportRead)
async def sla_report(
    query: SlaReportQuery,
    service: ReportService = Depends(get_report_service),
) -> SlaReportRead:
    try:
        return await service.sla_report(query)
    except ReportError as error:
        raise _problem(error) from error


@router.post("/sla/export")
async def export_sla_report(
    query: SlaReportQuery,
    file_format: ReportFormat = Query(alias="format"),
    service: ReportService = Depends(get_report_service),
) -> Response:
    try:
        content = await service.export(query, file_format)
    except ReportError as error:
        raise _problem(error) from error
    content_type, extension = {
        "csv": ("text/csv; charset=utf-8", "csv"),
        "pdf": ("application/pdf", "pdf"),
        "xlsx": (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        ),
    }[file_format]
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="pingmonitor-sla.{extension}"'},
    )


@router.get("/schedules", response_model=list[ReportScheduleRead])
async def list_schedules(
    service: ReportService = Depends(get_report_service),
) -> list[ReportScheduleRead]:
    return await service.schedules()


@router.post(
    "/schedules",
    response_model=ReportScheduleRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_schedule(
    payload: ReportScheduleWrite,
    service: ReportService = Depends(get_report_service),
) -> ReportScheduleRead:
    try:
        return await service.create_schedule(payload)
    except ReportError as error:
        raise _problem(error) from error


@router.patch("/schedules/{schedule_id}", response_model=ReportScheduleRead)
async def update_schedule(
    schedule_id: int,
    payload: ReportScheduleUpdate,
    service: ReportService = Depends(get_report_service),
) -> ReportScheduleRead:
    try:
        return await service.update_schedule(schedule_id, payload)
    except ReportError as error:
        raise _problem(error) from error


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: int,
    service: ReportService = Depends(get_report_service),
) -> Response:
    try:
        await service.delete_schedule(schedule_id)
    except ReportError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["get_report_service", "router"]
