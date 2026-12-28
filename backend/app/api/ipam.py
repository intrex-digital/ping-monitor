"""Organization prefixes, address records, and IANA special-purpose references."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import PlainTextResponse

from app.api.deps import get_current_user
from app.schemas.ipam import (
    IanaSpecialPrefixRead,
    IanaSyncRead,
    IpamAddressPageRead,
    IpamAddressRead,
    IpamPrefixRead,
    IpamPrefixWrite,
    IpamReservationWrite,
    IpamSubnetWrite,
)
from app.services.ipam import (
    IpamConflictError,
    IpamError,
    IpamInvalidError,
    IpamNotFoundError,
    IpamService,
)

router = APIRouter(
    prefix="/ipam", tags=["ip-address-management"], dependencies=[Depends(get_current_user)]
)


def get_ipam(request: Request) -> IpamService:
    service = getattr(request.app.state, "ipam", None)
    if service is None:
        raise RuntimeError("the application was built without the IPAM service")
    return cast(IpamService, service)


def _problem(error: IpamError) -> HTTPException:
    if isinstance(error, IpamNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, IpamConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, IpamInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/prefixes", response_model=list[IpamPrefixRead])
async def list_prefixes(
    query: str | None = None,
    family: int | None = None,
    vrf: str | None = None,
    limit: int = 200,
    service: IpamService = Depends(get_ipam),
) -> list[IpamPrefixRead]:
    try:
        if family not in (None, 4, 6):
            raise IpamInvalidError("Address family must be 4 or 6")
        return await service.prefixes(query=query, family=family, vrf=vrf, limit=limit)
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes",
    response_model=IpamPrefixRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_prefix(
    payload: IpamPrefixWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.create_prefix(payload)
    except IpamError as error:
        raise _problem(error) from error


@router.put("/prefixes/{prefix_id}", response_model=IpamPrefixRead)
async def update_prefix(
    prefix_id: int,
    payload: IpamPrefixWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.update_prefix(prefix_id, payload)
    except IpamError as error:
        raise _problem(error) from error


@router.delete("/prefixes/{prefix_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prefix(
    prefix_id: int,
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        await service.delete_prefix(prefix_id)
    except IpamError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/prefixes/{prefix_id}/subnets", response_model=IpamPrefixRead)
async def allocate_subnet(
    prefix_id: int,
    payload: IpamSubnetWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.allocate_subnet(prefix_id, payload)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/prefixes/{prefix_id}/addresses", response_model=IpamAddressPageRead)
async def list_addresses(
    prefix_id: int,
    cursor: str = "0",
    page_size: int = 100,
    search: str | None = None,
    service: IpamService = Depends(get_ipam),
) -> IpamAddressPageRead:
    try:
        return await service.address_page(
            prefix_id,
            cursor=cursor,
            page_size=page_size,
            search=search,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes/{prefix_id}/addresses/{address}/reservation",
    response_model=IpamAddressRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_address_record(
    prefix_id: int,
    address: str,
    payload: IpamReservationWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamAddressRead:
    try:
        return await service.save_reservation(prefix_id, address, payload)
    except IpamError as error:
        raise _problem(error) from error


@router.put(
    "/prefixes/{prefix_id}/addresses/{address}/reservation",
    response_model=IpamAddressRead,
)
async def update_address_record(
    prefix_id: int,
    address: str,
    payload: IpamReservationWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamAddressRead:
    try:
        return await service.save_reservation(prefix_id, address, payload)
    except IpamError as error:
        raise _problem(error) from error


@router.delete(
    "/prefixes/{prefix_id}/addresses/{address}/reservation",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_address_record(
    prefix_id: int,
    address: str,
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        await service.delete_reservation(prefix_id, address)
    except IpamError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/prefixes/{prefix_id}/reservations.csv")
async def export_reservations(
    prefix_id: int,
    service: IpamService = Depends(get_ipam),
) -> PlainTextResponse:
    try:
        content = await service.export_reservations(prefix_id)
    except IpamError as error:
        raise _problem(error) from error
    return PlainTextResponse(
        content,
        headers={"Content-Disposition": 'attachment; filename="pulsemonitor-ipam.csv"'},
        media_type="text/csv; charset=utf-8",
    )


@router.get("/iana", response_model=list[IanaSpecialPrefixRead])
async def list_iana_prefixes(
    family: int | None = None,
    query: str | None = None,
    limit: int = 500,
    service: IpamService = Depends(get_ipam),
) -> list[IanaSpecialPrefixRead]:
    try:
        if family not in (None, 4, 6):
            raise IpamInvalidError("Address family must be 4 or 6")
        return await service.iana_registry(family=family, query=query, limit=limit)
    except IpamError as error:
        raise _problem(error) from error


@router.post("/iana/sync", response_model=IanaSyncRead)
async def sync_iana_prefixes(
    service: IpamService = Depends(get_ipam),
) -> IanaSyncRead:
    try:
        return await service.sync_iana_registry()
    except IpamError as error:
        raise _problem(error) from error


__all__ = ["get_ipam", "router"]
