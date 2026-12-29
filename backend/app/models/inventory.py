"""Canonical sites, device groups, and target memberships."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Site(Base):
    """A named location in a parent/child site tree."""

    __tablename__ = "sites"
    __table_args__ = (
        CheckConstraint("parent_site_id IS NULL OR parent_site_id <> id", name="parent"),
        UniqueConstraint("name", name="uq_sites_name"),
        Index("ix_sites_parent", "parent_site_id"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="RESTRICT")
    )
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class DeviceGroup(Base):
    """A hierarchical logical group of monitored targets."""

    __tablename__ = "device_groups"
    __table_args__ = (
        CheckConstraint("parent_group_id IS NULL OR parent_group_id <> id", name="parent"),
        UniqueConstraint("name", name="uq_device_groups_name"),
        Index("ix_device_groups_parent", "parent_group_id"),
        Index("ix_device_groups_site_id", "site_id"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_group_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("device_groups.id", ondelete="RESTRICT")
    )
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="RESTRICT")
    )
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class TargetGroupMembership(Base):
    """A target can belong to multiple groups; parent groups are inherited for matching."""

    __tablename__ = "target_group_memberships"
    __table_args__ = (
        Index("ix_target_group_memberships_group", "group_id", "target_id"),
        PrimaryKeyConstraint("target_id", "group_id"),
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    group_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("device_groups.id", ondelete="CASCADE"), nullable=False
    )
