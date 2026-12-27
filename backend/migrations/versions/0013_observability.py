"""Add SNMP profiles/samples/traps, syslog evidence and pattern rules.

Revision ID: 0013
Revises: 0012
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_alert_rules_metric",
        "alert_rules",
        type_="check",
    )
    op.create_check_constraint(
        "metric",
        "alert_rules",
        "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us',"
        "'flap_count_1h','service_check_failure','pattern_match')",
    )
    op.create_table(
        "snmp_profiles",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.String(length=4), nullable=False),
        sa.Column("encrypted_config", sa.Text(), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("next_poll_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_poll_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version IN ('v2c','v3')", name="version"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", name="uq_snmp_profiles_target"),
    )
    op.create_index(
        "ix_snmp_profiles_due", "snmp_profiles", ["enabled", "next_poll_at"], unique=False
    )

    op.create_table(
        "snmp_samples",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("uptime_ticks", sa.BigInteger(), nullable=True),
        sa.Column("cpu_pct", sa.Float(), nullable=True),
        sa.Column("memory_pct", sa.Float(), nullable=True),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("ups_status", sa.String(length=100), nullable=True),
        sa.Column("battery_pct", sa.Float(), nullable=True),
        sa.Column("interfaces_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("unknown_oids_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["snmp_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_snmp_samples_target_at", "snmp_samples", ["target_id", "sampled_at"], unique=False
    )

    op.create_table(
        "snmp_traps",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("source_ip", sa.String(length=45), nullable=False),
        sa.Column("normalized_oid", sa.String(length=256), nullable=False),
        sa.Column("values_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("recognized", sa.Boolean(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_snmp_traps_target_at", "snmp_traps", ["target_id", "received_at"], unique=False
    )
    op.create_index(
        "ix_snmp_traps_source_at", "snmp_traps", ["source_ip", "received_at"], unique=False
    )

    op.create_table(
        "syslog_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("source_ip", sa.String(length=45), nullable=False),
        sa.Column("hostname", sa.String(length=253), nullable=True),
        sa.Column("facility", sa.Integer(), nullable=False),
        sa.Column("severity", sa.Integer(), nullable=False),
        sa.Column("program", sa.String(length=100), nullable=True),
        sa.Column("message", sa.String(length=4096), nullable=False),
        sa.Column("raw_hash", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_syslog_events_target_at", "syslog_events", ["target_id", "received_at"], unique=False
    )
    op.create_index(
        "ix_syslog_events_severity_at", "syslog_events", ["severity", "received_at"], unique=False
    )
    op.create_index(
        "ix_syslog_events_source_at", "syslog_events", ["source_ip", "received_at"], unique=False
    )

    op.create_table(
        "observability_pattern_rules",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_kind", sa.String(length=8), nullable=False),
        sa.Column("pattern", sa.String(length=512), nullable=False),
        sa.Column("severity", sa.String(length=8), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_kind IN ('trap','syslog')", name="source_kind"),
        sa.CheckConstraint("severity IN ('warning','critical')", name="severity"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_observability_pattern_rules_name"),
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM alert_rules WHERE metric = 'pattern_match'"
    )
    op.drop_constraint(
        "metric",
        "alert_rules",
        type_="check",
    )
    op.create_check_constraint(
        "metric",
        "alert_rules",
        "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us',"
        "'flap_count_1h','service_check_failure')",
    )
    op.drop_table("observability_pattern_rules")
    op.drop_index("ix_syslog_events_source_at", table_name="syslog_events")
    op.drop_index("ix_syslog_events_severity_at", table_name="syslog_events")
    op.drop_index("ix_syslog_events_target_at", table_name="syslog_events")
    op.drop_table("syslog_events")
    op.drop_index("ix_snmp_traps_source_at", table_name="snmp_traps")
    op.drop_index("ix_snmp_traps_target_at", table_name="snmp_traps")
    op.drop_table("snmp_traps")
    op.drop_index("ix_snmp_samples_target_at", table_name="snmp_samples")
    op.drop_table("snmp_samples")
    op.drop_index("ix_snmp_profiles_due", table_name="snmp_profiles")
    op.drop_table("snmp_profiles")
