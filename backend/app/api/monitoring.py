"""Statistics, the up and down log, and the settings.

Routes translate HTTP to the services and back; the arithmetic lives in `services/history.py` and
the persistence in `services/settings.py`.
"""

import ipaddress
import logging
import re
from datetime import datetime
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.models import User
from app.monitor.runner import EngineRunner
from app.monitor.target_runner import TargetProbeRunner
from app.services.auth import Authenticator, InvalidCredentialsError
from app.services.history import (
    DEFAULT_RANGE,
    RANGES,
    HistoryService,
    RangeNotAvailableError,
)
from app.services.settings import Settings, SettingsService
from app.services.updates import UpdateError, UpdateService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["monitoring"], dependencies=[Depends(get_current_user)])


def get_runner(request: Request) -> EngineRunner:
    service = getattr(request.app.state, "runner", None)
    if service is None:
        raise RuntimeError("the application was built without a monitor runner")
    return cast(EngineRunner, service)


def get_history(request: Request) -> HistoryService:
    service = getattr(request.app.state, "history", None)
    if service is None:
        raise RuntimeError("the application was built without a history service")
    return cast(HistoryService, service)


def get_settings_service(request: Request) -> SettingsService:
    service = getattr(request.app.state, "settings", None)
    if service is None:
        raise RuntimeError("the application was built without a settings service")
    return cast(SettingsService, service)


def get_update_service(request: Request) -> UpdateService:
    service = getattr(request.app.state, "updates", None)
    if service is None:
        service = UpdateService()
        request.app.state.updates = service
    return cast(UpdateService, service)


class LatencyPointRead(BaseModel):
    sent_at: datetime
    outcome: str
    rtt_ms: float | None = None


class StatisticsRead(BaseModel):
    """The statistics block for one host."""

    host_id: int
    start: datetime
    end: datetime
    sent: int
    received: int
    success_percent: float
    loss_percent: float
    min_rtt_ms: float | None = None
    avg_rtt_ms: float | None = None
    max_rtt_ms: float | None = None
    latency: list[LatencyPointRead] = Field(default_factory=list)


class EventRead(BaseModel):
    """One line of the log."""

    id: int
    host_id: int
    host_name: str
    down_at: datetime
    up_at: datetime | None = None
    duration_seconds: float | None = None


class SettingsRead(BaseModel):
    """The adjustable settings."""

    interval_seconds: float
    retry_seconds: float
    timeout_ms: int
    failure_threshold: int
    warning_latency_ms: int
    warning_loss_percent: float
    external_lookups: bool = False
    external_http_checks: bool = False
    rdap_lookups: bool = False
    port_scan_remote: bool = False
    sntp_server: str = ""
    dns_resolver: str = ""
    dns_resolver_secondary: str = ""
    ipinfo_configured: bool = False
    public_status_enabled: bool = True
    public_profile_firewall_explicit: bool = False
    backup_enabled: bool = False
    backup_interval_hours: int = 24
    backup_retention_count: int = 30
    log_max_bytes: int = 10 * 1024 * 1024
    log_backup_count: int = 5

    @classmethod
    def from_settings(cls, settings: Settings) -> "SettingsRead":
        return cls(
            **settings.as_dict(),
            ipinfo_configured=bool(getattr(settings, "ipinfo_configured", False)),
        )


