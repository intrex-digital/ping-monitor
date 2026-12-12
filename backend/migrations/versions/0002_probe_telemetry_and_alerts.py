"""Add the version 2 probe telemetry and alerting schema.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12

This migration is additive. It does not move or read the 1.1.x host/results tables; the backfill is
TASK-064. It creates the partitioned telemetry tables and their partition helpers, the
current-state and alert tables, the one local worker and the six starter rules.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The first install is usable immediately; the maintenance/backfill tasks create the longer history.
SAMPLE_DAYS_BEHIND = 1
SAMPLE_DAYS_AHEAD = 3
ROLLUP_DAYS_BEHIND = 7
ROLLUP_DAYS_AHEAD = 3
ROLLUP_MONTHS_BEHIND = 3
ROLLUP_MONTHS_AHEAD = 1


PARTITION_FUNCTIONS = (
    """
    CREATE OR REPLACE FUNCTION create_probe_samples_partition(target_day date)
    RETURNS void
    LANGUAGE plpgsql
    AS $$
    DECLARE
        partition_name text;
    BEGIN
        IF target_day IS NULL THEN
            RAISE EXCEPTION 'target_day is required';
        END IF;
        partition_name := 'probe_samples_' || to_char(target_day, 'YYYYMMDD');
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF probe_samples '
            'FOR VALUES FROM (%L) TO (%L)',
            partition_name,
            (target_day::timestamp AT TIME ZONE 'UTC'),
            ((target_day + 1)::timestamp AT TIME ZONE 'UTC')
        );
    END;
    $$;
    """,
    """
    CREATE OR REPLACE FUNCTION create_probe_rollups_1m_partition(target_day date)
    RETURNS void
    LANGUAGE plpgsql
    AS $$
    DECLARE
        partition_name text;
    BEGIN
        IF target_day IS NULL THEN
            RAISE EXCEPTION 'target_day is required';
        END IF;
        partition_name := 'probe_rollups_1m_' || to_char(target_day, 'YYYYMMDD');
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF probe_rollups_1m '
            'FOR VALUES FROM (%L) TO (%L)',
            partition_name,
            (target_day::timestamp AT TIME ZONE 'UTC'),
            ((target_day + 1)::timestamp AT TIME ZONE 'UTC')
        );
    END;
    $$;
    """,
    """
    CREATE OR REPLACE FUNCTION create_probe_rollups_1h_partition(month_start date)
    RETURNS void
    LANGUAGE plpgsql
    AS $$
    DECLARE
        partition_name text;
    BEGIN
        IF month_start IS NULL THEN
            RAISE EXCEPTION 'month_start is required';
        END IF;
        partition_name := 'probe_rollups_1h_' || to_char(month_start, 'YYYYMM');
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS %I PARTITION OF probe_rollups_1h '
            'FOR VALUES FROM (%L) TO (%L)',
            partition_name,
            (month_start::timestamp AT TIME ZONE 'UTC'),
            ((month_start + interval '1 month')::timestamp AT TIME ZONE 'UTC')
        );
    END;
    $$;
    """,
)


def _add_months(day: date, months: int) -> date:
    """Return the first day of the month `months` away from `day`'s month."""
    total = day.year * 12 + (day.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def _create_samples_partition(day: date) -> None:
    op.execute(sa.text("SELECT create_probe_samples_partition(:day)").bindparams(day=day))


def _create_1m_partition(day: date) -> None:
    op.execute(sa.text("SELECT create_probe_rollups_1m_partition(:day)").bindparams(day=day))


def _create_1h_partition(month_start: date) -> None:
    op.execute(
        sa.text("SELECT create_probe_rollups_1h_partition(:month_start)").bindparams(
            month_start=month_start
        )
    )


def upgrade() -> None:
    op.create_table(
        "targets",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("host_or_ip", sa.String(length=253), nullable=False),
        sa.Column("site", sa.String(length=100), nullable=True),
        sa.Column("subnet", sa.String(length=64), nullable=True),
        sa.Column(
            "tags_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("protocol", sa.String(length=8), server_default="icmp", nullable=False),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("interval_ms", sa.Integer(), server_default="5000", nullable=False),
        sa.Column("timeout_ms", sa.Integer(), server_default="1000", nullable=False),
        sa.Column("payload_bytes", sa.Integer(), server_default="56", nullable=False),
        sa.Column("df_flag", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("dscp", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("dns_check_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("protocol IN ('icmp','tcp','udp')", name="ck_targets_protocol"),
        sa.CheckConstraint(
            "(protocol = 'icmp' AND port IS NULL) OR "
            "(protocol IN ('tcp','udp') AND port IS NOT NULL)",
            name="ck_targets_port_protocol",
        ),
        sa.CheckConstraint("interval_ms >= 1000", name="ck_targets_interval"),
        sa.CheckConstraint("timeout_ms BETWEEN 50 AND 60000", name="ck_targets_timeout"),
        sa.CheckConstraint("payload_bytes BETWEEN 0 AND 65507", name="ck_targets_payload"),
        sa.CheckConstraint("dscp BETWEEN 0 AND 63", name="ck_targets_dscp"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_targets")),
    )
    op.create_index("ix_targets_enabled_name", "targets", ["enabled", "name"])
    op.create_index(
        "ix_targets_site",
        "targets",
        ["site"],
        postgresql_where=sa.text("site IS NOT NULL"),
    )
    op.create_index("ix_targets_tags", "targets", ["tags_json"], postgresql_using="gin")
    op.create_index(
        "uq_targets_icmp",
        "targets",
        ["host_or_ip"],
        unique=True,
        postgresql_where=sa.text("protocol = 'icmp'"),
    )
    op.create_index(
        "uq_targets_port",
        "targets",
        ["host_or_ip", "protocol", "port"],
        unique=True,
        postgresql_where=sa.text("protocol IN ('tcp','udp')"),
    )

    op.create_table(
        "probe_workers",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("region_or_site", sa.String(length=100), nullable=True),
        sa.Column("source_ip", postgresql.INET(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active','draining','offline')",
            name="ck_probe_workers_status",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_probe_workers")),
        sa.UniqueConstraint("name", name=op.f("uq_probe_workers_name")),
    )

    op.create_table(
        "probe_samples",
        sa.Column("sample_id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.SmallInteger(), nullable=False),
        sa.Column("rtt_us", sa.Integer(), nullable=True),
        sa.Column("dns_lookup_us", sa.Integer(), nullable=True),
        sa.Column("ttl", sa.SmallInteger(), nullable=True),
        sa.Column("icmp_type", sa.SmallInteger(), nullable=True),
        sa.Column("icmp_code", sa.SmallInteger(), nullable=True),
        sa.Column("error_detail", sa.String(length=128), nullable=True),
        sa.CheckConstraint("status IN (0,1,2)", name="ck_probe_samples_status"),
        sa.CheckConstraint("status <> 0 OR rtt_us IS NOT NULL", name="ck_probe_samples_ok_rtt"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_probe_samples_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_probe_samples_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint("sample_id", "ts", name=op.f("pk_probe_samples")),
        sa.UniqueConstraint(
            "target_id",
            "worker_id",
            "ts",
            name=op.f("uq_probe_samples_target_id_worker_id_ts"),
        ),
        postgresql_partition_by="RANGE (ts)",
    )
    op.create_index(
        "ix_probe_samples_target_worker_ts",
        "probe_samples",
        ["target_id", "worker_id", "ts"],
    )
    op.create_index(
        "ix_probe_samples_ts_brin",
        "probe_samples",
        ["ts"],
        postgresql_using="brin",
        postgresql_with={"pages_per_range": 32},
    )

    op.create_table(
        "probe_rollups_1m",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_count", sa.Integer(), nullable=False),
        sa.Column("ok_count", sa.Integer(), nullable=False),
        sa.Column("loss_pct", sa.Numeric(6, 3), nullable=False),
        sa.Column("rtt_min_us", sa.Integer(), nullable=True),
        sa.Column("rtt_avg_us", sa.Numeric(10, 2), nullable=True),
        sa.Column("rtt_p95_us", sa.Integer(), nullable=True),
        sa.Column("rtt_p99_us", sa.Integer(), nullable=True),
        sa.Column("rtt_max_us", sa.Integer(), nullable=True),
        sa.Column("jitter_us", sa.Integer(), nullable=True),
        sa.Column("consecutive_loss_max", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("sent_count >= 0", name="ck_probe_rollups_1m_sent"),
        sa.CheckConstraint(
            "ok_count >= 0 AND ok_count <= sent_count",
            name="ck_probe_rollups_1m_ok",
        ),
        sa.CheckConstraint("loss_pct >= 0 AND loss_pct <= 100", name="ck_probe_rollups_1m_loss"),
        sa.CheckConstraint(
            "jitter_us IS NULL OR jitter_us >= 0", name="ck_probe_rollups_1m_jitter"
        ),
        sa.CheckConstraint("consecutive_loss_max >= 0", name="ck_probe_rollups_1m_streak"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_probe_rollups_1m_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_probe_rollups_1m_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint(
            "target_id",
            "worker_id",
            "bucket_start",
            name=op.f("pk_probe_rollups_1m"),
        ),
        postgresql_partition_by="RANGE (bucket_start)",
    )

    op.create_table(
        "probe_rollups_1h",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_count", sa.Integer(), nullable=False),
        sa.Column("ok_count", sa.Integer(), nullable=False),
        sa.Column("loss_pct", sa.Numeric(6, 3), nullable=False),
        sa.Column("rtt_min_us", sa.Integer(), nullable=True),
        sa.Column("rtt_avg_us", sa.Numeric(10, 2), nullable=True),
        sa.Column("rtt_p95_us", sa.Integer(), nullable=True),
        sa.Column("rtt_p99_us", sa.Integer(), nullable=True),
        sa.Column("rtt_max_us", sa.Integer(), nullable=True),
        sa.Column("jitter_us", sa.Integer(), nullable=True),
        sa.Column("consecutive_loss_max", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("sent_count >= 0", name="ck_probe_rollups_1h_sent"),
        sa.CheckConstraint(
            "ok_count >= 0 AND ok_count <= sent_count",
            name="ck_probe_rollups_1h_ok",
        ),
        sa.CheckConstraint("loss_pct >= 0 AND loss_pct <= 100", name="ck_probe_rollups_1h_loss"),
        sa.CheckConstraint(
            "jitter_us IS NULL OR jitter_us >= 0", name="ck_probe_rollups_1h_jitter"
        ),
        sa.CheckConstraint("consecutive_loss_max >= 0", name="ck_probe_rollups_1h_streak"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_probe_rollups_1h_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_probe_rollups_1h_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint(
            "target_id",
            "worker_id",
            "bucket_start",
            name=op.f("pk_probe_rollups_1h"),
        ),
        postgresql_partition_by="RANGE (bucket_start)",
    )

    op.create_table(
        "target_states",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("health_state", sa.String(length=16), nullable=False),
        sa.Column("state_since", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_rtt_us", sa.Integer(), nullable=True),
        sa.Column("current_loss_streak", sa.Integer(), server_default="0", nullable=False),
        sa.Column("flap_count_1h", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_sample_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "health_state IN ('up','degraded','down','unknown')",
            name="ck_target_states_health",
        ),
        sa.CheckConstraint("current_loss_streak >= 0", name="ck_target_states_streak"),
        sa.CheckConstraint("flap_count_1h >= 0", name="ck_target_states_flap"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_target_states_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_target_states_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint("target_id", "worker_id", name=op.f("pk_target_states")),
    )

    op.create_table(
        "target_health_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("from_state", sa.String(length=16), nullable=False),
        sa.Column("to_state", sa.String(length=16), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.CheckConstraint(
            "from_state IN ('up','degraded','down','unknown')",
            name="ck_target_health_events_from",
        ),
        sa.CheckConstraint(
            "to_state IN ('up','degraded','down','unknown')",
            name="ck_target_health_events_to",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_target_health_events_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_target_health_events_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_target_health_events")),
    )
    op.create_index(
        "ix_target_health_events_target_at",
        "target_health_events",
        ["target_id", "at"],
    )

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("metric", sa.String(length=32), nullable=False),
        sa.Column("operator", sa.String(length=8), nullable=False),
        sa.Column("threshold_value", sa.Numeric(12, 3), nullable=False),
        sa.Column("baseline_multiplier", sa.Numeric(5, 2), nullable=True),
        sa.Column("window_seconds", sa.Integer(), nullable=False),
        sa.Column("min_samples", sa.Integer(), server_default="10", nullable=False),
        sa.Column("clear_window_seconds", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(length=8), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us',"
            "'flap_count_1h')",
            name="ck_alert_rules_metric",
        ),
        sa.CheckConstraint("operator IN ('gt','gte','lt','lte')", name="ck_alert_rules_operator"),
        sa.CheckConstraint(
            "baseline_multiplier IS NULL OR baseline_multiplier > 0",
            name="ck_alert_rules_baseline",
        ),
        sa.CheckConstraint("window_seconds BETWEEN 10 AND 604800", name="ck_alert_rules_window"),
        sa.CheckConstraint("min_samples >= 1", name="ck_alert_rules_min_samples"),
        sa.CheckConstraint(
            "clear_window_seconds BETWEEN 10 AND 604800",
            name="ck_alert_rules_clear_window",
        ),
        sa.CheckConstraint("severity IN ('warning','critical')", name="ck_alert_rules_severity"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rules")),
        sa.UniqueConstraint("name", name=op.f("uq_alert_rules_name")),
    )

    op.create_table(
        "alert_incidents",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("rule_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=12), server_default="firing", nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("peak_value", sa.Numeric(12, 3), nullable=True),
        sa.Column("last_value", sa.Numeric(12, 3), nullable=True),
        sa.Column("sample_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("suppressed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("suppressed_by", sa.BigInteger(), nullable=True),
        sa.CheckConstraint("state IN ('firing','resolved')", name="ck_alert_incidents_state"),
        sa.CheckConstraint(
            "(state = 'firing' AND resolved_at IS NULL) OR "
            "(state = 'resolved' AND resolved_at IS NOT NULL)",
            name="ck_alert_incidents_resolved",
        ),
        sa.CheckConstraint("sample_count >= 0", name="ck_alert_incidents_sample_count"),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["alert_rules.id"],
            name=op.f("fk_alert_incidents_rule_id_alert_rules"),
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_alert_incidents_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_alert_incidents_worker_id_probe_workers"),
        ),
        sa.ForeignKeyConstraint(
            ["suppressed_by"],
            ["targets.id"],
            name=op.f("fk_alert_incidents_suppressed_by_targets"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_incidents")),
    )
    op.create_index(
        "uq_alert_incidents_open",
        "alert_incidents",
        ["rule_id", "target_id", "worker_id"],
        unique=True,
        postgresql_where=sa.text("state = 'firing'"),
    )
    op.create_index(
        "ix_alert_incidents_target_opened",
        "alert_incidents",
        ["target_id", "opened_at"],
    )

    op.create_table(
        "alert_rule_states",
        sa.Column("rule_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Numeric(12, 3), nullable=True),
        sa.Column("condition_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clear_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["alert_rules.id"],
            name=op.f("fk_alert_rule_states_rule_id_alert_rules"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_alert_rule_states_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_alert_rule_states_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint(
            "rule_id",
            "target_id",
            "worker_id",
            name=op.f("pk_alert_rule_states"),
        ),
    )
    op.create_index("ix_alert_rule_states_target", "alert_rule_states", ["target_id"])

    op.create_table(
        "maintenance_windows",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("site", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_maintenance_windows_range"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_maintenance_windows_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_maintenance_windows")),
    )
    op.create_index(
        "ix_maintenance_windows_target_starts",
        "maintenance_windows",
        ["target_id", "starts_at"],
    )

    op.create_table(
        "target_dependencies",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("depends_on_target_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "target_id <> depends_on_target_id",
            name="ck_target_dependencies_distinct",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_target_dependencies_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["depends_on_target_id"],
            ["targets.id"],
            name=op.f("fk_target_dependencies_depends_on_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "target_id",
            "depends_on_target_id",
            name=op.f("pk_target_dependencies"),
        ),
    )
    op.create_index(
        "ix_target_dependencies_depends_on",
        "target_dependencies",
        ["depends_on_target_id"],
    )

    op.create_table(
        "target_baselines",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("p50_us", sa.Integer(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("p50_us >= 0", name="ck_target_baselines_p50"),
        sa.CheckConstraint("sample_count >= 0", name="ck_target_baselines_samples"),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_target_baselines_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_target_baselines_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint("target_id", "worker_id", name=op.f("pk_target_baselines")),
    )

    op.create_table(
        "probe_leases",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_token", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_probe_leases_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"],
            ["probe_workers.id"],
            name=op.f("fk_probe_leases_worker_id_probe_workers"),
        ),
        sa.PrimaryKeyConstraint("target_id", name=op.f("pk_probe_leases")),
    )

    for statement in PARTITION_FUNCTIONS:
        op.execute(statement)

    today = date.today()
    for offset in range(-SAMPLE_DAYS_BEHIND, SAMPLE_DAYS_AHEAD + 1):
        _create_samples_partition(today + timedelta(days=offset))
    for offset in range(-ROLLUP_DAYS_BEHIND, ROLLUP_DAYS_AHEAD + 1):
        _create_1m_partition(today + timedelta(days=offset))
    first_of_month = today.replace(day=1)
    for offset in range(-ROLLUP_MONTHS_BEHIND, ROLLUP_MONTHS_AHEAD + 1):
        _create_1h_partition(_add_months(first_of_month, offset))

    # One local worker: the first implementation runs all probes in this process.
    op.execute(
        """
        INSERT INTO probe_workers
            (id, name, region_or_site, source_ip, status, last_heartbeat_at)
        OVERRIDING SYSTEM VALUE
        VALUES (1, 'local', 'local', '127.0.0.1', 'active', now())
        """
    )
    op.execute("SELECT setval(pg_get_serial_sequence('probe_workers', 'id'), 1, true)")

    rules = [
        {
            "name": "Host / Link Down",
            "metric": "consecutive_timeouts",
            "operator": "gte",
            "threshold_value": 5,
            "baseline_multiplier": None,
            "window_seconds": 30,
            "min_samples": 5,
            "clear_window_seconds": 30,
            "severity": "critical",
            "description": (
                "Five consecutive timeouts, or 95% loss over 30 s with at least 10 samples."
            ),
        },
        {
            "name": "Link Loss Warning",
            "metric": "loss_pct",
            "operator": "gt",
            "threshold_value": 5,
            "baseline_multiplier": None,
            "window_seconds": 120,
            "min_samples": 10,
            "clear_window_seconds": 120,
            "severity": "warning",
            "description": "More than 5% loss over a two-minute window.",
        },
        {
            "name": "Link Loss Critical",
            "metric": "loss_pct",
            "operator": "gt",
            "threshold_value": 20,
            "baseline_multiplier": None,
            "window_seconds": 120,
            "min_samples": 10,
            "clear_window_seconds": 120,
            "severity": "critical",
            "description": "More than 20% loss over a two-minute window.",
        },
        {
            "name": "Latency Degradation",
            "metric": "rtt_p95_us",
            "operator": "gt",
            "threshold_value": 150000,
            "baseline_multiplier": 2.5,
            "window_seconds": 180,
            "min_samples": 20,
            "clear_window_seconds": 180,
            "severity": "warning",
            "description": "p95 above 150 ms or 2.5x the seven-day median, over three minutes.",
        },
        {
            "name": "High Jitter",
            "metric": "jitter_us",
            "operator": "gt",
            "threshold_value": 30000,
            "baseline_multiplier": None,
            "window_seconds": 120,
            "min_samples": 10,
            "clear_window_seconds": 120,
            "severity": "warning",
            "description": "Mean absolute RTT difference above 30 ms over two minutes.",
        },
        {
            "name": "Route Flapping",
            "metric": "flap_count_1h",
            "operator": "gte",
            "threshold_value": 6,
            "baseline_multiplier": None,
            "window_seconds": 3600,
            "min_samples": 1,
            "clear_window_seconds": 3600,
            "severity": "warning",
            "description": "Six up/down/degraded transitions in the last hour.",
        },
    ]
    op.get_bind().execute(
        sa.text(
            """
            INSERT INTO alert_rules
                (name, metric, operator, threshold_value, baseline_multiplier,
                 window_seconds, min_samples, clear_window_seconds, severity, description)
            VALUES
                (:name, :metric, :operator, :threshold_value, :baseline_multiplier,
                 :window_seconds, :min_samples, :clear_window_seconds, :severity, :description)
            """
        ),
        rules,
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS create_probe_rollups_1h_partition(date)")
    op.execute("DROP FUNCTION IF EXISTS create_probe_rollups_1m_partition(date)")
    op.execute("DROP FUNCTION IF EXISTS create_probe_samples_partition(date)")

    for table in (
        "alert_incidents",
        "alert_rule_states",
        "alert_rules",
        "target_baselines",
        "probe_leases",
        "target_health_events",
        "target_states",
        "probe_rollups_1h",
        "probe_rollups_1m",
        "probe_samples",
        "target_dependencies",
        "maintenance_windows",
        "probe_workers",
        "targets",
    ):
        op.drop_table(table)
