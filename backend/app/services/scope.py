"""Hierarchy-aware target, group, and site scope helpers."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DeviceGroup, MaintenanceWindow, Site, Target, TargetGroupMembership


@dataclass(frozen=True, slots=True)
class TargetScopes:
    groups: dict[int, frozenset[int]]
    sites: dict[int, frozenset[int]]
    group_parents: dict[int, int | None]


async def load_target_scopes(
    session: AsyncSession, targets: list[Target] | tuple[Target, ...]
) -> TargetScopes:
    target_ids = [target.id for target in targets]
    memberships = (
        await session.execute(
            select(TargetGroupMembership.target_id, TargetGroupMembership.group_id).where(
                TargetGroupMembership.target_id.in_(target_ids)
            )
        )
    ).all() if target_ids else []
    group_rows = (await session.execute(select(DeviceGroup.id, DeviceGroup.parent_group_id))).all()
    group_parents = {int(group_id): parent_id for group_id, parent_id in group_rows}
    direct_groups: dict[int, set[int]] = {target_id: set() for target_id in target_ids}
    for target_id, group_id in memberships:
        direct_groups[int(target_id)].add(int(group_id))
    groups = {
        target_id: frozenset(
            ancestor for group_id in group_ids for ancestor in ancestors(group_id, group_parents)
        )
        for target_id, group_ids in direct_groups.items()
    }

    site_rows = (await session.execute(select(Site.id, Site.parent_site_id))).all()
    site_parents = {int(site_id): parent_id for site_id, parent_id in site_rows}
    sites = {
        target.id: frozenset(ancestors(target.site_id, site_parents))
        if target.site_id is not None
        else frozenset()
        for target in targets
    }
    return TargetScopes(groups=groups, sites=sites, group_parents=group_parents)


def ancestors(item_id: int, parents: dict[int, int | None]) -> tuple[int, ...]:
    chain: list[int] = []
    visited: set[int] = set()
    current: int | None = item_id
    while current is not None and current not in visited:
        chain.append(current)
        visited.add(current)
        current = parents.get(current)
    return tuple(chain)


def primary_root_group(group_ids: frozenset[int], parents: dict[int, int | None]) -> int | None:
    roots = {
        chain[-1]
        for group_id in group_ids
        if (chain := ancestors(group_id, parents))
    }
    return min(roots) if roots else None


def maintenance_applies(
    window: MaintenanceWindow, target: Target, scopes: TargetScopes
) -> bool:
    if window.target_id is not None:
        return window.target_id == target.id
    if window.group_id is not None:
        return window.group_id in scopes.groups.get(target.id, frozenset())
    if window.site_id is not None:
        return window.site_id in scopes.sites.get(target.id, frozenset())
    if window.site is not None:
        return window.site == target.site
    return True


def alert_scope_matches(
    group_id: int | None,
    site_id: int | None,
    target_id: int,
    scopes: TargetScopes,
) -> bool:
    return (
        (group_id is None or group_id in scopes.groups.get(target_id, frozenset()))
        and (site_id is None or site_id in scopes.sites.get(target_id, frozenset()))
    )


__all__ = [
    "TargetScopes",
    "alert_scope_matches",
    "ancestors",
    "load_target_scopes",
    "maintenance_applies",
    "primary_root_group",
]
