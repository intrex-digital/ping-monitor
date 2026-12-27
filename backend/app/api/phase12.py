"""Public access, update hardening and database backup routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user
from app.schemas.phase12 import (
    BackupRead,
    HardeningStatus,
    HardeningUpdate,
    RestoreWrite,
)
from app.services.phase12 import (
    Phase12Error,
    Phase12InvalidError,
    Phase12NotFoundError,
    Phase12Service,
)

router = APIRouter(
    prefix="/phase12",
    tags=["hardening-backups"],
    dependencies=[Depends(get_current_user)],
)


def get_phase12(request: Request) -> Phase12Service:
    service = getattr(request.app.state, "phase12", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 12 service")
    return cast(Phase12Service, service)


def _problem(error: Phase12Error) -> HTTPException:
    if isinstance(error, Phase12NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase12InvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/hardening", response_model=HardeningStatus)
async def hardening_status(
    service: Phase12Service = Depends(get_phase12),
) -> HardeningStatus:
    return await service.status()


@router.put("/hardening", response_model=HardeningStatus)
async def update_hardening(
    payload: HardeningUpdate,
    service: Phase12Service = Depends(get_phase12),
) -> HardeningStatus:
    try:
        return await service.update(payload)
    except Phase12Error as error:
        raise _problem(error) from error


@router.get("/backups", response_model=list[BackupRead])
async def backups(
    service: Phase12Service = Depends(get_phase12),
) -> list[BackupRead]:
    rows = await service.records()
    return [
        BackupRead(
            id=row.id,
            kind=row.kind,
            status=row.status,
            sha256=row.sha256,
            size_bytes=row.size_bytes,
            encrypted=row.encrypted,
            verified=row.verified,
            file_name=row.file_name,
            error_detail=row.error_detail,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/backups", response_model=BackupRead)
async def create_backup(
    service: Phase12Service = Depends(get_phase12),
) -> BackupRead:
    try:
        row = await service.create_backup()
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=type(error).__name__,
        ) from error
    return BackupRead(
        id=row.id,
        kind=row.kind,
        status=row.status,
        sha256=row.sha256,
        size_bytes=row.size_bytes,
        encrypted=row.encrypted,
        verified=row.verified,
        file_name=row.file_name,
        error_detail=row.error_detail,
        created_at=row.created_at,
    )


@router.post("/restore")
async def restore_backup(
    payload: RestoreWrite,
    service: Phase12Service = Depends(get_phase12),
) -> dict[str, str]:
    try:
        await service.restore_backup(payload.backup_id, payload.confirmation)
    except Phase12Error as error:
        raise _problem(error) from error
    return {"status": "restore_started"}


__all__ = ["get_phase12", "router"]
