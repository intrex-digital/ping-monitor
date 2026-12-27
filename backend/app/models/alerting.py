"""Alert rules, durable rule state and incidents."""

from __future__ import annotations

from datetime import datetime
from datetime import time as datetime_time
from decimal import Decimal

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
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AlertRule(Base):
    """A rolling-window rule with separate trigger and clear behaviour."""

    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(
            "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us',"
            "'flap_count_1h','service_check_failure','pattern_match')",
            name="metric",
        ),
        CheckConstraint("group_id IS NULL OR site_id IS NULL", name="scope"),
        CheckConstraint("operator IN ('gt','gte','lt','lte')", name="operator"),
        CheckConstraint(
            "baseline_multiplier IS NULL OR baseline_multiplier > 0",
            name="baseline",
        ),
        CheckConstraint("window_seconds BETWEEN 10 AND 604800", name="window"),
        CheckConstraint("min_samples >= 1", name="min_samples"),
        CheckConstraint("clear_window_seconds BETWEEN 10 AND 604800", name="clear_window"),
        CheckConstraint("severity IN ('warning','critical')", name="severity"),
        UniqueConstraint("name", name="uq_alert_rules_name"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    operator: Mapped[str] = mapped_column(String(8), nullable=False)
    threshold_value: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    baseline_multiplier: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    min_samples: Mapped[int] = mapped_column(Integer, server_default="10", nullable=False)
    clear_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[str] = mapped_column(String(8), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    group_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("device_groups.id", ondelete="RESTRICT")
    )
    site_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class AlertIncident(Base):
    """One firing or resolved incident for a rule/target/worker."""

    __tablename__ = "alert_incidents"
    __table_args__ = (
        CheckConstraint("state IN ('firing','resolved')", name="state"),
        CheckConstraint(
            "(state = 'firing' AND resolved_at IS NULL) OR "
            "(state = 'resolved' AND resolved_at IS NOT NULL)",
            name="resolved",
        ),
        CheckConstraint("sample_count >= 0", name="sample_count"),
        Index(
            "uq_alert_incidents_open",
            "dedup_key",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
        Index("ix_alert_incidents_target_opened", "target_id", "opened_at"),
        Index("ix_alert_incidents_group", "group_key", "opened_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    rule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("alert_rules.id"), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(12), server_default="firing", nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    peak_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    last_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    sample_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    suppressed: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), nullable=False)
    suppressed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("targets.id"))
    dedup_key: Mapped[str] = mapped_column(String(200), nullable=False)
    group_key: Mapped[str | None] = mapped_column(String(200))
    parent_incident_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("alert_incidents.id", ondelete="SET NULL")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[str | None] = mapped_column(String(100))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    escalation_tier: Mapped[int] = mapped_column(SmallInteger, server_default="0", nullable=False)
    next_escalation_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notification_state: Mapped[str] = mapped_column(
        String(16), server_default="pending", nullable=False
    )
    recovery_summary: Mapped[dict[str, object] | None] = mapped_column(JSONB)


class AlertRuleState(Base):
    """The durable trigger/clear timers for one rule and target/worker."""

    __tablename__ = "alert_rule_states"
    __table_args__ = (
        Index("ix_alert_rule_states_target", "target_id"),
        PrimaryKeyConstraint("rule_id", "target_id", "worker_id"),
    )

    rule_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("probe_workers.id"), nullable=False)
    last_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    condition_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clear_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationOutbox(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','sending','sent','failed','suppressed')", name="status"
        ),
        CheckConstraint("urgency IN ('critical','warning','info','recovery')", name="urgency"),
        CheckConstraint(
            "incident_id IS NOT NULL OR report_schedule_id IS NOT NULL",
            name="owner",
        ),
        UniqueConstraint("dedup_key", name="uq_notification_outbox_dedup"),
        Index("ix_notification_outbox_status_created", "status", "created_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    incident_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("alert_incidents.id", ondelete="CASCADE")
    )
    report_schedule_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("report_schedules.id", ondelete="SET NULL")
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    urgency: Mapped[str] = mapped_column(String(12), nullable=False)
    status: Mapped[str] = mapped_column(String(12), server_default="pending", nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(200), nullable=False)
    payload_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_detail: Mapped[str | None] = mapped_column(Text)
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertChannel(Base):
    """One configured delivery destination for an alert route."""

    __tablename__ = "alert_channels"
    __table_args__ = (
        CheckConstraint("route IN ('email','chat','page','recovery')", name="route"),
        CheckConstraint(
            "provider IN ('smtp','telegram','teams','slack','webhook','sms_webhook')",
            name="provider",
        ),
        CheckConstraint(
            "(quiet_start IS NULL AND quiet_end IS NULL) OR "
            "(quiet_start IS NOT NULL AND quiet_end IS NOT NULL)",
            name="quiet_hours",
        ),
        UniqueConstraint("route", name="uq_alert_channels_route"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    route: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    encrypted_config: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), nullable=False)
    quiet_start: Mapped[datetime_time | None] = mapped_column(Time(timezone=False))
    quiet_end: Mapped[datetime_time | None] = mapped_column(Time(timezone=False))
    timezone: Mapped[str] = mapped_column(String(64), server_default="UTC", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
