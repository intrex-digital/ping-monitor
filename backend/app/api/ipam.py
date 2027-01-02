"""Organization prefixes, address records, and IANA special-purpose references."""

from __future__ import annotations

from datetime import date
from typing import Literal, cast

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)

from app.api.deps import get_current_user
from app.models import User
from app.schemas.ipam import (
    IanaSpecialPrefixRead,
    IanaSyncRead,
    IpamAddressPageRead,
    IpamAddressRead,
    IpamAssignmentRead,
    IpamAssignmentWrite,
    IpamAuditEventRead,
    IpamBlockReportRead,
    IpamCustomerRead,
    IpamCustomerWrite,
    IpamImportBatchRead,
    IpamImportCommitWrite,
    IpamImportMapping,
    IpamImportPreviewRead,
    IpamMergeWrite,
    IpamMonitoringRead,
    IpamMonitoringSettings,
    IpamOperationPreview,
    IpamPrefixRead,
    IpamPrefixWrite,
    IpamRegistryBlockRead,
    IpamRegistryBlockWrite,
    IpamReleaseWrite,
    IpamReservationWrite,
    IpamResizeWrite,
    IpamRouteSummaryRead,
    IpamRouteSummaryWrite,
    IpamSearchRead,
    IpamSplitWrite,
    IpamSubnetWrite,
)
from app.services.ipam import (
    IpamConflictError,
    IpamError,
    IpamInvalidError,
    IpamNotFoundError,
    IpamService,
)
from app.services.ipam_import import MAX_IPAM_IMPORT_BYTES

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


