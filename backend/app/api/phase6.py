"""Phase 6 inventory discovery and lightweight troubleshooting routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import PlainTextResponse

from app.api.deps import client_key, get_current_user
from app.schemas.phase6 import (
    DiscoveryRequest,
    DiscoveryRunRead,
    IpamAllocationRead,
    IpamCalculateRequest,
    IpamRangeRead,
    IpReservationRead,
    IpReservationWrite,
    MailHealthRead,
    MailHealthRequest,
    WolRequest,
)
from app.services.phase6 import (
    Phase6ConflictError,
    Phase6Error,
    Phase6InvalidError,
    Phase6NotFoundError,
    Phase6Service,
)

router = APIRouter(
    prefix="/phase6",
    tags=["inventory-tools"],
    dependencies=[Depends(get_current_user)],
)


def get_phase6(request: Request) -> Phase6Service:
    service = getattr(request.app.state, "phase6", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 6 service")
    return cast(Phase6Service, service)


def _problem(error: Phase6Error) -> HTTPException:
    if isinstance(error, Phase6NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase6ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, Phase6InvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("/ipam/calculate", response_model=IpamRangeRead)
async def calculate_ipam(
    payload: IpamCalculateRequest,
) -> IpamRangeRead:
    try:
        return Phase6Service.ipam_range(payload.cidr)
    except Phase6Error as error:
        raise _problem(error) from error


@router.get("/ipam/reservations", response_model=list[IpReservationRead])
async def list_reservations(
    subnet: str | None = None,
    service: Phase6Service = Depends(get_phase6),
) -> list[IpReservationRead]:
    rows = await service.reservations(subnet)
    return [IpReservationRead.model_validate(row) for row in rows]


@router.post(
    "/ipam/reservations",
    response_model=IpReservationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_reservation(
    payload: IpReservationWrite,
    service: Phase6Service = Depends(get_phase6),
) -> IpReservationRead:
    try:
        row = await service.create_reservation(payload)
    except Phase6Error as error:
        raise _problem(error) from error
    return IpReservationRead.model_validate(row)


@router.delete("/ipam/reservations/{reservation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_reservation(
    reservation_id: int,
    service: Phase6Service = Depends(get_phase6),
) -> Response:
    try:
        await service.delete_reservation(reservation_id)
    except Phase6Error as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/ipam/allocations", response_model=IpamAllocationRead)
async def allocation_report(
    payload: IpamCalculateRequest,
    service: Phase6Service = Depends(get_phase6),
) -> IpamAllocationRead:
    try:
        return await service.allocations(payload.cidr)
    except Phase6Error as error:
        raise _problem(error) from error


@router.get("/ipam/export.csv")
async def export_ipam(
    subnet: str | None = None,
    service: Phase6Service = Depends(get_phase6),
) -> PlainTextResponse:
    content = await service.export_reservations(subnet)
    return PlainTextResponse(
        content,
        headers={"Content-Disposition": 'attachment; filename="pingmonitor-ipam.csv"'},
        media_type="text/csv; charset=utf-8",
    )


@router.post("/ipam/import")
async def import_ipam(
    file: UploadFile,
    service: Phase6Service = Depends(get_phase6),
) -> dict[str, int]:
    content = await file.read(2_000_001)
    try:
        imported, conflicts = await service.import_reservations(content)
    except Phase6Error as error:
        raise _problem(error) from error
    return {"imported": imported, "conflicts": conflicts}


@router.post("/discovery", response_model=DiscoveryRunRead)
async def run_discovery(
    payload: DiscoveryRequest,
    service: Phase6Service = Depends(get_phase6),
) -> DiscoveryRunRead:
    try:
        return await service.discovery(payload)
    except Phase6Error as error:
        raise _problem(error) from error


@router.get("/discovery/runs", response_model=list[DiscoveryRunRead])
async def list_discovery_runs(
    service: Phase6Service = Depends(get_phase6),
) -> list[DiscoveryRunRead]:
    return await service.discovery_runs()


@router.get("/discovery/runs/{run_id}", response_model=DiscoveryRunRead)
async def get_discovery_run(
    run_id: int,
    service: Phase6Service = Depends(get_phase6),
) -> DiscoveryRunRead:
    try:
        return await service.discovery_run(run_id)
    except Phase6Error as error:
        raise _problem(error) from error


@router.post("/wol")
async def wake_on_lan(
    payload: WolRequest,
    request: Request,
    service: Phase6Service = Depends(get_phase6),
) -> dict[str, str]:
    try:
        return await service.wake_on_lan(
            payload.mac,
            payload.subnet,
            client=client_key(request),
        )
    except Phase6Error as error:
        raise _problem(error) from error


@router.post("/mail-health", response_model=MailHealthRead)
async def mail_health(
    payload: MailHealthRequest,
    service: Phase6Service = Depends(get_phase6),
) -> MailHealthRead:
    try:
        return await service.mail_health(
            domain=payload.domain,
            dkim_selector=payload.dkim_selector,
            blocklist_ip=payload.blocklist_ip,
            include_blocklists=payload.include_blocklists,
        )
    except Phase6Error as error:
        raise _problem(error) from error


__all__ = ["get_phase6", "router"]
