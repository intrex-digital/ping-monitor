"""Request-local site authorization for ORM-backed resources."""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, event, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.models import (
    AlertIncident,
    Base,
    DeviceGroup,
    Host,
    IpamPrefix,
    NotificationOutbox,
    ReportSchedule,
    Site,
    Target,
    TargetGroupMembership,
    UserSiteScope,
)


@dataclass(frozen=True, slots=True)
class SiteAccess:
    site_ids: frozenset[int]


class SiteScopeDeniedError(PermissionError):
    """A scoped account attempted to access or change an out-of-scope resource."""


_current_site_access: ContextVar[SiteAccess | None] = ContextVar(
    "pulsemonitor_site_access", default=None
)


def set_site_access(access: SiteAccess) -> Token[SiteAccess | None]:
    return _current_site_access.set(access)


def reset_site_access(token: Token[SiteAccess | None]) -> None:
    _current_site_access.reset(token)


def current_site_access() -> SiteAccess | None:
    return _current_site_access.get()


def descendants(site_ids: set[int], parent_by_site: dict[int, int | None]) -> frozenset[int]:
    allowed = set(site_ids)
    for site_id in parent_by_site:
        current: int | None = site_id
        visited: set[int] = set()
        while current is not None and current not in visited:
            if current in site_ids:
                allowed.add(site_id)
                break
            visited.add(current)
            current = parent_by_site.get(current)
    return frozenset(allowed)


async def load_site_access(
    session_factory: async_sessionmaker[AsyncSession], user_id: int
) -> SiteAccess | None:
    async with session_factory() as session:
        assigned_site_ids = set(
            (
                await session.execute(
                    select(UserSiteScope.site_id).where(UserSiteScope.user_id == user_id)
                )
            ).scalars()
        )
        if not assigned_site_ids:
            return SiteAccess(frozenset())
        site_rows = (await session.execute(select(Site.id, Site.parent_site_id))).all()
    parent_by_site = {int(site_id): parent_id for site_id, parent_id in site_rows}
    return SiteAccess(descendants(assigned_site_ids, parent_by_site))


async def live_host_ids(
    session_factory: async_sessionmaker[AsyncSession], access: SiteAccess
) -> frozenset[int]:
    async with session_factory() as session:
        all_host_ids = {
            host_id
            for host_id in (
                await session.execute(
                    select(Target.legacy_host_id).where(Target.legacy_host_id.is_not(None))
                )
            ).scalars()
            if host_id is not None
        }
        visible_target_host_ids = {
            host_id
            for host_id in (
                await session.execute(
                    select(Target.legacy_host_id).where(
                        Target.legacy_host_id.is_not(None),
                        or_(
                            Target.site_id.is_(None),
                            Target.site_id.in_(access.site_ids),
                        ),
                    )
                )
            ).scalars()
            if host_id is not None
        }
        all_host_rows = set((await session.execute(select(Host.id))).scalars())
    return frozenset((all_host_rows - all_host_ids) | visible_target_host_ids)


def _visible_target_ids(site_ids: frozenset[int]) -> Any:
    target = Target.__table__
    return select(target.c.id).where(
        or_(target.c.site_id.is_(None), target.c.site_id.in_(site_ids))
    )


def _visible_host_ids(site_ids: frozenset[int]) -> Any:
    target = Target.__table__
    return select(target.c.legacy_host_id).where(
        target.c.legacy_host_id.is_not(None),
        or_(target.c.site_id.is_(None), target.c.site_id.in_(site_ids)),
    )


def _all_linked_host_ids() -> Any:
    target = Target.__table__
    return select(target.c.legacy_host_id).where(target.c.legacy_host_id.is_not(None))


def _visible_prefix_ids(site_ids: frozenset[int]) -> Any:
    prefix = IpamPrefix.__table__
    return select(prefix.c.id).where(
        or_(prefix.c.site_id.is_(None), prefix.c.site_id.in_(site_ids))
    )


def _visible_group_ids(target_ids: Any, site_ids: frozenset[int]) -> Any:
    membership = TargetGroupMembership.__table__
    group = DeviceGroup.__table__
    return (
        select(membership.c.group_id)
        .join(group, group.c.id == membership.c.group_id)
        .where(
            membership.c.target_id.in_(target_ids),
            or_(group.c.site_id.is_(None), group.c.site_id.in_(site_ids)),
        )
    )


def _visible_report_schedule_ids(site_ids: frozenset[int], target_ids: Any, group_ids: Any) -> Any:
    schedule = ReportSchedule.__table__
    return select(schedule.c.id).where(
        or_(
            schedule.c.scope_type == "all",
            (schedule.c.scope_type == "site") & schedule.c.scope_id.in_(site_ids),
            (schedule.c.scope_type == "target") & schedule.c.scope_id.in_(target_ids),
            (schedule.c.scope_type == "group") & schedule.c.scope_id.in_(group_ids),
        )
    )


