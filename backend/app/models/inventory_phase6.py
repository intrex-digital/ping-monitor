"""Phase 6 discovery runs and IP address reservations."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class IpReservation(Base):
    __tablename__ = "ip_reservations"
    __table_args__ = (
        CheckConstraint("kind IN ('reserved','allocated','dhcp')", name="kind"),
        Index(
            "uq_ip_reservations_subnet_address_vrf",
            "subnet",
            "address",
            "vrf",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        Index(
            "uq_ip_reservations_prefix_address",
            "prefix_id",
            "address",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        Index("ix_ip_reservations_subnet", "subnet"),
        Index("ix_ip_reservations_expiry", "expiry_date"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    subnet: Mapped[str] = mapped_column(String(43), nullable=False)
    address: Mapped[str] = mapped_column(String(45), nullable=False)
    vrf: Mapped[str] = mapped_column(String(100), nullable=False, server_default="default")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    mac: Mapped[str | None] = mapped_column(String(17))
    owner: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="SET NULL")
    )
    prefix_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ipam_prefixes.id", ondelete="SET NULL")
    )
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="SET NULL")
    )
    dns_name: Mapped[str | None] = mapped_column(String(253))
    usage: Mapped[str | None] = mapped_column(String(200))
    device_type: Mapped[str | None] = mapped_column(String(100))
    interface_name: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(200))
    vlan: Mapped[str | None] = mapped_column(String(64))
    ticket_reference: Mapped[str | None] = mapped_column(String(200))
    customer_name: Mapped[str | None] = mapped_column(String(200))
    allocation_date: Mapped[date | None] = mapped_column(Date())
    expiry_date: Mapped[date | None] = mapped_column(Date())
    custom_fields: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','complete','failed')", name="status"),
        CheckConstraint("method IN ('icmp','tcp')", name="method"),
        Index("ix_discovery_runs_started", "started_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    subnet: Mapped[str] = mapped_column(String(43), nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    port: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_addresses: Mapped[int] = mapped_column(Integer, nullable=False)
    responsive_addresses: Mapped[int] = mapped_column(Integer, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text)


class DiscoveryResult(Base):
    __tablename__ = "discovery_results"
    __table_args__ = (
        CheckConstraint(
            "change_type IN ('new','changed','unchanged','missing')",
            name="change_type",
        ),
        UniqueConstraint("run_id", "address", name="uq_discovery_results_run_address"),
        Index("ix_discovery_results_run", "run_id", "address"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("discovery_runs.id", ondelete="CASCADE"), nullable=False
    )
    address: Mapped[str] = mapped_column(String(45), nullable=False)
    hostname: Mapped[str | None] = mapped_column(String(253))
    mac: Mapped[str | None] = mapped_column(String(17))
    vendor: Mapped[str | None] = mapped_column(String(100))
    responsive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float)
    change_type: Mapped[str] = mapped_column(String(12), nullable=False)
    details_json: Mapped[dict[str, object] | None] = mapped_column(JSONB)
