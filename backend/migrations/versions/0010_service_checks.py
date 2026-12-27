"""Add application-layer service checks and result history.

Revision ID: 0010
Revises: 0009
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "service_checks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), server_default="300", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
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
            "kind IN ('http','dns','smtp','tls','domain')",
            name="kind",
        ),
        sa.CheckConstraint(
            "interval_seconds BETWEEN 30 AND 86400",
            name="interval",
        ),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_service_checks_due", "service_checks", ["enabled", "next_run_at"], unique=False
    )
    op.create_index(
        "ix_service_checks_target", "service_checks", ["target_id", "id"], unique=False
    )
    op.create_table(
        "service_check_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("check_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("details_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_detail", sa.String(length=1000), nullable=True),
        sa.CheckConstraint("duration_ms >= 0", name="duration"),
        sa.ForeignKeyConstraint(["check_id"], ["service_checks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_service_check_results_check_at",
        "service_check_results",
        ["check_id", "checked_at"],
        unique=False,
    )
    op.create_index(
        "ix_service_check_results_checked_at",
        "service_check_results",
        ["checked_at"],
        unique=False,
    )
    op.create_index(
        "ix_service_check_results_target_at",
        "service_check_results",
        ["target_id", "checked_at"],
        unique=False,
    )
    op.create_table(
        "service_check_rollups",
        sa.Column("check_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("ok_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("total_duration_ms", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("max_duration_ms", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("sent_count >= 0", name="sent"),
        sa.CheckConstraint(
            "ok_count >= 0 AND ok_count <= sent_count",
            name="ok",
        ),
        sa.CheckConstraint(
            "total_duration_ms >= 0 AND max_duration_ms >= 0",
            name="duration",
        ),
        sa.ForeignKeyConstraint(["check_id"], ["service_checks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("check_id", "bucket_start"),
    )
    op.create_index(
        "ix_service_check_rollups_bucket_start",
        "service_check_rollups",
        ["bucket_start"],
        unique=False,
    )
    op.create_index(
        "ix_service_check_rollups_target_bucket",
        "service_check_rollups",
        ["target_id", "bucket_start"],
        unique=False,
    )
    op.drop_constraint("ck_alert_rules_metric", "alert_rules", type_="check")
    op.create_check_constraint(
        "ck_alert_rules_metric",
        "alert_rules",
        "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us',"
        "'flap_count_1h','service_check_failure')",
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM notification_outbox
        WHERE incident_id IN (
            SELECT incident.id FROM alert_incidents AS incident
            JOIN alert_rules AS rule ON rule.id = incident.rule_id
            WHERE rule.metric = 'service_check_failure'
        )
        """
    )
    op.execute(
        """
        DELETE FROM alert_incidents
        WHERE rule_id IN (
            SELECT id FROM alert_rules WHERE metric = 'service_check_failure'
        )
        """
    )
    op.execute("DELETE FROM alert_rules WHERE metric = 'service_check_failure'")
    op.drop_index(
        "ix_service_check_rollups_target_bucket", table_name="service_check_rollups"
    )
    op.drop_index(
        "ix_service_check_rollups_bucket_start", table_name="service_check_rollups"
    )
    op.drop_table("service_check_rollups")
    op.drop_constraint("ck_alert_rules_metric", "alert_rules", type_="check")
    op.create_check_constraint(
        "ck_alert_rules_metric",
        "alert_rules",
        "metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us','jitter_us','flap_count_1h')",
    )
    op.drop_index("ix_service_check_results_target_at", table_name="service_check_results")
    op.drop_index("ix_service_check_results_check_at", table_name="service_check_results")
    op.drop_index("ix_service_check_results_checked_at", table_name="service_check_results")
    op.drop_table("service_check_results")
    op.drop_index("ix_service_checks_target", table_name="service_checks")
    op.drop_index("ix_service_checks_due", table_name="service_checks")
    op.drop_table("service_checks")
