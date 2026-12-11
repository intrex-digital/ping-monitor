"""The host routes.

Routes translate HTTP to the service and back; the rules themselves live in `services/hosts.py` and
`services/importing.py`.
"""

from typing import cast

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.models import User
from app.schemas.hosts import HostCreate, HostRead, HostUpdate
from app.schemas.imports import ImportPreviewRead, ImportResultRead
from app.services.hosts import (
    DuplicateAddressError,
    HostError,
    HostNotFoundError,
    HostService,
    InvalidHostError,
)
from app.services.importing import HostImportService, ImportFileError, sample_csv

router = APIRouter(prefix="/hosts", tags=["hosts"], dependencies=[Depends(get_current_user)])


def get_host_service(request: Request) -> HostService:
    """The host service the application was built with."""
    service = getattr(request.app.state, "hosts", None)
    if service is None:
        raise RuntimeError("the application was built without a host service")
    return cast(HostService, service)


def get_import_service(request: Request) -> HostImportService:
    """The import service the application was built with."""
    service = getattr(request.app.state, "imports", None)
    if service is None:
        raise RuntimeError("the application was built without an import service")
    return cast(HostImportService, service)


def _problem(error: HostError) -> HTTPException:
    """Turn a service refusal into the status the interface expects."""
    if isinstance(error, HostNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, DuplicateAddressError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, InvalidHostError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get(
    "/import/sample",
    summary="Download a sample CSV file",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
async def download_sample() -> Response:
    """The sample the import screen offers, so a user can see the shape of the file."""
    return Response(
        content=sample_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="hosts-sample.csv"'},
    )


@router.post(
    "/import/preview",
    response_model=ImportPreviewRead,
    summary="Check a CSV or TSV file without importing it",
)
async def preview_import(
    file: UploadFile = File(description="a CSV or TSV file of hosts"),
    service: HostImportService = Depends(get_import_service),
    _user: User = Depends(get_current_user),
) -> ImportPreviewRead:
    """Classify every row of the file as valid, duplicate or invalid."""
    data = await file.read()
    try:
        preview = await service.preview(data, file.filename or "")
    except ImportFileError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error

    return ImportPreviewRead.from_preview(preview)


@router.post(
    "/import",
    response_model=ImportResultRead,
    summary="Import the valid rows of a CSV or TSV file",
)
async def import_hosts(
    request: Request,
    file: UploadFile = File(description="a CSV or TSV file of hosts"),
    service: HostImportService = Depends(get_import_service),
    _user: User = Depends(get_current_user),
) -> ImportResultRead:
    """Add every valid row, skipping duplicates and invalid rows."""
    data = await file.read()
    try:
        result = await service.import_valid(data, file.filename or "")
    except ImportFileError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error

    audit(
        "hosts.imported",
        client=client_key(request),
        filename=file.filename,
        imported=result.imported,
        duplicates=result.duplicates,
        invalid=result.invalid,
    )
    return ImportResultRead.from_result(result)


@router.get("", response_model=list[HostRead], summary="List every host")
async def list_hosts(service: HostService = Depends(get_host_service)) -> list[HostRead]:
    """Every host, ordered by name."""
    hosts = await service.list_hosts()
    return [HostRead.model_validate(host) for host in hosts]


@router.post(
    "",
    response_model=HostRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a host",
)
async def create_host(
    payload: HostCreate,
    request: Request,
    service: HostService = Depends(get_host_service),
    _user: User = Depends(get_current_user),
) -> HostRead:
    """Add a host and start monitoring it."""
    try:
        host = await service.create(payload)
    except HostError as error:
        raise _problem(error) from error

    audit(
        "host.created",
        client=client_key(request),
        host_id=host.id,
        address=host.address,
    )
    return HostRead.model_validate(host)


@router.patch("/{host_id}", response_model=HostRead, summary="Edit or pause a host")
async def update_host(
    host_id: int,
    payload: HostUpdate,
    request: Request,
    service: HostService = Depends(get_host_service),
    _user: User = Depends(get_current_user),
) -> HostRead:
    """Change a host, or pause it by sending `enabled` alone."""
    try:
        host = await service.update(host_id, payload)
    except HostError as error:
        raise _problem(error) from error

    audit(
        "host.updated",
        client=client_key(request),
        host_id=host.id,
        enabled=host.enabled,
    )
    return HostRead.model_validate(host)


@router.delete(
    "/{host_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a host",
)
async def delete_host(
    host_id: int,
    request: Request,
    service: HostService = Depends(get_host_service),
    _user: User = Depends(get_current_user),
) -> None:
    """Remove a host, and its results and events with it."""
    try:
        await service.delete(host_id)
    except HostError as error:
        raise _problem(error) from error

    audit("host.deleted", client=client_key(request), host_id=host_id)
