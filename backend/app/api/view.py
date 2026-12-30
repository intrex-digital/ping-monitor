"""The public, read-only status view of Console devices backed by canonical Targets."""

from datetime import UTC, datetime
from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Request
from fastapi import status as http_status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import DeviceGroup, Site, Target, TargetGroupMembership, TargetState
from app.monitor.live import HostStatus
from app.services.hosts import HostService
from app.services.targets import LOCAL_WORKER_ID

router = APIRouter(prefix="/view", tags=["view"])

PublicHealthState = Literal["up", "degraded", "down", "paused", "unknown"]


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


class PublicSite(BaseModel):
    """A site name and its parent relationship, without private configuration."""

    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    parent_site_id: int | None


class PublicGroup(BaseModel):
    """A group name and its site/parent relationship."""

    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    parent_group_id: int | None
    site_id: int


class PublicTarget(BaseModel):
    """A monitored target's public name, current state, and latency, never its address."""

    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    status: PublicHealthState
    latency_ms: float | None


class PublicGroupMembership(BaseModel):
    """A public-safe group-to-target relationship."""

    model_config = ConfigDict(frozen=True)

    target_id: int
    group_id: int


class PublicSnapshot(BaseModel):
    """The whole public page in one answer."""

    at: datetime
    hosts: list[PublicHost]
    sites: list[PublicSite] = Field(default_factory=list)
    groups: list[PublicGroup] = Field(default_factory=list)
    targets: list[PublicTarget] = Field(default_factory=list)
    memberships: list[PublicGroupMembership] = Field(default_factory=list)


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


def _public_health_state(enabled: bool, health_state: str | None) -> PublicHealthState:
    if not enabled:
        return "paused"
    if health_state == "up":
        return "up"
    if health_state == "degraded":
        return "degraded"
    if health_state == "down":
        return "down"
    return "unknown"


async def _public_site_hierarchy(
    request: Request,
) -> tuple[list[PublicSite], list[PublicGroup], list[PublicTarget], list[PublicGroupMembership]]:
    session_factory = cast(
        async_sessionmaker[AsyncSession] | None,
        getattr(request.app.state, "session_factory", None),
    )
    if session_factory is None:
        raise RuntimeError("the application was built without a database session factory")

    async with session_factory() as session:
        site_rows = (
            await session.execute(
                select(Site.id, Site.name, Site.parent_site_id).order_by(Site.name, Site.id)
            )
        ).all()
        group_rows = (
            await session.execute(
                select(
                    DeviceGroup.id,
                    DeviceGroup.name,
                    DeviceGroup.parent_group_id,
                    DeviceGroup.site_id,
                )
                .where(DeviceGroup.site_id.is_not(None))
                .order_by(DeviceGroup.name, DeviceGroup.id)
            )
        ).all()
        membership_rows = (
            await session.execute(
                select(TargetGroupMembership.target_id, TargetGroupMembership.group_id)
                .join(DeviceGroup, DeviceGroup.id == TargetGroupMembership.group_id)
                .where(DeviceGroup.site_id.is_not(None))
                .order_by(TargetGroupMembership.group_id, TargetGroupMembership.target_id)
            )
        ).all()

        target_rows = (
            await session.execute(
                select(
                    Target.id,
                    Target.name,
                    Target.enabled,
                    TargetState.health_state,
                    TargetState.last_rtt_us,
                )
                .join(
                    TargetGroupMembership,
                    TargetGroupMembership.target_id == Target.id,
                )
                .join(DeviceGroup, DeviceGroup.id == TargetGroupMembership.group_id)
                .outerjoin(
                    TargetState,
                    and_(
                        TargetState.target_id == Target.id,
                        TargetState.worker_id == LOCAL_WORKER_ID,
                    ),
                )
                .where(DeviceGroup.site_id.is_not(None))
                .distinct()
                .order_by(Target.name, Target.id)
            )
        ).all()

    sites = [
        PublicSite(id=site_id, name=name, parent_site_id=parent_site_id)
        for site_id, name, parent_site_id in site_rows
    ]
    groups = [
        PublicGroup(
            id=group_id,
            name=name,
            parent_group_id=parent_group_id,
            site_id=site_id,
        )
        for group_id, name, parent_group_id, site_id in group_rows
        if site_id is not None
    ]
    targets = [
        PublicTarget(
            id=target_id,
            name=name,
            status=_public_health_state(enabled, health_state),
            latency_ms=last_rtt_us / 1000 if last_rtt_us is not None else None,
        )
        for target_id, name, enabled, health_state, last_rtt_us in target_rows
    ]
    memberships = [
        PublicGroupMembership(target_id=target_id, group_id=group_id)
        for target_id, group_id in membership_rows
    ]
    return sites, groups, targets, memberships


@router.get("", response_model=PublicSnapshot, summary="Public read-only host status")
async def public_status(request: Request) -> PublicSnapshot:
    """The status of hosts added on the Console, without a session or management surface."""
    if not bool(getattr(request.app.state, "public_status_enabled", True)):
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="public status is disabled",
        )
    at = datetime.now(UTC)
    sites, groups, targets, memberships = await _public_site_hierarchy(request)
    hosts = getattr(request.app.state, "hosts", None)
    public: list[PublicHost] = []
    if hosts is not None:
        rows = await cast(HostService, hosts).list_hosts()
        statuses = _live_statuses(request)
        for host in rows:
            status = statuses.get(host.id)
            state = (
                "paused" if not host.enabled else ("unknown" if status is None else status.state)
            )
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

    return PublicSnapshot(
        at=at,
        hosts=public,
        sites=sites,
        groups=groups,
        targets=targets,
        memberships=memberships,
    )


__all__ = [
    "PublicGroup",
    "PublicGroupMembership",
    "PublicHost",
    "PublicSite",
    "PublicSnapshot",
    "PublicTarget",
    "router",
]
