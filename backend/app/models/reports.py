"""Scheduled SLA report configuration."""

from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    Time,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ReportSchedule(Base):
    """A recurring SLA report delivered through configured alert routes."""

    __tablename__ = "report_schedules"
    __table_args__ = (
        CheckConstraint("cadence IN ('daily','weekly','monthly')", name="cadence"),
        CheckConstraint(
            "period IN ('24h','7d','30d','90d','365d','calendar_month')",
            name="period",
        ),
        CheckConstraint(
            "scope_type IN ('all','target','group','site')",
            name="scope_type",
        ),
        CheckConstraint(
            "(scope_type = 'all' AND scope_id IS NULL) OR "
            "(scope_type <> 'all' AND scope_id IS NOT NULL)",
            name="scope_id",
        ),
        CheckConstraint(
            "weekday IS NULL OR weekday BETWEEN 0 AND 6",
            name="weekday",
        ),
        CheckConstraint(
            "day_of_month IS NULL OR day_of_month BETWEEN 1 AND 28",
            name="day_of_month",
        ),
        CheckConstraint(
            "sla_target_pct > 0 AND sla_target_pct <= 100",
            name="sla_target",
        ),
        Index("ix_report_schedules_due", "enabled", "next_run_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cadence: Mapped[str] = mapped_column(String(12), nullable=False)
    period: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(12), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(BigInteger)
    sla_target_pct: Mapped[float] = mapped_column(nullable=False)
    channels_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), server_default="UTC", nullable=False)
    delivery_time: Mapped[time] = mapped_column(Time(timezone=False), nullable=False)
    weekday: Mapped[int | None] = mapped_column()
    day_of_month: Mapped[int | None] = mapped_column()
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