class SettingsUpdate(BaseModel):
    """A change to the settings. Monitoring fields are required; lookup fields are optional."""

    # SECURITY.md sets a one-second floor so the dashboard cannot be used to flood a network.
    interval_seconds: float = Field(ge=1, le=3600)
    retry_seconds: float = Field(ge=1, le=3600)
    timeout_ms: int = Field(ge=1, le=60000)
    failure_threshold: int = Field(ge=1, le=100)
    warning_latency_ms: int = Field(ge=1, le=60000)
    warning_loss_percent: float = Field(ge=0, le=100)
    external_lookups: bool | None = None
    external_http_checks: bool | None = None
    rdap_lookups: bool | None = None
    port_scan_remote: bool | None = None
    sntp_server: str | None = Field(default=None, max_length=253)
    dns_resolver: str | None = Field(default=None, max_length=253)
    dns_resolver_secondary: str | None = Field(default=None, max_length=253)
    ipinfo_token: str | None = Field(default=None, max_length=128)
    public_status_enabled: bool | None = None
    public_profile_firewall_explicit: bool | None = None
    backup_enabled: bool | None = None
    backup_interval_hours: int | None = Field(default=None, ge=1, le=720)
    backup_retention_count: int | None = Field(default=None, ge=1, le=365)
    log_max_bytes: int | None = Field(default=None, ge=1024, le=104857600)
    log_backup_count: int | None = Field(default=None, ge=1, le=100)

    @field_validator("ipinfo_token")
    @classmethod
    def _validate_ipinfo_token(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return ""
        if any(ch.isspace() or ord(ch) < 32 for ch in trimmed):
            raise ValueError("Enter a valid API token without spaces or control characters")
        return trimmed

    @field_validator("sntp_server", "dns_resolver", "dns_resolver_secondary")
    @classmethod
    def _validate_optional_server(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return ""
        try:
            return str(ipaddress.ip_address(trimmed))
        except ValueError:
            pass
        if any(ch.isspace() for ch in trimmed) or any(
            ch in trimmed for ch in ("@", "/", "\\", ":", "?", "#", "*")
        ):
            raise ValueError("Enter a valid IP address or hostname")
        try:
            ascii_host = trimmed.rstrip(".").encode("idna").decode("ascii").lower()
        except UnicodeError as error:
            raise ValueError("Enter a valid IP address or hostname") from error
        labels = ascii_host.split(".")
        label_re = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
        if (
            not ascii_host
            or len(ascii_host) > 253
            or any(
                not label or len(label) > 63 or label_re.fullmatch(label) is None
                for label in labels
            )
        ):
            raise ValueError("Enter a valid IP address or hostname")
        return ascii_host


class PasswordUpdate(BaseModel):
    """Changing the administrator password."""

    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class EngineStatusRead(BaseModel):
    """Current background monitoring engine state."""

    running: bool
    state: str
    hosts: int
    last_error: str | None = None

    @classmethod
    def from_runner(cls, runner: EngineRunner) -> "EngineStatusRead":
        return cls(
            running=runner.is_running,
            state=runner.state,
            hosts=runner.scheduled_hosts,
            last_error=runner.last_error,
        )

    @classmethod
    def from_target_runner(cls, runner: TargetProbeRunner) -> "EngineStatusRead":
        running = runner.running
        return cls(
            running=running,
            state="running" if running else "stopped",
            hosts=runner.scheduled_targets,
        )


def _monitoring_status(request: Request, runner: EngineRunner) -> EngineStatusRead:
    target_runner = getattr(request.app.state, "target_runner", None)
    if bool(getattr(request.app.state, "v2_runtime", False)) and target_runner is not None:
        return EngineStatusRead.from_target_runner(cast(TargetProbeRunner, target_runner))
    return EngineStatusRead.from_runner(runner)


@router.get(
    "/hosts/{host_id}/statistics",
    response_model=StatisticsRead,
    summary="TX, RX, loss and latency for one host",
)
async def host_statistics(
    host_id: int,
    range_key: str = Query(default=DEFAULT_RANGE, alias="range"),
    history: HistoryService = Depends(get_history),
) -> StatisticsRead:
    """The numbers the host detail page shows, plus the points for its chart."""
    try:
        summary = await history.statistics(host_id, range_key=range_key)
        points = await history.latency(host_id, range_key=range_key)
    except RangeNotAvailableError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error

    return StatisticsRead(
        host_id=summary.host_id,
        start=summary.start,
        end=summary.end,
        sent=summary.sent,
        received=summary.received,
        success_percent=summary.success_percent,
        loss_percent=summary.loss_percent,
        min_rtt_ms=summary.min_rtt_ms,
        avg_rtt_ms=summary.avg_rtt_ms,
        max_rtt_ms=summary.max_rtt_ms,
        latency=[
            LatencyPointRead(sent_at=point.sent_at, outcome=point.outcome, rtt_ms=point.rtt_ms)
            for point in points
        ],
    )


@router.get("/events", response_model=list[EventRead], summary="The up and down log")
async def list_events(
    host_id: int | None = None,
    state: str | None = Query(default=None, pattern="^(open|closed)$"),
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    history: HistoryService = Depends(get_history),
) -> list[EventRead]:
    """Outages with how long each lasted, newest first."""
    open_only = None if state is None else state == "open"
    entries = await history.events(
        host_id=host_id, open_only=open_only, start=start, end=end, limit=limit
    )

    return [
        EventRead(
            id=entry.id,
            host_id=entry.host_id,
            host_name=entry.host_name,
            down_at=entry.down_at,
            up_at=entry.up_at,
            duration_seconds=entry.duration_seconds,
        )
        for entry in entries
    ]


@router.get("/settings", response_model=SettingsRead, summary="Read the settings")
async def read_settings(service: SettingsService = Depends(get_settings_service)) -> SettingsRead:
    return SettingsRead.from_settings(await service.read())


@router.put("/settings", response_model=SettingsRead, summary="Change the settings")
async def update_settings(
    payload: SettingsUpdate,
    request: Request,
    service: SettingsService = Depends(get_settings_service),
) -> SettingsRead:
    """Store the settings and apply them to the running engine and lookup tools at once."""
    current = await service.read()
    next_settings = Settings(
        interval_seconds=payload.interval_seconds,
        retry_seconds=payload.retry_seconds,
        timeout_ms=payload.timeout_ms,
        failure_threshold=payload.failure_threshold,
        warning_latency_ms=payload.warning_latency_ms,
        warning_loss_percent=payload.warning_loss_percent,
        external_lookups=(
            bool(getattr(current, "external_lookups", False))
            if payload.external_lookups is None
            else payload.external_lookups
        ),
        external_http_checks=(
            bool(getattr(current, "external_http_checks", False))
            if payload.external_http_checks is None
            else payload.external_http_checks
        ),
        rdap_lookups=(
            bool(getattr(current, "rdap_lookups", False))
            if payload.rdap_lookups is None
            else payload.rdap_lookups
        ),
        port_scan_remote=(
            bool(getattr(current, "port_scan_remote", False))
            if payload.port_scan_remote is None
            else payload.port_scan_remote
        ),
        sntp_server=(
            str(getattr(current, "sntp_server", ""))
            if payload.sntp_server is None
            else payload.sntp_server
        ),
        dns_resolver=(
            str(getattr(current, "dns_resolver", ""))
            if payload.dns_resolver is None
            else payload.dns_resolver
        ),
        dns_resolver_secondary=(
            str(getattr(current, "dns_resolver_secondary", ""))
            if payload.dns_resolver_secondary is None
            else payload.dns_resolver_secondary
        ),
        public_status_enabled=(
            bool(getattr(current, "public_status_enabled", True))
            if payload.public_status_enabled is None
            else payload.public_status_enabled
        ),
        public_profile_firewall_explicit=(
            bool(getattr(current, "public_profile_firewall_explicit", False))
            if payload.public_profile_firewall_explicit is None
            else payload.public_profile_firewall_explicit
        ),
        backup_enabled=(
            bool(getattr(current, "backup_enabled", False))
            if payload.backup_enabled is None
            else payload.backup_enabled
        ),
        backup_interval_hours=(
            int(getattr(current, "backup_interval_hours", 24))
            if payload.backup_interval_hours is None
            else payload.backup_interval_hours
        ),
        backup_retention_count=(
            int(getattr(current, "backup_retention_count", 30))
            if payload.backup_retention_count is None
            else payload.backup_retention_count
        ),
        log_max_bytes=(
            int(getattr(current, "log_max_bytes", 10 * 1024 * 1024))
            if payload.log_max_bytes is None
            else payload.log_max_bytes
        ),
        log_backup_count=(
            int(getattr(current, "log_backup_count", 5))
            if payload.log_backup_count is None
            else payload.log_backup_count
        ),
    )
    if payload.ipinfo_token is not None:
        updated = await service.update(next_settings, ipinfo_token=payload.ipinfo_token)
    else:
        updated = await service.update(next_settings)
    request.app.state.public_status_enabled = updated.public_status_enabled
    audit(
        "settings.updated",
        client=client_key(request),
        external_lookups=updated.external_lookups,
        external_http_checks=updated.external_http_checks,
        rdap_lookups=updated.rdap_lookups,
        port_scan_remote=updated.port_scan_remote,
        ipinfo_token_updated=bool(payload.ipinfo_token),
        ipinfo_token_cleared=payload.ipinfo_token == "",
    )
    return SettingsRead.from_settings(updated)


@router.post(
    "/settings/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the administrator password",
)
async def change_password(
    payload: PasswordUpdate,
    request: Request,
    user: User = Depends(get_current_user),
) -> None:
    """Replace the password. Every session, including this one, is signed out afterwards."""
    authenticator = cast(Authenticator, request.app.state.auth)
    change = getattr(authenticator, "change_password", None)

    if change is None:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="this authenticator cannot change a password",
        )

    try:
        await change(
            current=payload.current_password,
            new=payload.new_password,
            username=user.username,
        )
    except InvalidCredentialsError as error:
        audit("password.change_refused", client=client_key(request))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="The current password is not correct."
        ) from error
    except Exception as error:  # a weak password comes back as AuthError
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error

    audit("password.changed", client=client_key(request))


