"""Scoped API tokens, metrics and exports."""

from __future__ import annotations

import os
from typing import cast

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from app.api.deps import get_current_user
from app.schemas.phase10 import (
    ApiTokenCreated,
    ApiTokenRead,
    ApiTokenWrite,
)
from app.services.phase10 import (
    Phase10Error,
    Phase10InvalidError,
    Phase10NotFoundError,
    Phase10Service,
)

router = APIRouter(
    prefix="/phase10",
    tags=["api-automation"],
    dependencies=[Depends(get_current_user)],
)
metrics_router = APIRouter(prefix="/metrics", tags=["metrics"])
export_router = APIRouter(prefix="/exports", tags=["exports"])


def get_phase10(request: Request) -> Phase10Service:
    service = getattr(request.app.state, "phase10", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 10 service")
    return cast(Phase10Service, service)


def _problem(error: Phase10Error) -> HTTPException:
    if isinstance(error, Phase10NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase10InvalidError):
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/tokens", response_model=list[ApiTokenRead])
async def list_tokens(
    service: Phase10Service = Depends(get_phase10),
) -> list[ApiTokenRead]:
    rows = await service.list_tokens()
    return [
        ApiTokenRead(
            id=row.id,
            name=row.name,
            prefix=row.prefix,
            scopes=row.scopes_json,
            enabled=row.enabled,
            expires_at=row.expires_at,
            last_used_at=row.last_used_at,
            revoked_at=row.revoked_at,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/tokens", response_model=ApiTokenCreated)
async def create_token(
    payload: ApiTokenWrite,
    service: Phase10Service = Depends(get_phase10),
) -> ApiTokenCreated:
    try:
        row, token = await service.create_token(payload)
    except Phase10Error as error:
        raise _problem(error) from error
    return ApiTokenCreated(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        scopes=row.scopes_json,
        enabled=row.enabled,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        token=token,
    )


@router.post("/tokens/{token_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_token(
    token_id: int,
    service: Phase10Service = Depends(get_phase10),
) -> None:
    try:
        await service.revoke_token(token_id)
    except Phase10Error as error:
        raise _problem(error) from error


@router.post("/tokens/{token_id}/rotate", response_model=ApiTokenCreated)
async def rotate_token(
    token_id: int,
    service: Phase10Service = Depends(get_phase10),
) -> ApiTokenCreated:
    try:
        row, token = await service.rotate_token(token_id)
    except Phase10Error as error:
        raise _problem(error) from error
    return ApiTokenCreated(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        scopes=row.scopes_json,
        enabled=row.enabled,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        token=token,
    )


@metrics_router.get("", response_class=Response)
async def prometheus_metrics(
    request: Request,
    service: Phase10Service = Depends(get_phase10),
    authorization: str | None = Header(default=None),
) -> Response:
    if os.environ.get("PINGMONITOR_METRICS_ENABLED", "0") != "1":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="metrics disabled")
    try:
        await service.authenticate(request, "metrics:read")
    except Phase10Error as error:
        raise _problem(error) from error
    return Response(
        content=await service.metrics(),
        media_type="text/plain; version=0.0.4",
    )


@export_router.get("", response_class=Response)
async def export_csv(
    request: Request,
    scope: str = "targets",
    service: Phase10Service = Depends(get_phase10),
) -> Response:
    try:
        await service.authenticate(request, "export")
    except Phase10Error as error:
        raise _problem(error) from error
    if scope not in {"targets", "incidents", "telemetry", "topology"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="unsupported export scope",
        )
    content = await service.export_csv(scope)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pingmonitor-{scope}.csv"'},
    )


__all__ = ["export_router", "metrics_router", "router"]
