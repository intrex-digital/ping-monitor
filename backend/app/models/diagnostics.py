"""Path-diagnostic run history and the interactive job queue."""

from __future__ import annotations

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
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DiagnosticJob(Base):
    __tablename__ = "diagnostic_jobs"
    __table_args__ = (
        CheckConstraint("tool_type IN ('mtr','pmtud','tcp_probe','dns_trace')", name="tool_type"),
        CheckConstraint(
            "status IN ('queued','running','completed','failed','cancelled')",
            name="status",
        ),
        Index("ix_diagnostic_jobs_status_created", "status", "created_at"),
        Index(
            "ix_diagnostic_jobs_target_auto",
            "target_id",
            "created_at",
            postgresql_where=text("triggered_by = 'auto_rule'"),
        ),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(100), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE")
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    tool_type: Mapped[str] = mapped_column(String(16), nullable=False)
    params_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default="'{}'::jsonb", nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    triggered_by: Mapped[str] = mapped_column(String(16), server_default="manual", nullable=False)
    incident_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("alert_incidents.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    output_summary: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error_detail: Mapped[str | None] = mapped_column(Text)


class TraceRun(Base):
    __tablename__ = "trace_runs"
    __table_args__ = (
        CheckConstraint("mode IN ('icmp','udp','tcp')", name="mode"),
        CheckConstraint("status IN ('running','completed','failed','cancelled')", name="status"),
        Index("ix_trace_runs_target_started", "target_id", "started_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE")
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    probe_impl: Mapped[str] = mapped_column(String(32), server_default="icmp-api", nullable=False)
    dest_port: Mapped[int | None] = mapped_column(Integer)
    max_hops: Mapped[int] = mapped_column(Integer, nullable=False)
    packet_size: Mapped[int] = mapped_column(Integer, nullable=False)
    df_flag: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    probes_per_hop: Mapped[int] = mapped_column(Integer, nullable=False)
    path_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text)
    initiated_by: Mapped[str | None] = mapped_column(String(100))
    diagnostic_job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("diagnostic_jobs.id", ondelete="SET NULL")
    )


class TraceHop(Base):
    __tablename__ = "trace_hops"
    __table_args__ = (PrimaryKeyConstraint("run_id", "hop_num"),)

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("trace_runs.id", ondelete="CASCADE"), nullable=False
    )
    hop_num: Mapped[int] = mapped_column(Integer, nullable=False)
    hop_ip: Mapped[str | None] = mapped_column(INET)
    hop_ip_alt: Mapped[list[str] | None] = mapped_column(ARRAY(INET))
    hop_hostname: Mapped[str | None] = mapped_column(String(253))
    asn: Mapped[int | None] = mapped_column(Integer)
    as_org: Mapped[str | None] = mapped_column(String(200))
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False)
    recv_count: Mapped[int] = mapped_column(Integer, nullable=False)
    loss_pct: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False)
    rtt_min_us: Mapped[int | None] = mapped_column(Integer)
    rtt_avg_us: Mapped[int | None] = mapped_column(Integer)
    rtt_max_us: Mapped[int | None] = mapped_column(Integer)
    jitter_us: Mapped[int | None] = mapped_column(Integer)
    last_rtt_us: Mapped[int | None] = mapped_column(Integer)
    probable_rate_limit: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )
    statuses: Mapped[list[str] | None] = mapped_column(ARRAY(Text))


__all__ = ["DiagnosticJob", "TraceHop", "TraceRun"]
