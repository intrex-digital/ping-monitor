"""Validated group, site, and bulk-target API shapes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.targets import TargetUpdate, TargetWrite


class SiteWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_site_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _clean(self) -> SiteWrite:
        self.name = self.name.strip()
        self.description = _clean_text(self.description)
        if not self.name:
            raise ValueError("Enter a site name")
        return self


class SiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_site_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=2000)


class SiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_site_id: int | None
    description: str | None


class GroupWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_group_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _clean(self) -> GroupWrite:
        self.name = self.name.strip()
        self.description = _clean_text(self.description)
        if not self.name:
            raise ValueError("Enter a group name")
        return self


class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_group_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=2000)


class GroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_group_id: int | None
    site_id: int | None
    description: str | None


class GroupTargetsUpdate(BaseModel):
    target_ids: list[int] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def _validate_target_ids(self) -> GroupTargetsUpdate:
        if any(target_id < 1 for target_id in self.target_ids):
            raise ValueError("Target IDs must be positive")
        if len(self.target_ids) != len(set(self.target_ids)):
            raise ValueError("Target IDs must be unique")
        return self


class SiteGroupsUpdate(BaseModel):
    group_ids: list[int] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def _validate_group_ids(self) -> SiteGroupsUpdate:
        if any(group_id < 1 for group_id in self.group_ids):
            raise ValueError("Group IDs must be positive")
        if len(self.group_ids) != len(set(self.group_ids)):
            raise ValueError("Group IDs must be unique")
        return self


class GroupMembershipRead(BaseModel):
    target_id: int
    group_id: int


BulkOperation = Literal[
    "create",
    "update",
    "pause",
    "resume",
    "delete",
    "add_group",
    "remove_group",
    "assign_site",
]


class BulkTargetsWrite(BaseModel):
    operation: BulkOperation
    target_ids: list[int] = Field(default_factory=list, max_length=500)
    targets: list[TargetWrite] = Field(default_factory=list, max_length=500)
    changes: TargetUpdate | None = None
    group_id: int | None = Field(default=None, gt=0)
    site_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _validate_operation(self) -> BulkTargetsWrite:
        if len(self.target_ids) != len(set(self.target_ids)) or any(
            target_id < 1 for target_id in self.target_ids
        ):
            raise ValueError("Target IDs must be positive and unique")
        if self.operation == "create":
            if not self.targets or self.target_ids or self.changes is not None:
                raise ValueError("Bulk create needs targets and no target IDs or changes")
            return self
        if self.targets or not self.target_ids:
            raise ValueError("Bulk operations need target IDs and no create targets")
        if self.operation == "update":
            if self.changes is None or not self.changes.model_dump(exclude_unset=True):
                raise ValueError("Bulk update needs at least one target change")
        elif self.changes is not None:
            raise ValueError("Changes are only valid for the update operation")
        if self.operation in {"add_group", "remove_group"}:
            if self.group_id is None or self.site_id is not None:
                raise ValueError("Choose a group for this operation")
        elif self.operation == "assign_site":
            if self.group_id is not None:
                raise ValueError("A site assignment cannot include a group")
        elif self.group_id is not None or self.site_id is not None:
            raise ValueError("Group and site IDs are only valid for assignment operations")
        return self


class BulkTargetsRead(BaseModel):
    operation: BulkOperation
    affected: int
    target_ids: list[int]


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


__all__ = [
    "BulkOperation",
    "BulkTargetsRead",
    "BulkTargetsWrite",
    "GroupRead",
    "GroupTargetsUpdate",
    "GroupUpdate",
    "GroupWrite",
    "SiteGroupsUpdate",
    "SiteRead",
    "SiteUpdate",
    "SiteWrite",
]
