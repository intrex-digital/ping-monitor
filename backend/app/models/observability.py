"""SNMP profiles and bounded trap/syslog evidence tables."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SnmpProfile(Base):
    __tablename__ = "snmp_profiles"
    __table_args__ = (
        CheckConstraint("version IN ('v2c','v3')", name="version"),
        UniqueConstraint("target_id", name="uq_snmp_profiles_target"),
        Index("ix_snmp_profiles_due", "enabled", "next_poll_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(4), nullable=False)
    encrypted_config: Mapped[str] = mapped_column(Text, nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SnmpSample(Base):
    __tablename__ = "snmp_samples"
    __table_args__ = (
        Index("ix_snmp_samples_target_at", "target_id", "sampled_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("snmp_profiles.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    uptime_ticks: Mapped[int | None] = mapped_column(BigInteger)
    cpu_pct: Mapped[float | None] = mapped_column(Float)
    memory_pct: Mapped[float | None] = mapped_column(Float)
    temperature_c: Mapped[float | None] = mapped_column(Float)
    ups_status: Mapped[str | None] = mapped_column(String(100))
    battery_pct: Mapped[float | None] = mapped_column(Float)
    interfaces_json: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    unknown_oids_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)


class SnmpTrap(Base):
    __tablename__ = "snmp_traps"
    __table_args__ = (
        Index("ix_snmp_traps_target_at", "target_id", "received_at"),
        Index("ix_snmp_traps_source_at", "source_ip", "received_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="SET NULL")
    )
    source_ip: Mapped[str] = mapped_column(String(45), nullable=False)
    normalized_oid: Mapped[str] = mapped_column(String(256), nullable=False)
    values_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    recognized: Mapped[bool] = mapped_column(Boolean, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SyslogEvent(Base):
    __tablename__ = "syslog_events"
    __table_args__ = (
        Index("ix_syslog_events_target_at", "target_id", "received_at"),
        Index("ix_syslog_events_severity_at", "severity", "received_at"),
        Index("ix_syslog_events_source_at", "source_ip", "received_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="SET NULL")
    )
    source_ip: Mapped[str] = mapped_column(String(45), nullable=False)
    hostname: Mapped[str | None] = mapped_column(String(253))
    facility: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[int] = mapped_column(Integer, nullable=False)
    program: Mapped[str | None] = mapped_column(String(100))
    message: Mapped[str] = mapped_column(String(4096), nullable=False)
    raw_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ObservabilityPatternRule(Base):
    __tablename__ = "observability_pattern_rules"
    __table_args__ = (
        CheckConstraint("source_kind IN ('trap','syslog')", name="source_kind"),
        CheckConstraint("severity IN ('warning','critical')", name="severity"),
        UniqueConstraint("name", name="uq_observability_pattern_rules_name"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    pattern: Mapped[str] = mapped_column(String(512), nullable=False)
    severity: Mapped[str] = mapped_column(String(8), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
