"""Canonical incident lifecycle and notification outbox.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("alert_incidents", sa.Column("dedup_key", sa.String(length=200)))
    op.add_column("alert_incidents", sa.Column("group_key", sa.String(length=200)))
    op.add_column(
        "alert_incidents",
        sa.Column("parent_incident_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_alert_incidents_parent",
        "alert_incidents",
        "alert_incidents",
        ["parent_incident_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "alert_incidents", sa.Column("acknowledged_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "alert_incidents", sa.Column("acknowledged_by", sa.String(length=100))
    )
    op.add_column(
        "alert_incidents", sa.Column("last_seen_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "alert_incidents",
        sa.Column(
            "escalation_tier", sa.SmallInteger(), server_default="0", nullable=False
        ),
    )
    op.add_column(
        "alert_incidents",
        sa.Column("next_escalation_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "alert_incidents",
        sa.Column(
            "notification_state",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
    )
    op.add_column(
        "alert_incidents",
        sa.Column("recovery_summary", postgresql.JSONB(astext_type=sa.Text())),
    )

    op.execute(
        "UPDATE alert_incidents SET "
        "dedup_key = rule_id::text || ':' || target_id::text || ':' || worker_id::text, "
        "last_seen_at = COALESCE(opened_at, now())"
    )
    op.alter_column("alert_incidents", "dedup_key", nullable=False)
    op.alter_column("alert_incidents", "last_seen_at", nullable=False)

    op.drop_index("uq_alert_incidents_open", table_name="alert_incidents")
    op.create_index(
        "uq_alert_incidents_open",
        "alert_incidents",
        ["dedup_key"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.create_index(
        "ix_alert_incidents_group", "alert_incidents", ["group_key", "opened_at"]
    )

    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "incident_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("urgency", sa.String(length=12), nullable=False),
        sa.Column(
            "status", sa.String(length=12), server_default="pending", nullable=False
        ),
        sa.Column("dedup_key", sa.String(length=200), nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("error_detail", sa.Text()),
        sa.CheckConstraint(
            "status IN ('pending','sent','failed','suppressed')", name="status"
        ),
        sa.CheckConstraint(
            "urgency IN ('critical','warning','info','recovery')", name="urgency"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedup_key", name="uq_notification_outbox_dedup"),
    )
    op.create_index(
        "ix_notification_outbox_status_created",
        "notification_outbox",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notification_outbox_status_created", table_name="notification_outbox"
    )
    op.drop_table("notification_outbox")
    op.drop_index("ix_alert_incidents_group", table_name="alert_incidents")
    op.drop_index("uq_alert_incidents_open", table_name="alert_incidents")
    op.create_index(
        "uq_alert_incidents_open",
        "alert_incidents",
        ["rule_id", "target_id", "worker_id"],
        unique=True,
        postgresql_where=sa.text("state = 'firing'"),
    )
    op.drop_column("alert_incidents", "recovery_summary")
    op.drop_column("alert_incidents", "notification_state")
    op.drop_column("alert_incidents", "next_escalation_at")
    op.drop_column("alert_incidents", "escalation_tier")
    op.drop_column("alert_incidents", "last_seen_at")
    op.drop_column("alert_incidents", "acknowledged_by")
    op.drop_column("alert_incidents", "acknowledged_at")
    op.drop_constraint(
        "fk_alert_incidents_parent", "alert_incidents", type_="foreignkey"
    )
    op.drop_column("alert_incidents", "parent_incident_id")
    op.drop_column("alert_incidents", "group_key")
    op.drop_column("alert_incidents", "dedup_key")
