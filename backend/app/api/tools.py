"""The on-demand ping and traceroute routes."""

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.services.tools import InvalidTargetError, ToolBusyError, ToolService

router = APIRouter(prefix="/tools", tags=["tools"], dependencies=[Depends(get_current_user)])


def get_tools(request: Request) -> ToolService:
    """The tool service the application was built with."""
    service = getattr(request.app.state, "tools", None)
    if service is None:
        raise RuntimeError("the application was built without a tool service")
    return cast(ToolService, service)


class PingRequest(BaseModel):
    """An on-demand ping."""

    address: str = Field(min_length=1, max_length=253)
    count: int = Field(default=4, ge=1, le=20)


class TracerouteRequest(BaseModel):
    """An on-demand traceroute."""

    address: str = Field(min_length=1, max_length=253)


class PathpingRequest(BaseModel):
    """An on-demand pathping."""

    address: str = Field(min_length=1, max_length=253)


class NslookupRequest(BaseModel):
    """An on-demand DNS lookup."""

    address: str = Field(min_length=1, max_length=253)


class RunStarted(BaseModel):
    """The id the browser watches the live channel for."""

    run_id: str


@router.post(
    "/ping",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a ping and stream it over the live channel",
)
async def start_ping(
    payload: PingRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a ping. The lines arrive on the live socket as they happen."""
    try:
        run_id = await service.start_ping(payload.address, payload.count)
    except InvalidTargetError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit(
        "tool.ping",
        client=client_key(request),
        address=payload.address,
        count=payload.count,
        run=run_id,
    )
    return RunStarted(run_id=run_id)


@router.post(
    "/traceroute",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a traceroute and stream it over the live channel",
)
async def start_traceroute(
    payload: TracerouteRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a traceroute, one hop at a time, up to thirty hops."""
    try:
        run_id = await service.start_traceroute(payload.address)
    except InvalidTargetError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit("tool.traceroute", client=client_key(request), address=payload.address, run=run_id)
    return RunStarted(run_id=run_id)


@router.post(
    "/pathping",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a pathping and stream per-hop loss and latency",
)
async def start_pathping(
    payload: PathpingRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Probe each hop several times and stream sent/received/loss/latency statistics."""
    try:
        run_id = await service.start_pathping(payload.address)
    except InvalidTargetError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit("tool.pathping", client=client_key(request), address=payload.address, run=run_id)
    return RunStarted(run_id=run_id)


@router.post(
    "/nslookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a detailed DNS lookup",
)
async def start_nslookup(
    payload: NslookupRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Resolve a name through the system resolver and stream every IPv4 address and timing."""
    try:
        run_id = await service.start_nslookup(payload.address)
    except InvalidTargetError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit("tool.nslookup", client=client_key(request), address=payload.address, run=run_id)
    return RunStarted(run_id=run_id)


__all__ = ["router"]
