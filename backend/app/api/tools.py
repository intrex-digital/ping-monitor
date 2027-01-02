"""The on-demand ping, traceroute and network lookup routes."""

from typing import Any, Literal, cast

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.models import User
from app.network.lookup.errors import LookupDisabledError
from app.network.lookup.validation import InvalidLookupInputError, validate_ports
from app.services.lookups import audit_lookup
from app.services.pdf_export import build_pdf
from app.services.tools import InvalidTargetError, ToolBusyError, ToolRunSnapshot, ToolService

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


class DnsLookupRequest(BaseModel):
    """An on-demand multi-record DNS lookup."""

    query: str = Field(min_length=1, max_length=253)
    record_type: str = Field(default="ALL", min_length=1, max_length=10)
    resolver: str | None = Field(default=None, max_length=253)


class SntpLookupRequest(BaseModel):
    """An on-demand SNTP time check against the configured server or a curated NTP pool."""

    organization: str | None = Field(default=None, max_length=64)


class PortScanRequest(BaseModel):
    """An on-demand TCP connect-scan of chosen ports."""

    target: str | None = Field(default=None, min_length=1, max_length=253)
    address: str | None = Field(default=None, min_length=1, max_length=253)
    ports: str | None = Field(
        default=None,
        max_length=600,
        description="Preset name (common, web, mail) or comma-separated port numbers",
    )


class IpLookupRequest(BaseModel):
    """An on-demand IP lookup for an IPv4/IPv6 address or hostname."""

    address: str = Field(min_length=1, max_length=253)


class IpBlacklistRequest(BaseModel):
    """An on-demand DNSBL check for a public IPv4 or IPv6 address."""

    address: str = Field(min_length=1, max_length=45)


class DomainWhoisRequest(BaseModel):
    """An on-demand domain WHOIS/RDAP lookup."""

    domain: str = Field(min_length=1, max_length=253)


class BgpInfoRequest(BaseModel):
    """An on-demand BGP information lookup across the eight views."""

    asn: str = Field(min_length=1, max_length=16)
    view: str = Field(default="info", min_length=1, max_length=16)


class RunStarted(BaseModel):
    """The id the browser watches the live channel for."""

    run_id: str


class ToolRunRead(BaseModel):
    """A recent run and its retained live events."""

    run_id: str
    tool: str
    status: Literal["running", "finished", "failed"]
    events: list[dict[str, Any]]


class ToolExportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    columns: list[str] = Field(min_length=1, max_length=40)
    rows: list[list[Any]] = Field(max_length=10000)


@router.get(
    "/status",
    summary="List which lookup sources are enabled and why disabled ones are off",
)
async def lookup_status(service: ToolService = Depends(get_tools)) -> dict[str, object]:
    """Return explicit on/off states and attribution for the lookup tools."""
    return service.lookup_status()


@router.post("/export/pdf")
async def export_tool_result(payload: ToolExportRequest) -> Response:
    content = build_pdf(
        payload.title,
        subtitle="Network tool result",
        columns=payload.columns,
        rows=payload.rows,
    )
    safe_name = (
        "".join(char if char.isalnum() else "-" for char in payload.title).strip("-").lower()
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name or "tool-result"}.pdf"'},
    )


@router.get(
    "/runs/{run_id}",
    response_model=ToolRunRead,
    summary="Read retained events for a recent tool run",
)
async def read_tool_run(
    run_id: str,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> ToolRunRead:
    """Recover a run after reconnecting, or report when its bounded history has expired."""
    snapshot: ToolRunSnapshot | None = service.get_run(run_id, owner_id=user.id)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="tool run is no longer available; start a new run",
        )
    return ToolRunRead(
        run_id=snapshot.run_id,
        tool=snapshot.tool,
        status=snapshot.status,
        events=list(snapshot.events),
    )


