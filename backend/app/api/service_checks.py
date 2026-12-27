"""Authenticated service-check configuration, results and on-demand execution."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import get_current_user
from app.schemas.service_checks import (
    ServiceCheckCreate,
    ServiceCheckRead,
    ServiceCheckResultRead,
    ServiceCheckRollupRead,
    ServiceCheckUpdate,
)
from app.services.service_checks import (
    ServiceCheckConflictError,
    ServiceCheckError,
    ServiceCheckInvalidError,
    ServiceCheckNotFoundError,
    ServiceCheckService,
)

router = APIRouter(
    prefix="/service-checks",
    tags=["service-checks"],
    dependencies=[Depends(get_current_user)],
)


def get_service_check_service(request: Request) -> ServiceCheckService:
    service = getattr(request.app.state, "service_checks", None)
    if service is None:
        raise RuntimeError("the application was built without a service-check service")
    return cast(ServiceCheckService, service)


def _problem(error: ServiceCheckError) -> HTTPException:
    if isinstance(error, ServiceCheckNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, ServiceCheckConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, ServiceCheckInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("", response_model=list[ServiceCheckRead])
async def list_service_checks(
    target_id: int | None = Query(default=None, gt=0),
    service: ServiceCheckService = Depends(get_service_check_service),
) -> list[ServiceCheckRead]:
    return [ServiceCheckRead.model_validate(row) for row in await service.list_checks(target_id)]


@router.post("", response_model=ServiceCheckRead, status_code=status.HTTP_201_CREATED)
async def create_service_check(
    payload: ServiceCheckCreate,
    service: ServiceCheckService = Depends(get_service_check_service),
) -> ServiceCheckRead:
    try:
        return ServiceCheckRead.model_validate(await service.create(payload))
    except ServiceCheckError as error:
        raise _problem(error) from error


@router.patch("/{check_id}", response_model=ServiceCheckRead)
async def update_service_check(
    check_id: int,
    payload: ServiceCheckUpdate,
    service: ServiceCheckService = Depends(get_service_check_service),
) -> ServiceCheckRead:
    try:
        row = await service.update(check_id, payload.model_dump(exclude_unset=True))
        return ServiceCheckRead.model_validate(row)
    except ServiceCheckError as error:
        raise _problem(error) from error


@router.delete("/{check_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service_check(
    check_id: int,
    service: ServiceCheckService = Depends(get_service_check_service),
) -> None:
    try:
        await service.delete(check_id)
    except ServiceCheckError as error:
        raise _problem(error) from error


@router.get("/{check_id}/results", response_model=list[ServiceCheckResultRead])
async def service_check_results(
    check_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    service: ServiceCheckService = Depends(get_service_check_service),
) -> list[ServiceCheckResultRead]:
    try:
        rows = await service.results(check_id, limit=limit)
    except ServiceCheckError as error:
        raise _problem(error) from error
    return [ServiceCheckResultRead.model_validate(row) for row in rows]


@router.get("/{check_id}/rollups", response_model=list[ServiceCheckRollupRead])
async def service_check_rollups(
    check_id: int,
    hours: int = Query(default=24, ge=1, le=720),
    service: ServiceCheckService = Depends(get_service_check_service),
) -> list[ServiceCheckRollupRead]:
    try:
        rows = await service.rollups(check_id, hours=hours)
    except ServiceCheckError as error:
        raise _problem(error) from error
    return [ServiceCheckRollupRead.model_validate(row) for row in rows]


@router.post("/{check_id}/run", response_model=ServiceCheckResultRead)
async def run_service_check(
    check_id: int,
    service: ServiceCheckService = Depends(get_service_check_service),
) -> ServiceCheckResultRead:
    try:
        return ServiceCheckResultRead.model_validate(await service.run(check_id))
    except ServiceCheckError as error:
        raise _problem(error) from error


__all__ = ["get_service_check_service", "router"]