@router.get(
    "/monitoring/status",
    response_model=EngineStatusRead,
    summary="Report whether the background monitor engine is running",
)
async def read_monitoring_status(
    request: Request,
    runner: EngineRunner = Depends(get_runner),
) -> EngineStatusRead:
    """Return the live status of the background monitoring engine."""
    return _monitoring_status(request, runner)


@router.post(
    "/monitoring/start",
    response_model=EngineStatusRead,
    summary="Start the background monitor engine",
)
async def start_monitoring(
    request: Request,
    runner: EngineRunner = Depends(get_runner),
    settings_service: SettingsService = Depends(get_settings_service),
) -> EngineStatusRead:
    """Start background pinging if stopped and re-apply stored monitoring settings."""
    target_runner = getattr(request.app.state, "target_runner", None)
    v2_runtime = bool(getattr(request.app.state, "v2_runtime", False))
    if not v2_runtime:
        await runner.start()
    if target_runner is not None:
        await target_runner.start()
    try:
        stored = await settings_service.read()
    except Exception as error:
        logger.warning("could not read settings while starting monitor engine: %s", error)
    else:
        if not v2_runtime:
            runner.apply_settings(
                interval_seconds=stored.interval_seconds,
                retry_seconds=stored.retry_seconds,
                timeout_ms=stored.timeout_ms,
                failure_threshold=stored.failure_threshold,
            )
    result = _monitoring_status(request, runner)
    audit("monitoring.started", client=client_key(request), state=result.state)
    return result


