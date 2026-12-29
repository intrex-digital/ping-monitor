"""CRUD and hierarchy validation for device groups and sites."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import (
    AlertRule,
    DeviceGroup,
    MaintenanceWindow,
    ReportSchedule,
    Site,
    Target,
    TargetGroupMembership,
)
from app.schemas.inventory import GroupUpdate, GroupWrite, SiteUpdate, SiteWrite
from app.services.scope import ancestors


class InventoryError(Exception):
    """A group or site operation was refused."""


class InventoryNotFoundError(InventoryError):
    pass


class InventoryConflictError(InventoryError):
    pass


class InventoryInvalidError(InventoryError):
    pass


class InventoryService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def groups(self) -> list[DeviceGroup]:
        async with session_scope(self._session_factory) as session:
            return list(
                (
                    await session.execute(
                        select(DeviceGroup).order_by(DeviceGroup.name, DeviceGroup.id)
                    )
                ).scalars()
            )

    async def sites(self) -> list[Site]:
        async with session_scope(self._session_factory) as session:
            return list(
                (await session.execute(select(Site).order_by(Site.name, Site.id))).scalars()
            )

    async def memberships(self, group_id: int | None = None) -> list[TargetGroupMembership]:
        async with session_scope(self._session_factory) as session:
            statement = select(TargetGroupMembership).order_by(
                TargetGroupMembership.group_id, TargetGroupMembership.target_id
            )
            if group_id is not None:
                statement = statement.where(TargetGroupMembership.group_id == group_id)
            return list((await session.execute(statement)).scalars())

    async def create_group(self, payload: GroupWrite) -> DeviceGroup:
        async with session_scope(self._session_factory) as session:
            if (
                payload.parent_group_id is not None
                and await session.get(DeviceGroup, payload.parent_group_id) is None
            ):
                raise InventoryNotFoundError("parent group does not exist")
            row = DeviceGroup(**payload.model_dump())
            session.add(row)
            await self._flush_name(session, "A group with that name already exists")
            await session.refresh(row)
            return row

    async def update_group(self, group_id: int, changes: GroupUpdate) -> DeviceGroup:
        async with session_scope(self._session_factory) as session:
            row = await session.get(DeviceGroup, group_id)
            if row is None:
                raise InventoryNotFoundError("group does not exist")
            values = changes.model_dump(exclude_unset=True)
            parent_id = values.get("parent_group_id", row.parent_group_id)
            if parent_id == row.id:
                raise InventoryInvalidError("A group cannot be its own parent")
            if parent_id is not None:
                parent = await session.get(DeviceGroup, parent_id)
                if parent is None:
                    raise InventoryNotFoundError("parent group does not exist")
                parents = dict(
                    (
                        await session.execute(select(DeviceGroup.id, DeviceGroup.parent_group_id))
                    ).all()
                )
                if row.id in ancestors(parent.id, parents):
                    raise InventoryConflictError("This parent would create a group cycle")
            if "name" in values:
                values["name"] = _required_name(values["name"], "group")
            if "description" in values:
                values["description"] = _clean_text(values["description"])
            for key, value in values.items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await self._flush_name(session, "A group with that name already exists")
            await session.refresh(row)
            return row

    async def replace_group_targets(self, group_id: int, target_ids: list[int]) -> None:
        async with session_scope(self._session_factory) as session:
            group = await session.get(DeviceGroup, group_id)
            if group is None:
                raise InventoryNotFoundError("group does not exist")
            targets = (
                list(
                    (
                        await session.execute(select(Target.id).where(Target.id.in_(target_ids)))
                    ).scalars()
                )
                if target_ids
                else []
            )
            if len(targets) != len(target_ids):
                raise InventoryNotFoundError("one or more targets do not exist")
            await session.execute(
                delete(TargetGroupMembership).where(TargetGroupMembership.group_id == group_id)
            )
            session.add_all(
                TargetGroupMembership(target_id=target_id, group_id=group_id)
                for target_id in target_ids
            )

    async def delete_group(self, group_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(DeviceGroup, group_id)
            if row is None:
                raise InventoryNotFoundError("group does not exist")
            references = (
                select(func.count())
                .select_from(TargetGroupMembership)
                .where(TargetGroupMembership.group_id == group_id)
            )
            child_count = await session.scalar(
                select(func.count())
                .select_from(DeviceGroup)
                .where(DeviceGroup.parent_group_id == group_id)
            )
            rule_count = await session.scalar(
                select(func.count()).select_from(AlertRule).where(AlertRule.group_id == group_id)
            )
            window_count = await session.scalar(
                select(func.count())
                .select_from(MaintenanceWindow)
                .where(MaintenanceWindow.group_id == group_id)
            )
            schedule_count = await session.scalar(
                select(func.count())
                .select_from(ReportSchedule)
                .where(ReportSchedule.scope_type == "group", ReportSchedule.scope_id == group_id)
            )
            if (
                int(await session.scalar(references) or 0)
                or child_count
                or rule_count
                or window_count
                or schedule_count
            ):
                raise InventoryConflictError(
                    "Remove target assignments, child groups, rules, maintenance windows "
                    "and report schedules first"
                )
            await session.delete(row)

    async def create_site(self, payload: SiteWrite) -> Site:
        async with session_scope(self._session_factory) as session:
            if (
                payload.parent_site_id is not None
                and await session.get(Site, payload.parent_site_id) is None
            ):
                raise InventoryNotFoundError("parent site does not exist")
            row = Site(**payload.model_dump())
            session.add(row)
            await self._flush_name(session, "A site with that name already exists")
            await session.refresh(row)
            return row

    async def update_site(self, site_id: int, changes: SiteUpdate) -> Site:
        async with session_scope(self._session_factory) as session:
            row = await session.get(Site, site_id)
            if row is None:
                raise InventoryNotFoundError("site does not exist")
            values = changes.model_dump(exclude_unset=True)
            parent_id = values.get("parent_site_id", row.parent_site_id)
            if parent_id == row.id:
                raise InventoryInvalidError("A site cannot be its own parent")
            if parent_id is not None:
                parent = await session.get(Site, parent_id)
                if parent is None:
                    raise InventoryNotFoundError("parent site does not exist")
                parents = dict((await session.execute(select(Site.id, Site.parent_site_id))).all())
                if row.id in ancestors(parent.id, parents):
                    raise InventoryConflictError("This parent would create a site cycle")
            if "name" in values:
                values["name"] = _required_name(values["name"], "site")
            if "description" in values:
                values["description"] = _clean_text(values["description"])
            for key, value in values.items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await self._flush_name(session, "A site with that name already exists")
            if "name" in values:
                targets = (
                    await session.execute(select(Target).where(Target.site_id == site_id))
                ).scalars()
                for target in targets:
                    target.site = row.name
            await session.refresh(row)
            return row

    async def replace_site_groups(self, site_id: int, group_ids: list[int]) -> None:
        async with session_scope(self._session_factory) as session:
            site = await session.get(Site, site_id)
            if site is None:
                raise InventoryNotFoundError("site does not exist")
            groups = (
                list(
                    (
                        await session.execute(
                            select(DeviceGroup).where(DeviceGroup.id.in_(group_ids))
                        )
                    ).scalars()
                )
                if group_ids
                else []
            )
            if len(groups) != len(group_ids):
                raise InventoryNotFoundError("one or more groups do not exist")

            selected_ids = set(group_ids)
            now = datetime.now(UTC)
            currently_assigned = list(
                (
                    await session.execute(select(DeviceGroup).where(DeviceGroup.site_id == site_id))
                ).scalars()
            )
            for group in currently_assigned:
                if group.id not in selected_ids:
                    group.site_id = None
                    group.updated_at = now
            for group in groups:
                if group.site_id != site_id:
                    group.site_id = site_id
                    group.updated_at = now

    async def delete_site(self, site_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(Site, site_id)
            if row is None:
                raise InventoryNotFoundError("site does not exist")
            target_count = await session.scalar(
                select(func.count()).select_from(Target).where(Target.site_id == site_id)
            )
            child_count = await session.scalar(
                select(func.count()).select_from(Site).where(Site.parent_site_id == site_id)
            )
            group_count = await session.scalar(
                select(func.count())
                .select_from(DeviceGroup.__table__)
                .where(DeviceGroup.__table__.c.site_id == site_id)
            )
            rule_count = await session.scalar(
                select(func.count()).select_from(AlertRule).where(AlertRule.site_id == site_id)
            )
            window_count = await session.scalar(
                select(func.count())
                .select_from(MaintenanceWindow)
                .where(MaintenanceWindow.site_id == site_id)
            )
            schedule_count = await session.scalar(
                select(func.count())
                .select_from(ReportSchedule)
                .where(ReportSchedule.scope_type == "site", ReportSchedule.scope_id == site_id)
            )
            if (
                target_count
                or child_count
                or group_count
                or rule_count
                or window_count
                or schedule_count
            ):
                raise InventoryConflictError(
                    "Move targets and groups and remove child sites, rules, maintenance "
                    "windows and report schedules first"
                )
            await session.delete(row)

    @staticmethod
    async def _flush_name(session: AsyncSession, message: str) -> None:
        try:
            await session.flush()
        except IntegrityError as error:
            raise InventoryConflictError(message) from error


def _required_name(value: Any, kind: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InventoryInvalidError(f"Enter a {kind} name")
    return value.strip()


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


__all__ = [
    "InventoryConflictError",
    "InventoryError",
    "InventoryInvalidError",
    "InventoryNotFoundError",
    "InventoryService",
]
