"""Organization-managed IP prefixes and the read-only IANA special-purpose registry."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IpamPrefix(Base):
    __tablename__ = "ipam_prefixes"
    __table_args__ = (
        CheckConstraint("status IN ('active','reserved','quarantine')", name="status"),
        CheckConstraint("source IN ('iana','rir','isp','internal','other')", name="source"),
        UniqueConstraint("cidr", "vrf", name="uq_ipam_prefixes_cidr_vrf"),
        Index("ix_ipam_prefixes_parent", "parent_id"),
        Index("ix_ipam_prefixes_site", "site_id"),
        Index("ix_ipam_prefixes_expiry", "expiry_date"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    cidr: Mapped[str] = mapped_column(String(43), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="internal")
    source_reference: Mapped[str | None] = mapped_column(String(512))
    allocation_date: Mapped[date | None] = mapped_column(Date())
    expiry_date: Mapped[date | None] = mapped_column(Date())
    customer_name: Mapped[str | None] = mapped_column(String(200))
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ipam_prefixes.id", ondelete="RESTRICT")
    )
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="SET NULL")
    )
    vrf: Mapped[str] = mapped_column(String(100), nullable=False, server_default="default")
    vlan: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IanaSpecialPrefix(Base):
    __tablename__ = "iana_special_prefixes"
    __table_args__ = (
        CheckConstraint("family IN (4,6)", name="family"),
        UniqueConstraint("prefix", name="uq_iana_special_prefixes_prefix"),
        Index("ix_iana_special_prefixes_family", "family"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    prefix: Mapped[str] = mapped_column(String(43), nullable=False)
    family: Mapped[int] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(253), nullable=False)
    rfc: Mapped[str | None] = mapped_column(String(512))
    allocation_date: Mapped[str | None] = mapped_column(String(32))
    termination_date: Mapped[str | None] = mapped_column(String(32))
    source_allowed: Mapped[bool | None] = mapped_column(Boolean)
    destination_allowed: Mapped[bool | None] = mapped_column(Boolean)
    forwardable: Mapped[bool | None] = mapped_column(Boolean)
    globally_reachable: Mapped[bool | None] = mapped_column(Boolean)
    reserved_by_protocol: Mapped[bool | None] = mapped_column(Boolean)
    source_url: Mapped[str] = mapped_column(String(512), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class IpamAuditEvent(Base):
    __tablename__ = "ipam_audit_events"
    __table_args__ = (
        Index("ix_ipam_audit_events_created", "created_at"),
        Index("ix_ipam_audit_events_prefix_created", "prefix_id", "created_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    object_type: Mapped[str] = mapped_column(String(16), nullable=False)
    object_id: Mapped[int | None] = mapped_column(BigInteger)
    prefix_id: Mapped[int | None] = mapped_column(BigInteger)
    cidr: Mapped[str | None] = mapped_column(String(43))
    address: Mapped[str | None] = mapped_column(String(45))
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    before_json: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    after_json: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    detail_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


__all__ = ["IanaSpecialPrefix", "IpamAuditEvent", "IpamPrefix"]