@router.get("/customers", response_model=list[IpamCustomerRead])
async def list_customers(
    query: str | None = None,
    active_only: bool = False,
    service: IpamService = Depends(get_ipam),
) -> list[IpamCustomerRead]:
    try:
        return await service.customers(query=query, include_inactive=not active_only)
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/customers",
    response_model=IpamCustomerRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_customer(
    payload: IpamCustomerWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamCustomerRead:
    try:
        return await service.create_customer(payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.put("/customers/{customer_id}", response_model=IpamCustomerRead)
async def update_customer(
    customer_id: int,
    payload: IpamCustomerWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamCustomerRead:
    try:
        return await service.update_customer(customer_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/registry-blocks", response_model=list[IpamRegistryBlockRead])
async def list_registry_blocks(
    service: IpamService = Depends(get_ipam),
) -> list[IpamRegistryBlockRead]:
    return await service.registry_blocks()


@router.get("/registry-blocks/export/apnic.txt")
@router.get("/registry-blocks/export/apnic.pdf")
async def export_apnic_registry_draft(
    service: IpamService = Depends(get_ipam),
) -> Response:
    return Response(
        await service.export_apnic_registry_draft(),
        headers={"Content-Disposition": 'attachment; filename="pulsemonitor-apnic-draft.pdf"'},
        media_type="application/pdf",
    )


@router.get("/imports/template.csv")
async def ipam_import_template() -> Response:
    content = (
        "CIDR,Name,VRF,Source,Source type,Provider,Contract reference,Netname,"
        "Parent CIDR,Customer,Order reference,Assignment kind,Start date,End date,"
        "Allocation date,Expiry date,Status,Kind,Description\n"
    )
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pulsemonitor-ipam-template.csv"'},
    )


@router.get("/imports", response_model=list[IpamImportBatchRead])
async def list_ipam_import_batches(
    limit: int = 100,
    service: IpamService = Depends(get_ipam),
) -> list[IpamImportBatchRead]:
    try:
        return await service.import_batches(limit=limit)
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/imports/preview",
    response_model=IpamImportPreviewRead,
    status_code=status.HTTP_201_CREATED,
)
async def preview_ipam_import(
    file: UploadFile = File(),
    mapping: str = Form(),
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamImportPreviewRead:
    try:
        parsed_mapping = IpamImportMapping.model_validate_json(mapping)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Import mapping must be valid JSON matching the IPAM mapping schema",
        ) from error
    content = await file.read(MAX_IPAM_IMPORT_BYTES + 1)
    if len(content) > MAX_IPAM_IMPORT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="IPAM import files cannot exceed 20 MB",
        )
    try:
        return await service.preview_import(
            file.filename or "ipam-import.csv",
            content,
            parsed_mapping,
            actor=user.username,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.post("/imports/{batch_id}/commit", response_model=IpamImportBatchRead)
async def commit_ipam_import(
    batch_id: int,
    payload: IpamImportCommitWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamImportBatchRead:
    try:
        return await service.commit_import(batch_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.post("/imports/{batch_id}/undo", response_model=IpamImportBatchRead)
async def undo_ipam_import(
    batch_id: int,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamImportBatchRead:
    try:
        return await service.undo_import(batch_id, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.put(
    "/prefixes/{prefix_id}/registry",
    response_model=IpamRegistryBlockRead,
)
async def save_registry_block(
    prefix_id: int,
    payload: IpamRegistryBlockWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamRegistryBlockRead:
    try:
        return await service.save_registry_block(prefix_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.get(
    "/assignments",
    response_model=list[IpamAssignmentRead],
)
async def list_assignment_history(
    customer_id: int | None = None,
    root_prefix_id: int | None = None,
    subnet_id: int | None = None,
    status: Literal["active", "released", "cancelled"] | None = None,
    assignment_kind: Literal["assignment", "sub-allocation"] | None = None,
    search: str | None = None,
    start_date_from: date | None = None,
    start_date_to: date | None = None,
    end_date_from: date | None = None,
    end_date_to: date | None = None,
    service: IpamService = Depends(get_ipam),
) -> list[IpamAssignmentRead]:
    try:
        return await service.all_assignment_history(
            customer_id=customer_id,
            root_prefix_id=root_prefix_id,
            subnet_id=subnet_id,
            status=status,
            assignment_kind=assignment_kind,
            search=search,
            start_date_from=start_date_from,
            start_date_to=start_date_to,
            end_date_from=end_date_from,
            end_date_to=end_date_to,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.get(
    "/prefixes/{prefix_id}/assignments",
    response_model=list[IpamAssignmentRead],
)
async def list_prefix_assignments(
    prefix_id: int,
    service: IpamService = Depends(get_ipam),
) -> list[IpamAssignmentRead]:
    try:
        return await service.assignment_history(prefix_id)
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes/{prefix_id}/assignments",
    response_model=IpamAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def assign_prefix(
    prefix_id: int,
    payload: IpamAssignmentWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamAssignmentRead:
    try:
        return await service.assign_prefix(prefix_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.post("/prefixes/{prefix_id}/release", response_model=IpamPrefixRead)
async def release_prefix(
    prefix_id: int,
    payload: IpamReleaseWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.release_prefix(prefix_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/search", response_model=IpamSearchRead)
async def search_managed_address(
    ip: str,
    service: IpamService = Depends(get_ipam),
) -> IpamSearchRead:
    try:
        return await service.search_address(ip)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/reports/blocks", response_model=list[IpamBlockReportRead])
async def block_reports(
    service: IpamService = Depends(get_ipam),
) -> list[IpamBlockReportRead]:
    return await service.block_reports()


@router.get("/reports/customers")
async def customer_reports(
    service: IpamService = Depends(get_ipam),
) -> list[dict[str, object]]:
    return await service.customer_reports()


@router.get("/reports/providers")
async def provider_reports(
    service: IpamService = Depends(get_ipam),
) -> list[dict[str, object]]:
    return await service.provider_reports()


@router.get("/reports/return-obligations")
async def return_obligation_reports(
    service: IpamService = Depends(get_ipam),
) -> list[dict[str, object]]:
    return await service.report_data("return-obligations")


@router.get("/reports/{report_name}/export")
async def export_ipam_report(
    report_name: str,
    file_format: Literal["pdf"] = "pdf",
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        content, media_type = await service.export_report(report_name, file_format)
    except IpamError as error:
        raise _problem(error) from error
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="pulsemonitor-ipam-{report_name}.pdf"'
            )
        },
    )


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
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.create_prefix(payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.put("/prefixes/{prefix_id}", response_model=IpamPrefixRead)
async def update_prefix(
    prefix_id: int,
    payload: IpamPrefixWrite,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead:
    try:
        return await service.update_prefix(prefix_id, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.delete(
    "/prefixes/{prefix_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Retire a prefix while preserving its history",
)
async def delete_prefix(
    prefix_id: int,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        await service.delete_prefix(prefix_id, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/prefixes/{prefix_id}/subnets",
    response_model=IpamPrefixRead | IpamOperationPreview,
)
async def allocate_subnet(
    prefix_id: int,
    payload: IpamSubnetWrite,
    dry_run: bool = False,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead | IpamOperationPreview:
    try:
        return await service.allocate_subnet(
            prefix_id,
            payload,
            actor=user.username,
            dry_run=dry_run,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes/{prefix_id}/split",
    response_model=list[IpamPrefixRead] | IpamOperationPreview,
)
async def split_prefix(
    prefix_id: int,
    payload: IpamSplitWrite,
    dry_run: bool = False,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> list[IpamPrefixRead] | IpamOperationPreview:
    try:
        return await service.split_prefix(
            prefix_id,
            payload,
            actor=user.username,
            dry_run=dry_run,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes/merge",
    response_model=IpamPrefixRead | IpamOperationPreview,
)
async def merge_prefixes(
    payload: IpamMergeWrite,
    dry_run: bool = False,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead | IpamOperationPreview:
    try:
        return await service.merge_prefixes(payload, actor=user.username, dry_run=dry_run)
    except IpamError as error:
        raise _problem(error) from error


@router.post(
    "/prefixes/{prefix_id}/resize",
    response_model=IpamPrefixRead | IpamOperationPreview,
)
async def resize_prefix(
    prefix_id: int,
    payload: IpamResizeWrite,
    dry_run: bool = False,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamPrefixRead | IpamOperationPreview:
    try:
        return await service.resize_prefix(
            prefix_id,
            payload,
            actor=user.username,
            dry_run=dry_run,
        )
    except IpamError as error:
        raise _problem(error) from error


@router.post("/routes/summarize", response_model=IpamRouteSummaryRead)
async def summarize_routes(
    payload: IpamRouteSummaryWrite,
    service: IpamService = Depends(get_ipam),
) -> IpamRouteSummaryRead:
    try:
        return await service.summarize_routes(payload)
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
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamAddressRead:
    try:
        return await service.save_reservation(prefix_id, address, payload, actor=user.username)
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
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamAddressRead:
    try:
        return await service.save_reservation(prefix_id, address, payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.delete(
    "/prefixes/{prefix_id}/addresses/{address}/reservation",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_address_record(
    prefix_id: int,
    address: str,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        await service.delete_reservation(prefix_id, address, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/monitoring", response_model=IpamMonitoringRead)
async def get_ipam_monitoring(
    service: IpamService = Depends(get_ipam),
) -> IpamMonitoringRead:
    try:
        return await service.monitoring()
    except IpamError as error:
        raise _problem(error) from error


@router.get("/monitoring/settings", response_model=IpamMonitoringSettings)
async def get_ipam_monitoring_settings(
    service: IpamService = Depends(get_ipam),
) -> IpamMonitoringSettings:
    try:
        return await service.monitoring_settings()
    except IpamError as error:
        raise _problem(error) from error


@router.put("/monitoring/settings", response_model=IpamMonitoringSettings)
async def update_ipam_monitoring_settings(
    payload: IpamMonitoringSettings,
    user: User = Depends(get_current_user),
    service: IpamService = Depends(get_ipam),
) -> IpamMonitoringSettings:
    try:
        return await service.update_monitoring_settings(payload, actor=user.username)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/audit-events", response_model=list[IpamAuditEventRead])
async def list_ipam_audit_events(
    prefix_id: int | None = None,
    limit: int = 100,
    service: IpamService = Depends(get_ipam),
) -> list[IpamAuditEventRead]:
    try:
        return await service.audit_events(prefix_id=prefix_id, limit=limit)
    except IpamError as error:
        raise _problem(error) from error


@router.get("/prefixes/{prefix_id}/reservations.csv")
@router.get("/prefixes/{prefix_id}/reservations.pdf")
async def export_reservations(
    prefix_id: int,
    service: IpamService = Depends(get_ipam),
) -> Response:
    try:
        content = await service.export_reservations(prefix_id)
    except IpamError as error:
        raise _problem(error) from error
    return Response(
        content,
        headers={
            "Content-Disposition": (
                'attachment; filename="pulsemonitor-prefix-reservations.pdf"'
            )
        },
        media_type="application/pdf",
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
