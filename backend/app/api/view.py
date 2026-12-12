"""The public, read-only status view.

Anyone who can reach the machine's HTTP port can open `/view` and see whether the monitored hosts
are up. The endpoint returns only the description, address, state and latency — never notes, groups,
credentials or settings, and it cannot change anything. Host management stays behind the session.
"""

from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.monitor.live import HostStatus
from app.services.hosts import HostService
from app.services.targets import TargetService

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


def _engine_statuses(request: Request) -> dict[int, HostStatus]:
    runner = getattr(request.app.state, "runner", None)
    engine = getattr(runner, "engine", None)
    if engine is None:
        return {}
    return {status.host_id: status for status in engine.statuses()}


@router.get("", response_model=PublicSnapshot, summary="Public read-only host status")
async def public_status(request: Request) -> PublicSnapshot:
    """The status of every target, without a session and without any management surface."""
    at = datetime.now(UTC)
    target_service = getattr(request.app.state, "targets", None)
    if target_service is not None:
        try:
            summaries = await cast(TargetService, target_service).list_targets()
        except Exception:
            summaries = []
        if summaries:
            return PublicSnapshot(
                at=at,
                hosts=[
                    PublicHost(
                        id=row.target.id,
                        description=row.target.name,
                        host=row.target.host_or_ip,
                        state="paused"
                        if not row.target.enabled
                        else (row.state.health_state if row.state is not None else "unknown"),
                        rtt_ms=None
                        if row.state is None or row.state.last_rtt_us is None
                        else row.state.last_rtt_us / 1000.0,
                        loss_percent=row.loss_10m or 0.0,
                        state_since=None if row.state is None else row.state.state_since,
                    )
                    for row in summaries
                ],
            )

    hosts = getattr(request.app.state, "hosts", None)
    if hosts is None:
        return PublicSnapshot(at=at, hosts=[])

    rows = await cast(HostService, hosts).list_hosts()
    statuses = _engine_statuses(request)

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
