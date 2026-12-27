"""The public, read-only status view of Console devices backed by canonical Targets."""

from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, HTTPException, Request
from fastapi import status as http_status
from pydantic import BaseModel, ConfigDict

from app.monitor.live import HostStatus
from app.services.hosts import HostService

router = APIRouter(prefix="/view", tags=["view"])


class PublicHost(BaseModel):
    """One read-only row of the public status page."""

    model_config = ConfigDict(frozen=True)

    id: int
    description: str
    host: str
    state: str
    rtt_ms: float | None
    loss_percent: float
    state_since: datetime | None


class PublicSnapshot(BaseModel):
    """The whole public page in one answer."""

    at: datetime
    hosts: list[PublicHost]


def _live_statuses(request: Request) -> dict[int, HostStatus]:
    target_runner = getattr(request.app.state, "target_runner", None)
    target_statuses = getattr(target_runner, "statuses", None)
    if callable(target_statuses):
        statuses = target_statuses()
        if statuses:
            return {status.host_id: status for status in statuses}

    runner = getattr(request.app.state, "runner", None)
    engine = getattr(runner, "engine", None)
    if engine is None:
        return {}
    return {status.host_id: status for status in engine.statuses()}


@router.get("", response_model=PublicSnapshot, summary="Public read-only host status")
async def public_status(request: Request) -> PublicSnapshot:
    """The status of hosts added on the Console, without a session or management surface."""
    if not bool(getattr(request.app.state, "public_status_enabled", True)):
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="public status is disabled",
        )
    at = datetime.now(UTC)
    hosts = getattr(request.app.state, "hosts", None)
    if hosts is None:
        return PublicSnapshot(at=at, hosts=[])

    rows = await cast(HostService, hosts).list_hosts()
    statuses = _live_statuses(request)

    public: list[PublicHost] = []
    for host in rows:
        status = statuses.get(host.id)
        state = "paused" if not host.enabled else ("unknown" if status is None else status.state)
        public.append(
            PublicHost(
                id=host.id,
                description=host.name,
                host=host.address,
                state=state,
                rtt_ms=None if status is None else status.rtt_ms,
                loss_percent=0.0 if status is None else status.loss_percent,
                state_since=None if status is None else status.state_since,
            )
        )

    return PublicSnapshot(at=at, hosts=public)


__all__ = ["PublicHost", "PublicSnapshot", "router"]