@router.post(
    "/ping",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a ping and stream it over the live channel",
)
async def start_ping(
    payload: PingRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a ping. The lines arrive on the live socket as they happen."""
    try:
        run_id = await service.start_ping(payload.address, payload.count, owner_id=user.id)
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a traceroute, one hop at a time, up to thirty hops."""
    try:
        run_id = await service.start_traceroute(payload.address, owner_id=user.id)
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Probe each hop several times and stream sent/received/loss/latency statistics."""
    try:
        run_id = await service.start_pathping(payload.address, owner_id=user.id)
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Resolve a name through the system resolver and stream every IPv4 address and timing."""
    try:
        run_id = await service.start_nslookup(payload.address, owner_id=user.id)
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a MAC lookup. The result arrives on the live socket as it is ready."""
    client = client_key(request)
    try:
        run_id = await service.start_mac_lookup(payload.address, client=client, owner_id=user.id)
    except (InvalidLookupInputError, LookupDisabledError) as error:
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin an MX lookup. The records arrive on the live socket as they are ready."""
    client = client_key(request)
    try:
        run_id = await service.start_mx_lookup(payload.domain, client=client, owner_id=user.id)
    except (InvalidLookupInputError, LookupDisabledError) as error:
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
    "/dns-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a multi-record DNS lookup and stream the records",
)
async def start_dns_lookup(
    payload: DnsLookupRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a DNS lookup for A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA, or ALL."""
    client = client_key(request)
    try:
        run_id = await service.start_dns_lookup(
            payload.query,
            payload.record_type,
            resolver=payload.resolver,
            client=client,
            owner_id=user.id,
        )
    except (InvalidLookupInputError, LookupDisabledError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup(
        "dns_lookup",
        client=client,
        target=payload.query,
        outcome="started",
        record_type=payload.record_type,
    )
    return RunStarted(run_id=run_id)


@router.post(
    "/sntp-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a read-only SNTP time check",
)
async def start_sntp_lookup(
    request: Request,
    payload: SntpLookupRequest | None = Body(default=None),
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a time check against the configured server or a curated NTP pool organisation."""
    client = client_key(request)
    organization = None if payload is None else payload.organization
    try:
        run_id = await service.start_sntp_lookup(
            organization=organization, client=client, owner_id=user.id
        )
    except (InvalidLookupInputError, LookupDisabledError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup(
        "sntp_lookup",
        client=client,
        target=organization or "configured server",
        outcome="started",
    )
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
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a bounded TCP connect-scan. The caller chooses the target and the ports."""
    client = client_key(request)
    chosen_target = payload.target if payload.target is not None else payload.address
    if chosen_target is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Enter a target IP address or hostname",
        )
    try:
        ports = (
            validate_ports(payload.ports)
            if payload.ports is not None and payload.ports.strip()
            else validate_ports(preset="common")
        )
        run_id = await service.start_port_scan(
            chosen_target, ports, client=client, owner_id=user.id
        )
    except (InvalidLookupInputError, LookupDisabledError, InvalidTargetError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("port_scan", client=client, target=chosen_target, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/ip-lookup",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an IP lookup (classification, RDAP and offline geolocation)",
)
async def start_ip_lookup(
    payload: IpLookupRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin an IP lookup for an address or hostname."""
    client = client_key(request)
    try:
        run_id = await service.start_ip_lookup(payload.address, client=client, owner_id=user.id)
    except (InvalidLookupInputError, LookupDisabledError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("ip_lookup", client=client, target=payload.address, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/whatismyip",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Discover the PulseMonitor server's public IPv4 and IPv6 egress addresses",
)
async def start_whatismyip(
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin an on-demand egress lookup. The browser user's address is not queried."""
    client = client_key(request)
    try:
        run_id = await service.start_whatismyip(client=client, owner_id=user.id)
    except LookupDisabledError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup(
        "whatismyip",
        client=client,
        target="PulseMonitor server egress",
        outcome="started",
    )
    return RunStarted(run_id=run_id)


@router.post(
    "/ip-blacklist",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Check a public IP against supported DNS blocklists",
)
async def start_ip_blacklist(
    payload: IpBlacklistRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a DNSBL check; non-public addresses are refused before any DNS query."""
    client = client_key(request)
    try:
        run_id = await service.start_ip_blacklist(payload.address, client=client, owner_id=user.id)
    except (InvalidLookupInputError, LookupDisabledError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("ip_blacklist", client=client, target=payload.address, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/domain-whois",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a domain WHOIS lookup via RDAP with port-43 fallback",
)
async def start_domain_whois(
    payload: DomainWhoisRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Begin a domain WHOIS lookup."""
    client = client_key(request)
    try:
        run_id = await service.start_domain_whois(payload.domain, client=client, owner_id=user.id)
    except (InvalidLookupInputError, LookupDisabledError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup("domain_whois", client=client, target=payload.domain, outcome="started")
    return RunStarted(run_id=run_id)


@router.post(
    "/bgp-info",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a BGP information lookup for one of the eight views",
)
async def start_bgp_info(
    payload: BgpInfoRequest,
    request: Request,
    user: User = Depends(get_current_user),
    service: ToolService = Depends(get_tools),
) -> RunStarted:
    """Start a BGP lookup (info, graph4, graph6, prefix4, prefix6, peer4, peer6, whois)."""
    client = client_key(request)
    try:
        run_id = await service.start_bgp_info(
            payload.asn, payload.view, client=client, owner_id=user.id
        )
    except (InvalidLookupInputError, LookupDisabledError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ToolBusyError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(error),
            headers={"Retry-After": "5"},
        ) from error

    audit_lookup(
        "bgp_info", client=client, target=payload.asn, outcome="started", view=payload.view
    )
    return RunStarted(run_id=run_id)


__all__ = ["router"]
