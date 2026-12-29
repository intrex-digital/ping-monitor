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
    text,
)
from sqlalchemy.dialects.postgresql import CIDR, JSONB
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.models.base import Base


class CidrAsString(TypeDecorator[str]):
    impl = CIDR
    cache_ok = True

    def process_result_value(self, value: object | None, _: Dialect) -> str | None:
        return str(value) if value is not None else None


class IpamPrefix(Base):
    __tablename__ = "ipam_prefixes"
    __table_args__ = (
        CheckConstraint("status IN ('active','reserved','quarantine','released')", name="status"),
        CheckConstraint(
            "status <> 'quarantine' OR quarantine_until IS NOT NULL",
            name="quarantine_period",
        ),
        CheckConstraint(
            "(status = 'released') = (released_at IS NOT NULL)",
            name="release_timestamp",
        ),
        CheckConstraint("source IN ('iana','rir','isp','internal','other')", name="source"),
        CheckConstraint(
            "kind IN ('registry','pool','sub-allocation','assignment','infrastructure','reserved')",
            name="kind",
        ),
        Index("ix_ipam_prefixes_parent", "parent_id"),
        Index("ix_ipam_prefixes_site", "site_id"),
        Index("ix_ipam_prefixes_expiry", "expiry_date"),
        Index(
            "uq_ipam_prefixes_active_cidr_vrf",
            "cidr",
            "vrf",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    cidr: Mapped[str] = mapped_column(CidrAsString, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="internal")
    kind: Mapped[str] = mapped_column(String(24), nullable=False, server_default="pool")
    source_reference: Mapped[str | None] = mapped_column(String(512))
    allocation_date: Mapped[date | None] = mapped_column(Date())
    expiry_date: Mapped[date | None] = mapped_column(Date())
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quarantine_until: Mapped[date | None] = mapped_column(Date())
    customer_name: Mapped[str | None] = mapped_column(String(200))
    import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ipam_import_batches.id", ondelete="RESTRICT")
    )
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


class IpamCustomer(Base):
    __tablename__ = "ipam_customers"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="name_nonempty"),
        UniqueConstraint("code", name="uq_ipam_customers_code"),
        Index("ix_ipam_customers_name", "name"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str | None] = mapped_column(String(64))
    primary_contact: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    abuse_email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IpamRegistryBlock(Base):
    __tablename__ = "ipam_registry_blocks"
    __table_args__ = (
        CheckConstraint("source_type IN ('apnic','upstream','other')", name="source_type"),
        CheckConstraint(
            "return_date IS NULL OR date_received IS NULL OR return_date >= date_received",
            name="valid_dates",
        ),
        PrimaryKeyConstraint("id"),
        UniqueConstraint("prefix_id", name="uq_ipam_registry_blocks_prefix"),
        Index("ix_ipam_registry_blocks_provider", "provider"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    prefix_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ipam_prefixes.id", ondelete="RESTRICT"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(200))
    contract_reference: Mapped[str | None] = mapped_column(String(200))
    netname: Mapped[str | None] = mapped_column(String(200))
    date_received: Mapped[date | None] = mapped_column(Date())
    return_date: Mapped[date | None] = mapped_column(Date())
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IpamAssignment(Base):
    __tablename__ = "ipam_assignments"
    __table_args__ = (
        CheckConstraint(
            "assignment_kind IN ('assignment','sub-allocation')",
            name="assignment_kind",
        ),
        CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="valid_dates",
        ),
        CheckConstraint(
            "cancelled_at IS NULL OR end_date IS NULL",
            name="cancelled_not_released",
        ),
        Index("ix_ipam_assignments_customer_dates", "customer_id", "start_date", "end_date"),
        Index(
            "uq_ipam_assignments_open_prefix",
            "prefix_id",
            unique=True,
            postgresql_where=text("end_date IS NULL AND cancelled_at IS NULL"),
        ),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    prefix_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ipam_prefixes.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ipam_customers.id", ondelete="RESTRICT"), nullable=False
    )
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="SET NULL")
    )
    assignment_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    order_reference: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date] = mapped_column(Date(), nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ipam_import_batches.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IpamImportBatch(Base):
    __tablename__ = "ipam_import_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('previewed','committed','undone','failed')",
            name="status",
        ),
        Index("ix_ipam_import_batches_created", "created_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="previewed")
    mapping_json: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    preview_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    row_count: Mapped[int] = mapped_column(nullable=False)
    error_count: Mapped[int] = mapped_column(nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


__all__ = [
    "IanaSpecialPrefix",
    "IpamAssignment",
    "IpamAuditEvent",
    "IpamCustomer",
    "IpamImportBatch",
    "IpamPrefix",
    "IpamRegistryBlock",
]
