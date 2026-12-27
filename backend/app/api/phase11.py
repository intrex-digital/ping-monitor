"""Users, roles, TOTP and enterprise directory routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user
from app.models import User
from app.schemas.phase11 import (
    DirectoryConfigRead,
    DirectoryConfigWrite,
    TotpSetupRead,
    TotpVerifyWrite,
    UserRead,
    UserUpdate,
    UserWrite,
)
from app.services.phase11 import (
    Phase11ConflictError,
    Phase11Error,
    Phase11InvalidError,
    Phase11NotFoundError,
    Phase11Service,
)

router = APIRouter(
    prefix="/phase11",
    tags=["users-enterprise-auth"],
    dependencies=[Depends(get_current_user)],
)


def get_phase11(request: Request) -> Phase11Service:
    service = getattr(request.app.state, "phase11", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 11 service")
    return cast(Phase11Service, service)


def _problem(error: Phase11Error) -> HTTPException:
    if isinstance(error, Phase11NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase11ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, Phase11InvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/users", response_model=list[UserRead])
async def list_users(
    service: Phase11Service = Depends(get_phase11),
) -> list[UserRead]:
    rows = await service.users()
    return [_user_read(user, site_ids) for user, site_ids in rows]


@router.post("/users", response_model=UserRead)
async def create_user(
    payload: UserWrite,
    service: Phase11Service = Depends(get_phase11),
) -> UserRead:
    try:
        user, site_ids = await service.create_user(payload)
    except Phase11Error as error:
        raise _problem(error) from error
    return _user_read(user, site_ids)


@router.patch("/users/{user_id}", response_model=UserRead)
async def update_user(
    user_id: int,
    payload: UserUpdate,
    service: Phase11Service = Depends(get_phase11),
) -> UserRead:
    try:
        user, site_ids = await service.update_user(user_id, payload)
    except Phase11Error as error:
        raise _problem(error) from error
    return _user_read(user, site_ids)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    service: Phase11Service = Depends(get_phase11),
) -> None:
    try:
        await service.delete_user(user_id)
    except Phase11Error as error:
        raise _problem(error) from error


@router.post("/users/{user_id}/totp/setup", response_model=TotpSetupRead)
async def totp_setup(
    user_id: int,
    service: Phase11Service = Depends(get_phase11),
) -> TotpSetupRead:
    try:
        return await service.totp_setup(user_id)
    except Phase11Error as error:
        raise _problem(error) from error


@router.post("/users/{user_id}/totp/verify")
async def totp_verify(
    user_id: int,
    payload: TotpVerifyWrite,
    service: Phase11Service = Depends(get_phase11),
) -> dict[str, bool]:
    try:
        return {"enabled": await service.totp_verify(user_id, payload.code)}
    except Phase11Error as error:
        raise _problem(error) from error


@router.post("/users/{user_id}/totp/disable", status_code=status.HTTP_204_NO_CONTENT)
async def totp_disable(
    user_id: int,
    service: Phase11Service = Depends(get_phase11),
) -> None:
    try:
        await service.disable_totp(user_id)
    except Phase11Error as error:
        raise _problem(error) from error


@router.get("/directory", response_model=DirectoryConfigRead)
async def directory_config(
    service: Phase11Service = Depends(get_phase11),
) -> DirectoryConfigRead:
    return await service.directory_config()


@router.put("/directory", response_model=DirectoryConfigRead)
async def save_directory(
    payload: DirectoryConfigWrite,
    service: Phase11Service = Depends(get_phase11),
) -> DirectoryConfigRead:
    try:
        return await service.save_directory_config(payload)
    except Phase11Error as error:
        raise _problem(error) from error


def _user_read(user: User, site_ids: list[int]) -> UserRead:
    return UserRead(
        id=user.id,
        username=user.username,
        role=getattr(user, "role", "admin"),
        enabled=getattr(user, "enabled", True),
        totp_enabled=getattr(user, "totp_enabled", False),
        directory_subject=getattr(user, "directory_subject", None),
        failed_attempts=getattr(user, "failed_attempts", 0),
        locked_until=getattr(user, "locked_until", None),
        site_ids=site_ids,
        created_at=user.created_at,
    )


__all__ = ["get_phase11", "router"]
