"""Authenticated device group, site, and membership management."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.api.deps import get_current_user
from app.models import DeviceGroup, Site, TargetGroupMembership
from app.schemas.inventory import (
    GroupMembershipRead,
    GroupRead,
    GroupTargetsUpdate,
    GroupUpdate,
    GroupWrite,
    SiteGroupsUpdate,
    SiteRead,
    SiteUpdate,
    SiteWrite,
)
from app.services.inventory import (
    InventoryConflictError,
    InventoryError,
    InventoryInvalidError,
    InventoryNotFoundError,
    InventoryService,
)

router = APIRouter(
    prefix="/inventory", tags=["inventory"], dependencies=[Depends(get_current_user)]
)


def get_inventory_service(request: Request) -> InventoryService:
    service = getattr(request.app.state, "inventory", None)
    if service is None:
        raise RuntimeError("the application was built without an inventory service")
    return cast(InventoryService, service)


def _problem(error: InventoryError) -> HTTPException:
    if isinstance(error, InventoryNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, InventoryConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, InventoryInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/groups", response_model=list[GroupRead])
async def list_groups(
    service: InventoryService = Depends(get_inventory_service),
) -> list[DeviceGroup]:
    return await service.groups()


@router.post("/groups", response_model=GroupRead, status_code=status.HTTP_201_CREATED)
async def create_group(
    payload: GroupWrite,
    service: InventoryService = Depends(get_inventory_service),
) -> DeviceGroup:
    try:
        return await service.create_group(payload)
    except InventoryError as error:
        raise _problem(error) from error


@router.patch("/groups/{group_id}", response_model=GroupRead)
async def update_group(
    group_id: int,
    payload: GroupUpdate,
    service: InventoryService = Depends(get_inventory_service),
) -> DeviceGroup:
    try:
        return await service.update_group(group_id, payload)
    except InventoryError as error:
        raise _problem(error) from error


@router.put("/groups/{group_id}/targets", status_code=status.HTTP_204_NO_CONTENT)
async def replace_group_targets(
    group_id: int,
    payload: GroupTargetsUpdate,
    service: InventoryService = Depends(get_inventory_service),
) -> Response:
    try:
        await service.replace_group_targets(group_id, payload.target_ids)
    except InventoryError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: int,
    service: InventoryService = Depends(get_inventory_service),
) -> Response:
    try:
        await service.delete_group(group_id)
    except InventoryError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sites", response_model=list[SiteRead])
async def list_sites(
    service: InventoryService = Depends(get_inventory_service),
) -> list[Site]:
    return await service.sites()


@router.post("/sites", response_model=SiteRead, status_code=status.HTTP_201_CREATED)
async def create_site(
    payload: SiteWrite,
    service: InventoryService = Depends(get_inventory_service),
) -> Site:
    try:
        return await service.create_site(payload)
    except InventoryError as error:
        raise _problem(error) from error


@router.patch("/sites/{site_id}", response_model=SiteRead)
async def update_site(
    site_id: int,
    payload: SiteUpdate,
    service: InventoryService = Depends(get_inventory_service),
) -> Site:
    try:
        return await service.update_site(site_id, payload)
    except InventoryError as error:
        raise _problem(error) from error


@router.put("/sites/{site_id}/groups", status_code=status.HTTP_204_NO_CONTENT)
async def replace_site_groups(
    site_id: int,
    payload: SiteGroupsUpdate,
    service: InventoryService = Depends(get_inventory_service),
) -> Response:
    try:
        await service.replace_site_groups(site_id, payload.group_ids)
    except InventoryError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_site(
    site_id: int,
    service: InventoryService = Depends(get_inventory_service),
) -> Response:
    try:
        await service.delete_site(site_id)
    except InventoryError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/memberships", response_model=list[GroupMembershipRead])
async def list_memberships(
    group_id: int | None = Query(default=None, gt=0),
    service: InventoryService = Depends(get_inventory_service),
) -> list[TargetGroupMembership]:
    return await service.memberships(group_id)


__all__ = ["get_inventory_service", "router"]
