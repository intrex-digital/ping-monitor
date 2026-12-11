"""Create the initial schema.

Revision ID: 0001
Revises:
Create Date: 2026-12-11

"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Days of ping_results partitions created up front. TASK-015 adds the job that keeps this window
# rolling forward, so a fresh database is usable immediately without it.
DAYS_BEHIND = 1
DAYS_AHEAD = 7

PARTITION_FUNCTION = """
CREATE OR REPLACE FUNCTION create_ping_results_partition(target_day date)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    partition_name text;
BEGIN
    IF target_day IS NULL THEN
        RAISE EXCEPTION 'target_day is required';
    END IF;

    partition_name := 'ping_results_' || to_char(target_day, 'YYYYMMDD');

    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS %I PARTITION OF ping_results '
        'FOR VALUES FROM (%L) TO (%L)',
        partition_name,
        (target_day::timestamp AT TIME ZONE 'UTC'),
        ((target_day + 1)::timestamp AT TIME ZONE 'UTC')
    );
END;
$$;
"""


def create_partition(day: date) -> None:
    """Create the partition that holds `day`, using the reusable function.

    Partitions are UTC days because RULES.md stores every time in UTC, so a partition boundary never
    depends on the server's local time zone.
    """
    op.execute(sa.text("SELECT create_ping_results_partition(:day)").bindparams(day=day))


def upgrade() -> None:
    op.create_table(
        "hosts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=253), nullable=False),
        sa.Column("group_name", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hosts")),
        sa.UniqueConstraint("address", name=op.f("uq_hosts_address")),
    )
    op.create_index("ix_hosts_enabled_name", "hosts", ["enabled", "name"])

    op.create_table(
        "ping_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("host_id", sa.BigInteger(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("rtt_ms", sa.Float(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", "sent_at", name=op.f("pk_ping_results")),
        sa.ForeignKeyConstraint(
            ["host_id"],
            ["hosts.id"],
            name=op.f("fk_ping_results_host_id_hosts"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "outcome IN ('reply', 'timeout', 'error')",
            name=op.f("ck_ping_results_outcome_valid"),
        ),
        postgresql_partition_by="RANGE (sent_at)",
    )
    op.create_index("ix_ping_results_host_id_sent_at", "ping_results", ["host_id", "sent_at"])

    op.create_table(
        "ping_hourly",
        sa.Column("host_id", sa.BigInteger(), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent", sa.Integer(), nullable=False),
        sa.Column("received", sa.Integer(), nullable=False),
        sa.Column("min_rtt_ms", sa.Float(), nullable=True),
        sa.Column("sum_rtt_ms", sa.Float(), nullable=True),
        sa.Column("max_rtt_ms", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("host_id", "bucket_start", name=op.f("pk_ping_hourly")),
        sa.ForeignKeyConstraint(
            ["host_id"],
            ["hosts.id"],
            name=op.f("fk_ping_hourly_host_id_hosts"),
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "status_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("host_id", sa.BigInteger(), nullable=False),
        sa.Column("down_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("up_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_events")),
        sa.ForeignKeyConstraint(
            ["host_id"],
            ["hosts.id"],
            name=op.f("fk_status_events_host_id_hosts"),
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_status_events_host_id_down_at", "status_events", ["host_id", "down_at"])

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
    )

    op.create_table(
        "sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])

    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_settings")),
    )

    op.execute(PARTITION_FUNCTION)

    today = date.today()
    for offset in range(-DAYS_BEHIND, DAYS_AHEAD + 1):
        create_partition(today + timedelta(days=offset))


def downgrade() -> None:
    op.drop_table("settings")
    op.drop_index("ix_sessions_expires_at", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("users")
    op.drop_index("ix_status_events_host_id_down_at", table_name="status_events")
    op.drop_table("status_events")
    op.drop_table("ping_hourly")
    op.drop_index("ix_ping_results_host_id_sent_at", table_name="ping_results")
    # Dropping the partitioned table drops every partition with it.
    op.drop_table("ping_results")
    op.drop_index("ix_hosts_enabled_name", table_name="hosts")
    op.drop_table("hosts")
    op.execute("DROP FUNCTION IF EXISTS create_ping_results_partition(date)")
