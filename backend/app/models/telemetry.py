"""Immutable probe samples and their pre-aggregated rollups."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProbeSample(Base):
    """One immutable probe result.

    Partitioned by day on `ts`. The primary key includes the partition key; the natural unique key
    makes a retried ingestion batch idempotent.
    """

    __tablename__ = "probe_samples"
    __table_args__ = (
        CheckConstraint("status IN (0,1,2)", name="status"),
        CheckConstraint("status <> 0 OR rtt_us IS NOT NULL", name="ok_rtt"),
        UniqueConstraint(
            "target_id",
            "worker_id",
            "ts",
            name="uq_probe_samples_target_id_worker_id_ts",
        ),
        Index("ix_probe_samples_target_worker_ts", "target_id", "worker_id", "ts"),
        Index(
            "ix_probe_samples_ts_brin",
            "ts",
            postgresql_using="brin",
            postgresql_with={"pages_per_range": 32},
        ),
        PrimaryKeyConstraint("sample_id", "ts"),
        {"postgresql_partition_by": "RANGE (ts)"},
    )

    sample_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rtt_us: Mapped[int | None] = mapped_column(Integer)
    dns_lookup_us: Mapped[int | None] = mapped_column(Integer)
    ttl: Mapped[int | None] = mapped_column(SmallInteger)
    icmp_type: Mapped[int | None] = mapped_column(SmallInteger)
    icmp_code: Mapped[int | None] = mapped_column(SmallInteger)
    error_detail: Mapped[str | None] = mapped_column(String(128))


class ProbeRollup1m(Base):
    """One minute of probe aggregates for a target/worker."""

    __tablename__ = "probe_rollups_1m"
    __table_args__ = (
        CheckConstraint("sent_count >= 0", name="sent"),
        CheckConstraint("ok_count >= 0 AND ok_count <= sent_count", name="ok"),
        CheckConstraint("loss_pct >= 0 AND loss_pct <= 100", name="loss"),
        CheckConstraint("jitter_us IS NULL OR jitter_us >= 0", name="jitter"),
        CheckConstraint("consecutive_loss_max >= 0", name="streak"),
        PrimaryKeyConstraint("target_id", "worker_id", "bucket_start"),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ok_count: Mapped[int] = mapped_column(Integer, nullable=False)
    loss_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    rtt_min_us: Mapped[int | None] = mapped_column(Integer)
    rtt_avg_us: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    rtt_p95_us: Mapped[int | None] = mapped_column(Integer)
    rtt_p99_us: Mapped[int | None] = mapped_column(Integer)
    rtt_max_us: Mapped[int | None] = mapped_column(Integer)
    jitter_us: Mapped[int | None] = mapped_column(Integer)
    consecutive_loss_max: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)


class ProbeRollup1h(Base):
    """One hour of probe aggregates, sealed from raw samples when the hour closes."""

    __tablename__ = "probe_rollups_1h"
    __table_args__ = (
        CheckConstraint("sent_count >= 0", name="sent"),
        CheckConstraint("ok_count >= 0 AND ok_count <= sent_count", name="ok"),
        CheckConstraint("loss_pct >= 0 AND loss_pct <= 100", name="loss"),
        CheckConstraint("jitter_us IS NULL OR jitter_us >= 0", name="jitter"),
        CheckConstraint("consecutive_loss_max >= 0", name="streak"),
        PrimaryKeyConstraint("target_id", "worker_id", "bucket_start"),
        {"postgresql_partition_by": "RANGE (bucket_start)"},
    )

    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ok_count: Mapped[int] = mapped_column(Integer, nullable=False)
    loss_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    rtt_min_us: Mapped[int | None] = mapped_column(Integer)
    rtt_avg_us: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    rtt_p95_us: Mapped[int | None] = mapped_column(Integer)
    rtt_p99_us: Mapped[int | None] = mapped_column(Integer)
    rtt_max_us: Mapped[int | None] = mapped_column(Integer)
    jitter_us: Mapped[int | None] = mapped_column(Integer)
    consecutive_loss_max: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    sealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
