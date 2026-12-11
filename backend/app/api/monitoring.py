"""Statistics, the up and down log, and the settings.

Routes translate HTTP to the services and back; the arithmetic lives in `services/history.py` and
the persistence in `services/settings.py`.
"""

from datetime import datetime
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.api.deps import client_key, get_current_user
from app.core.audit import audit
from app.models import User
from app.services.auth import Authenticator, InvalidCredentialsError
from app.services.history import (
    DEFAULT_RANGE,
    RANGES,
    HistoryService,
    RangeNotAvailableError,
)
from app.services.settings import Settings, SettingsService

router = APIRouter(tags=["monitoring"], dependencies=[Depends(get_current_user)])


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

    @classmethod
    def from_settings(cls, settings: Settings) -> "SettingsRead":
        return cls(**settings.as_dict())


class SettingsUpdate(BaseModel):
    """A change to the settings. Every field must be present, so a form is never half applied."""

    # SECURITY.md sets a one-second floor so the dashboard cannot be used to flood a network.
    interval_seconds: float = Field(ge=1, le=3600)
    retry_seconds: float = Field(ge=1, le=3600)
    timeout_ms: int = Field(ge=1, le=60000)
    failure_threshold: int = Field(ge=1, le=100)
    warning_latency_ms: int = Field(ge=1, le=60000)
    warning_loss_percent: float = Field(ge=0, le=100)


class PasswordUpdate(BaseModel):
    """Changing the administrator password."""

    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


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
    service: SettingsService = Depends(get_settings_service),
) -> SettingsRead:
    """Store the settings and apply them to the running engine at once."""
    updated = await service.update(
        Settings(
            interval_seconds=payload.interval_seconds,
            retry_seconds=payload.retry_seconds,
            timeout_ms=payload.timeout_ms,
            failure_threshold=payload.failure_threshold,
            warning_latency_ms=payload.warning_latency_ms,
            warning_loss_percent=payload.warning_loss_percent,
        )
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
    _user: User = Depends(get_current_user),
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
        await change(current=payload.current_password, new=payload.new_password)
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


__all__ = ["RANGES", "router"]
