"""Durable alert delivery channels, retries and quiet hours.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_notification_outbox_status"), "notification_outbox", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_notification_outbox_status"),
        "notification_outbox",
        "status IN ('pending','sending','sent','failed','suppressed')",
    )
    op.add_column(
        "notification_outbox",
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "notification_outbox", sa.Column("next_attempt_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "notification_outbox", sa.Column("lease_expires_at", sa.DateTime(timezone=True))
    )

    op.create_table(
        "alert_channels",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("route", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=24), nullable=False),
        sa.Column("encrypted_config", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("quiet_start", sa.Time()),
        sa.Column("quiet_end", sa.Time()),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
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
            "route IN ('email','chat','page','recovery')", name="ck_alert_channels_route"
        ),
        sa.CheckConstraint(
            "provider IN ('smtp','telegram','teams','slack','webhook','sms_webhook')",
            name="ck_alert_channels_provider",
        ),
        sa.CheckConstraint(
            "(quiet_start IS NULL AND quiet_end IS NULL) OR "
            "(quiet_start IS NOT NULL AND quiet_end IS NOT NULL)",
            name="ck_alert_channels_quiet_hours",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("route", name="uq_alert_channels_route"),
    )


def downgrade() -> None:
    op.drop_table("alert_channels")
    op.drop_column("notification_outbox", "lease_expires_at")
    op.drop_column("notification_outbox", "next_attempt_at")
    op.drop_column("notification_outbox", "attempt_count")
    op.drop_constraint(
        op.f("ck_notification_outbox_status"), "notification_outbox", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_notification_outbox_status"),
        "notification_outbox",
        "status IN ('pending','sent','failed','suppressed')",
    )
