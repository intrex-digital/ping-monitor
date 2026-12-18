"""The on-demand ping and traceroute routes."""
 
from typing import cast
 
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
 
from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.network.lookup.validation import InvalidLookupInputError
from app.services.lookups import audit_lookup
from app.services.tools import InvalidTargetError, ToolBusyError, ToolService
from app.network.lookup.validation import validate_ports
 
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
 
 
class MacLookupRequest(BaseModel):
    """An on-demand IEEE vendor lookup."""
 
    address: str = Field(min_length=1, max_length=17)
 
 
class MxLookupRequest(BaseModel):
    """An on-demand DNS MX lookup."""
 
    domain: str = Field(min_length=1, max_length=253)
 
 
class PortScanRequest(BaseModel):
    """An on-demand TCP connect-scan of chosen ports."""

    target: str = Field(min_length=1, max_length=253)
    ports: str | None = Field(default=None, description="Comma-separated port numbers")


class IpLookupRequest(BaseModel):
    """An on-demand IP lookup."""

    address: str = Field(min_length=1, max_length=45)


class WhoisRequest(BaseModel):
    """An on-demand domain WHOIS lookup."""

    domain: str = Field(min_length=1, max_length=253)


class BgpRouteViewsRequest(BaseModel):
    """An on-demand BGP route-views lookup."""

    target: str = Field(min_length=1, max_length=45)


class HeNetGraphRequest(BaseModel):
    """An on-demand HE.Net graph link lookup."""

    target: str = Field(min_length=1, max_length=45)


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
 
 
@router.post(
    "/mac-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Resolve a MAC address to its IEEE vendor and stream the result",
)
async def start_mac_lookup(
    payload: MacLookupRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a MAC lookup. The result arrives on the live socket as it is ready."""
    client = client_key(request)
    try:
        run_id = await service.start_mac_lookup(payload.address, client=client)
    except InvalidLookupInputError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error
 
    audit_lookup("mac_lookup", client=client, target=payload.address, outcome="started")
    return RunStarted(run_id=run_id)
 
 
@router.post(
    "/mx-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a DNS MX lookup and stream the records",
)
async def start_mx_lookup(
    payload: MxLookupRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin an MX lookup. The records arrive on the live socket as they are ready."""
    client = client_key(request)
    try:
        run_id = await service.start_mx_lookup(payload.domain, client=client)
    except InvalidLookupInputError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error
 
    audit_lookup("mx_lookup", client=client, target=payload.domain, outcome="started")
    return RunStarted(run_id=run_id)
 
 
@router.post(
    "/sntp-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a read-only SNTP time check",
)
async def start_sntp_lookup(
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a time check. The server is configured by the operator, never by the caller."""
    client = client_key(request)
    try:
        run_id = await service.start_sntp_lookup(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error
 
    audit_lookup("sntp_lookup", client=client, target="configured server", outcome="started")
    return RunStarted(run_id=run_id)
 
 
@router.post(
    "/port-scan",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a bounded TCP connect-scan and stream the results",
)
async def start_port_scan(
    payload: PortScanRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a bounded TCP connect-scan. The caller chooses the target and the ports."""
    client = client_key(request)
    try:
        ports = validate_ports(payload.ports) if payload.ports is not None else None
        run_id = await service.start_port_scan(payload.target, ports, client=client)
    except InvalidLookupInputError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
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
 
    audit_lookup("port_scan", client=client, target=payload.target, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/ip-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an IP lookup and stream the result",
)
async def start_ip_lookup(
    payload: IpLookupRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin an IP lookup. The server uses bundled geolocation data only."""
    client = client_key(request)
    try:
        run_id = await service.start_ip_lookup(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("ip_lookup", client=client, target=payload.address, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/whois",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a domain WHOIS lookup and stream the result",
)
async def start_whois(
    payload: WhoisRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a domain WHOIS lookup. The server uses IANA dns.json bootstrap first, then port-43 fallback."""
    client = client_key(request)
    try:
        run_id = await service.start_whois(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("whois", client=client, target=payload.domain, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/bgp-route-views",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a BGP route-views lookup and stream the result",
)
async def start_bgp_route_views(
    payload: BgpRouteViewsRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Start a BGP route-views lookup. Returns prefixes and peers from the bundled RouteViews snapshot."""
    client = client_key(request)
    try:
        run_id = await service.start_bgp_route_views(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("bgp-route-views", client=client, target=payload.target, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/he-net-graph",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an HE.Net graph link lookup and stream the result",
)
async def start_he_net_graph(
    payload: HeNetGraphRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Start an HE.Net graph link lookup. Returns a validated HE.Net looking-glass URL."""
    client = client_key(request)
    try:
        run_id = await service.start_he_net_graph(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("he-net-graph", client=client, target=payload.target, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/asn-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an ASN lookup with RDAP and WHOIS fallback",
)
async def start_asn_lookup(
    payload: BgpRouteViewsRequest,
    request: Request,
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Start an ASN lookup. Returns RDAP data with WHOIS fallback."""
    client = client_key(request)
    # Normalise: the BgpRouteViewsRequest.target can be "AS12345" or "12345"
    target = payload.target
    if not target.upper().startswith("AS"):
        target = f"AS{payload.target}"
    try:
        run_id = await service.start_asn_lookup(client=client)
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("asn_lookup", client=client, target=target, outcome="started")
    return RunStarted(run_id=run_id)


__all__ = ["router"]