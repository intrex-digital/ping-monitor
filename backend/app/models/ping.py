"""Ping results and their hourly summaries."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# The values match app.network.results.PingOutcome. A text column with a check constraint is used
# rather than a PostgreSQL enum, because adding a value to an enum needs its own migration and the
# application is the only writer.
OUTCOME_VALUES = ("reply", "timeout", "error")


class PingRecord(Base):
    """One echo request and what came back.

    Partitioned by day on `sent_at`, so retention is a matter of dropping whole partitions. The
    primary key has to contain the partition key, hence the composite key.
    """

    __tablename__ = "ping_results"
    __table_args__ = (
        PrimaryKeyConstraint("id", "sent_at"),
        CheckConstraint("outcome IN ('reply', 'timeout', 'error')", name="outcome_valid"),
        Index("ix_ping_results_host_id_sent_at", "host_id", "sent_at"),
        {"postgresql_partition_by": "RANGE (sent_at)"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    host_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    rtt_ms: Mapped[float | None] = mapped_column(Float)
    error: Mapped[str | None] = mapped_column(Text)


class PingHourly(Base):
    """A clock hour of results for one host, kept for a year after the raw rows are dropped."""

    __tablename__ = "ping_hourly"
    __table_args__ = (PrimaryKeyConstraint("host_id", "bucket_start"),)

    host_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
    )
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent: Mapped[int] = mapped_column(Integer, nullable=False)
    received: Mapped[int] = mapped_column(Integer, nullable=False)
    min_rtt_ms: Mapped[float | None] = mapped_column(Float)
    sum_rtt_ms: Mapped[float | None] = mapped_column(Float)
    max_rtt_ms: Mapped[float | None] = mapped_column(Float)
