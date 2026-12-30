"""Targets, probe workers, current state and the small configuration tables of version 2."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Target(Base):
    """A monitored endpoint and the probe it asks for."""

    __tablename__ = "targets"
    __table_args__ = (
        CheckConstraint("protocol IN ('icmp','tcp','udp')", name="protocol"),
        CheckConstraint(
            "(protocol = 'icmp' AND port IS NULL) OR "
            "(protocol IN ('tcp','udp') AND port IS NOT NULL)",
            name="port_protocol",
        ),
        CheckConstraint("interval_ms >= 1000", name="interval"),
        CheckConstraint("timeout_ms BETWEEN 50 AND 60000", name="timeout"),
        CheckConstraint("payload_bytes BETWEEN 0 AND 65507", name="payload"),
        CheckConstraint("dscp BETWEEN 0 AND 63", name="dscp"),
        CheckConstraint(
            "auto_trace_profile IN ('default','clean','noisy')",
            name="auto_trace_profile",
        ),
        PrimaryKeyConstraint("id"),
        Index("ix_targets_enabled_name", "enabled", "name"),
        Index(
            "uq_targets_legacy_host_id",
            "legacy_host_id",
            unique=True,
            postgresql_where=text("legacy_host_id IS NOT NULL"),
        ),
        Index(
            "uq_targets_legacy_address",
            "host_or_ip",
            unique=True,
            postgresql_where=text("legacy_host_id IS NOT NULL"),
        ),
        Index(
            "ix_targets_site",
            "site",
            postgresql_where=text("site IS NOT NULL"),
        ),
        Index("ix_targets_site_id", "site_id"),
        Index("ix_targets_tags", "tags_json", postgresql_using="gin"),
        Index(
            "uq_targets_icmp",
            "host_or_ip",
            unique=True,
            postgresql_where=text("protocol = 'icmp'"),
        ),
        Index(
            "uq_targets_port",
            "host_or_ip",
            "protocol",
            "port",
            unique=True,
            postgresql_where=text("protocol IN ('tcp','udp')"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    legacy_host_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hosts.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    host_or_ip: Mapped[str] = mapped_column(String(253), nullable=False)
    site: Mapped[str | None] = mapped_column(String(100))
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    subnet: Mapped[str | None] = mapped_column(String(64))
    tags_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    protocol: Mapped[str] = mapped_column(String(8), server_default="icmp", nullable=False)
    port: Mapped[int | None] = mapped_column(Integer)
    interval_ms: Mapped[int] = mapped_column(Integer, server_default="5000", nullable=False)
    timeout_ms: Mapped[int] = mapped_column(Integer, server_default="1000", nullable=False)
    payload_bytes: Mapped[int] = mapped_column(Integer, server_default="56", nullable=False)
    df_flag: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), nullable=False)
    dscp: Mapped[int] = mapped_column(SmallInteger, server_default="0", nullable=False)
    dns_check_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), nullable=False
    )
    auto_trace_profile: Mapped[str] = mapped_column(
        String(8), server_default="default", nullable=False
    )
    alert_overrides_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), nullable=False)
    show_in_target_list: Mapped[bool] = mapped_column(
        Boolean, server_default=text("true"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class ProbeWorker(Base):
    """A vantage point that runs probes."""

    __tablename__ = "probe_workers"
    __table_args__ = (
        CheckConstraint("status IN ('active','draining','offline')", name="status"),
        CheckConstraint("transport IN ('local','remote')", name="transport"),
        UniqueConstraint("name", name="uq_probe_workers_name"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    region_or_site: Mapped[str | None] = mapped_column(String(100))
    source_ip: Mapped[str | None] = mapped_column(INET)
    remote_token_hash: Mapped[str | None] = mapped_column(String(64))
    transport: Mapped[str] = mapped_column(String(16), server_default="local", nullable=False)
    stale_after_seconds: Mapped[int] = mapped_column(Integer, server_default="300", nullable=False)
    status: Mapped[str] = mapped_column(String(16), server_default="active", nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class TargetState(Base):
    """The current health snapshot for a target/worker pair."""

    __tablename__ = "target_states"
    __table_args__ = (
        CheckConstraint("health_state IN ('up','degraded','down','unknown')", name="health"),
        CheckConstraint("current_loss_streak >= 0", name="streak"),
        CheckConstraint("flap_count_1h >= 0", name="flap"),
        PrimaryKeyConstraint("target_id", "worker_id"),
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    health_state: Mapped[str] = mapped_column(String(16), nullable=False)
    state_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_rtt_us: Mapped[int | None] = mapped_column(Integer)
    current_loss_streak: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    flap_count_1h: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    last_sample_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class TargetHealthEvent(Base):
    """A transition between displayed health states, used for flapping."""

    __tablename__ = "target_health_events"
    __table_args__ = (
        CheckConstraint("from_state IN ('up','degraded','down','unknown')", name="from"),
        CheckConstraint("to_state IN ('up','degraded','down','unknown')", name="to"),
        Index("ix_target_health_events_target_at", "target_id", "at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    from_state: Mapped[str] = mapped_column(String(16), nullable=False)
    to_state: Mapped[str] = mapped_column(String(16), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(64))


class MaintenanceWindow(Base):
    """A period in which incidents are suppressed."""

    __tablename__ = "maintenance_windows"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="range"),
        Index("ix_maintenance_windows_target_starts", "target_id", "starts_at"),
        Index("ix_maintenance_windows_site_starts", "site_id", "starts_at"),
        Index("ix_maintenance_windows_group_starts", "group_id", "starts_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE")
    )
    site: Mapped[str | None] = mapped_column(String(100))
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="RESTRICT")
    )
    group_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("device_groups.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class TargetDependency(Base):
    """A downstream target that should be suppressed when its upstream is down."""

    __tablename__ = "target_dependencies"
    __table_args__ = (
        CheckConstraint("target_id <> depends_on_target_id", name="distinct"),
        Index(
            "ix_target_dependencies_depends_on",
            "depends_on_target_id",
        ),
        PrimaryKeyConstraint("target_id", "depends_on_target_id"),
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    depends_on_target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )


class ServiceCheck(Base):
    """An application-layer check with configuration independent of its reachability probe."""

    __tablename__ = "service_checks"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('http','dns','smtp','tls','domain')",
            name="kind",
        ),
        CheckConstraint("interval_seconds BETWEEN 30 AND 86400", name="interval"),
        Index("ix_service_checks_due", "enabled", "next_run_at"),
        Index("ix_service_checks_target", "target_id", "id"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    config_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, server_default="300", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class ServiceCheckResult(Base):
    """A bounded result record for one scheduled or on-demand service check."""

    __tablename__ = "service_check_results"
    __table_args__ = (
        CheckConstraint("duration_ms >= 0", name="duration"),
        Index("ix_service_check_results_checked_at", "checked_at"),
        Index("ix_service_check_results_check_at", "check_id", "checked_at"),
        Index("ix_service_check_results_target_at", "target_id", "checked_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    check_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("service_checks.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    details_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    error_detail: Mapped[str | None] = mapped_column(String(1000))


class ServiceCheckRollup(Base):
    """Hourly service-check result and latency aggregates."""

    __tablename__ = "service_check_rollups"
    __table_args__ = (
        CheckConstraint("sent_count >= 0", name="sent"),
        CheckConstraint("ok_count >= 0 AND ok_count <= sent_count", name="ok"),
        CheckConstraint("total_duration_ms >= 0 AND max_duration_ms >= 0", name="duration"),
        Index("ix_service_check_rollups_bucket_start", "bucket_start"),
        Index("ix_service_check_rollups_target_bucket", "target_id", "bucket_start"),
        PrimaryKeyConstraint("check_id", "bucket_start"),
    )

    check_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("service_checks.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    ok_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    total_duration_ms: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    max_duration_ms: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)


class TargetBaseline(Base):
    """The seven-day median used by the latency rule."""

    __tablename__ = "target_baselines"
    __table_args__ = (
        CheckConstraint("p50_us >= 0", name="p50"),
        CheckConstraint("sample_count >= 0", name="samples"),
        PrimaryKeyConstraint("target_id", "worker_id"),
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    p50_us: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProbeLease(Base):
    """A lease that prevents two workers from probing one target at once."""

    __tablename__ = "probe_leases"
    __table_args__ = (PrimaryKeyConstraint("target_id"),)

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    owner_token: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