@router.post(
    "/monitoring/stop",
    response_model=EngineStatusRead,
    summary="Stop the background monitor engine",
)
async def stop_monitoring(
    request: Request,
    runner: EngineRunner = Depends(get_runner),
) -> EngineStatusRead:
    """Stop background pinging while keeping the web dashboard available."""
    target_runner = getattr(request.app.state, "target_runner", None)
    v2_runtime = bool(getattr(request.app.state, "v2_runtime", False))
    if not v2_runtime:
        await runner.stop(dispose_db=False)
    if target_runner is not None:
        await target_runner.stop()
    result = _monitoring_status(request, runner)
    audit("monitoring.stopped", client=client_key(request), state=result.state)
    return result


class UpdateCheckRead(BaseModel):
    """Latest release comparison against GitHub."""

    current_version: str
    latest_version: str
    update_available: bool
    install_mode: str
    release_name: str
    release_url: str
    published_at: str | None = None
    release_notes: str
    installer_url: str | None = None
    installer_size_bytes: int | None = None
    checked_at: datetime
    installer_sha256: str | None = None


class UpdateApplyRead(BaseModel):
    """Outcome of applying or staging a GitHub update."""

    status: str
    install_mode: str
    current_version: str
    target_version: str
    message: str
    restart_required: bool = False
    download_url: str | None = None
    installer_filename: str | None = None


@router.get(
    "/system/update",
    response_model=UpdateCheckRead,
    summary="Check GitHub releases for a newer PulseMonitor version",
)
async def check_system_update(
    updates: UpdateService = Depends(get_update_service),
) -> UpdateCheckRead:
    """Query GitHub for the latest release and compare it with the running version."""
    try:
        result = await updates.check_for_updates()
    except UpdateError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    return UpdateCheckRead(
        current_version=result.current_version,
        latest_version=result.latest_version,
        update_available=result.update_available,
        install_mode=result.install_mode,
        release_name=result.release_name,
        release_url=result.release_url,
        published_at=result.published_at,
        release_notes=result.release_notes,
        installer_url=result.installer_url,
        installer_size_bytes=result.installer_size_bytes,
        checked_at=result.checked_at,
        installer_sha256=result.installer_sha256,
    )


@router.post(
    "/system/update/apply",
    response_model=UpdateApplyRead,
    summary="Pull the latest GitHub code or download the Windows installer",
)
async def apply_system_update(
    request: Request,
    updates: UpdateService = Depends(get_update_service),
) -> UpdateApplyRead:
    """Pull & rebuild in source mode, or download/stage PulseMonitor-Setup.exe in packaged mode."""
    try:
        result = await updates.apply_update()
    except UpdateError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    audit(
        "system.update.apply",
        client=client_key(request),
        status=result.status,
        target_version=result.target_version,
        install_mode=result.install_mode,
    )
    return UpdateApplyRead(
        status=result.status,
        install_mode=result.install_mode,
        current_version=result.current_version,
        target_version=result.target_version,
        message=result.message,
        restart_required=result.restart_required,
        download_url=result.download_url,
        installer_filename=result.installer_filename,
    )


@router.get(
    "/system/update/installer",
    summary="Download the staged PulseMonitor-Setup.exe installer",
)
async def download_staged_installer(
    updates: UpdateService = Depends(get_update_service),
) -> FileResponse:
    """Serve the most recently downloaded PulseMonitor-Setup.exe from GitHub."""
    staged = updates.get_staged_installer()
    if staged is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No downloaded installer is staged yet. Run the update first.",
        )
    return FileResponse(
        path=staged,
        media_type="application/octet-stream",
        filename=staged.name,
    )


__all__ = ["RANGES", "router"]