def _add_scope_criteria(state: ORMExecuteState) -> None:
    access = current_site_access()
    if access is None:
        return

    site_ids = access.site_ids
    target_ids = _visible_target_ids(site_ids)
    host_ids = _visible_host_ids(site_ids)
    all_host_ids = _all_linked_host_ids()
    prefix_ids = _visible_prefix_ids(site_ids)
    group_ids = _visible_group_ids(target_ids, site_ids)
    all_group_ids = select(TargetGroupMembership.__table__.c.group_id)
    options: list[Any] = []

    for mapper in Base.registry.mappers:
        entity = mapper.class_
        if entity is Site:
            options.append(with_loader_criteria(Site, Site.id.in_(site_ids), include_aliases=True))
            continue
        if entity is Target:
            options.append(
                with_loader_criteria(
                    Target,
                    or_(Target.site_id.is_(None), Target.site_id.in_(site_ids)),
                    include_aliases=True,
                )
            )
            continue
        if entity is Host:
            options.append(
                with_loader_criteria(
                    Host,
                    or_(Host.id.notin_(all_host_ids), Host.id.in_(host_ids)),
                    include_aliases=True,
                )
            )
            continue
        if entity is DeviceGroup:
            options.append(
                with_loader_criteria(
                    DeviceGroup,
                    and_(
                        or_(DeviceGroup.site_id.is_(None), DeviceGroup.site_id.in_(site_ids)),
                        or_(
                            DeviceGroup.site_id.in_(site_ids),
                            DeviceGroup.id.notin_(all_group_ids),
                            DeviceGroup.id.in_(group_ids),
                        ),
                    ),
                    include_aliases=True,
                )
            )
            continue
        if entity is ReportSchedule:
            options.append(
                with_loader_criteria(
                    ReportSchedule,
                    or_(
                        ReportSchedule.scope_type == "all",
                        (
                            (ReportSchedule.scope_type == "site")
                            & ReportSchedule.scope_id.in_(site_ids)
                        ),
                        (
                            (ReportSchedule.scope_type == "target")
                            & ReportSchedule.scope_id.in_(target_ids)
                        ),
                        (
                            (ReportSchedule.scope_type == "group")
                            & ReportSchedule.scope_id.in_(group_ids)
                        ),
                    ),
                    include_aliases=True,
                )
            )
            continue
        if entity is NotificationOutbox:
            visible_incidents = select(AlertIncident.__table__.c.id).where(
                AlertIncident.__table__.c.target_id.in_(target_ids)
            )
            visible_schedules = _visible_report_schedule_ids(site_ids, target_ids, group_ids)
            options.append(
                with_loader_criteria(
                    NotificationOutbox,
                    or_(
                        NotificationOutbox.incident_id.in_(visible_incidents),
                        NotificationOutbox.report_schedule_id.in_(visible_schedules),
                    ),
                    include_aliases=True,
                )
            )
            continue

        criteria = []
        for column in mapper.columns:
            attribute = getattr(entity, column.key)
            references = {foreign_key.target_fullname for foreign_key in column.foreign_keys}
            if "targets.id" in references:
                criteria.append(
                    or_(attribute.is_(None), attribute.in_(target_ids))
                    if column.nullable
                    else attribute.in_(target_ids)
                )
            if "sites.id" in references:
                criteria.append(
                    or_(attribute.is_(None), attribute.in_(site_ids))
                    if column.nullable
                    else attribute.in_(site_ids)
                )
            if "hosts.id" in references:
                host_criteria = or_(attribute.notin_(all_host_ids), attribute.in_(host_ids))
                criteria.append(
                    or_(attribute.is_(None), host_criteria) if column.nullable else host_criteria
                )
            if "ipam_prefixes.id" in references and entity is not IpamPrefix:
                criteria.append(
                    or_(attribute.is_(None), attribute.in_(prefix_ids))
                    if column.nullable
                    else attribute.in_(prefix_ids)
                )
            if "device_groups.id" in references:
                criteria.append(
                    or_(attribute.is_(None), attribute.in_(group_ids))
                    if column.nullable
                    else attribute.in_(group_ids)
                )

        if criteria:
            options.append(with_loader_criteria(entity, and_(*criteria), include_aliases=True))

    if options:
        state.statement = state.statement.options(*options)


def _validate_flush_scope(session: Session, _flush_context: Any, _instances: Any) -> None:
    access = current_site_access()
    if access is None:
        return

    for instance in session.new.union(session.dirty).union(session.deleted):
        mapper = instance.__mapper__
        is_new = instance in session.new
        is_deleted = instance in session.deleted

        for column in mapper.columns:
            value = getattr(instance, column.key, None)
            references = {foreign_key.target_fullname for foreign_key in column.foreign_keys}
            changed = (
                not is_new
                and not is_deleted
                and inspect(instance).attrs[column.key].history.has_changes()
            )
            if (
                changed
                and value is None
                and (
                    "sites.id" in references
                    or "targets.id" in references
                    or "hosts.id" in references
                    or "ipam_prefixes.id" in references
                )
            ):
                raise SiteScopeDeniedError("clearing a resource scope requires an administrator")
            if value is None:
                continue
            if "sites.id" in references and value not in access.site_ids:
                raise SiteScopeDeniedError("the selected site is outside your assigned scope")
            visible_ids = None
            if "targets.id" in references:
                visible_ids = session.execute(
                    select(Target.id).where(Target.id == value)
                ).scalar_one_or_none()
            elif "hosts.id" in references:
                visible_ids = session.execute(
                    select(Host.id).where(Host.id == value)
                ).scalar_one_or_none()
            elif "ipam_prefixes.id" in references and mapper.class_ is not IpamPrefix:
                visible_ids = session.execute(
                    select(IpamPrefix.id).where(IpamPrefix.id == value)
                ).scalar_one_or_none()
            if (
                "targets.id" in references
                or "hosts.id" in references
                or "ipam_prefixes.id" in references
            ) and visible_ids is None:
                raise SiteScopeDeniedError("the related resource is outside your assigned scope")


event.listen(Session, "do_orm_execute", _add_scope_criteria)
event.listen(Session, "before_flush", _validate_flush_scope)


__all__ = [
    "SiteAccess",
    "SiteScopeDeniedError",
    "current_site_access",
    "descendants",
    "live_host_ids",
    "load_site_access",
    "reset_site_access",
    "set_site_access",
]
