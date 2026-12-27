"""Add canonical group/site scope and SLA report scheduling.

Revision ID: 0011
Revises: 0010
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sites",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("parent_site_id", sa.BigInteger(), nullable=True),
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
        sa.CheckConstraint("parent_site_id IS NULL OR parent_site_id <> id", name="parent"),
        sa.ForeignKeyConstraint(["parent_site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_sites_name"),
    )
    op.create_index("ix_sites_parent", "sites", ["parent_site_id"], unique=False)

    op.create_table(
        "device_groups",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("parent_group_id", sa.BigInteger(), nullable=True),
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
        sa.CheckConstraint("parent_group_id IS NULL OR parent_group_id <> id", name="parent"),
        sa.ForeignKeyConstraint(["parent_group_id"], ["device_groups.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_device_groups_name"),
    )
    op.create_index("ix_device_groups_parent", "device_groups", ["parent_group_id"], unique=False)

    op.create_table(
        "target_group_memberships",
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["device_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("target_id", "group_id"),
    )
    op.create_index(
        "ix_target_group_memberships_group",
        "target_group_memberships",
        ["group_id", "target_id"],
        unique=False,
    )

    op.add_column("targets", sa.Column("site_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(None, "targets", "sites", ["site_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_targets_site_id", "targets", ["site_id"], unique=False)
    op.execute(
        """
        INSERT INTO sites (name)
        SELECT DISTINCT trim(site)
        FROM targets
        WHERE site IS NOT NULL AND trim(site) <> ''
        ON CONFLICT (name) DO NOTHING
        """
    )
    op.execute(
        """
        UPDATE targets AS target
        SET site_id = site.id
        FROM sites AS site
        WHERE target.site_id IS NULL
          AND target.site IS NOT NULL
          AND trim(target.site) = site.name
        """
    )

    op.add_column("alert_rules", sa.Column("group_id", sa.BigInteger(), nullable=True))
    op.add_column("alert_rules", sa.Column("site_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        None, "alert_rules", "device_groups", ["group_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_foreign_key(None, "alert_rules", "sites", ["site_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint("scope", "alert_rules", "group_id IS NULL OR site_id IS NULL")

    op.add_column("maintenance_windows", sa.Column("site_id", sa.BigInteger(), nullable=True))
    op.add_column("maintenance_windows", sa.Column("group_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        None, "maintenance_windows", "sites", ["site_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_foreign_key(
        None, "maintenance_windows", "device_groups", ["group_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index(
        "ix_maintenance_windows_site_starts",
        "maintenance_windows",
        ["site_id", "starts_at"],
        unique=False,
    )
    op.create_index(
        "ix_maintenance_windows_group_starts",
        "maintenance_windows",
        ["group_id", "starts_at"],
        unique=False,
    )
    op.execute(
        """
        UPDATE maintenance_windows AS maintenance_window
        SET site_id = site.id
        FROM sites AS site
        WHERE maintenance_window.site IS NOT NULL
          AND trim(maintenance_window.site) = site.name
        """
    )

    op.create_table(
        "report_schedules",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("cadence", sa.String(length=12), nullable=False),
        sa.Column("period", sa.String(length=16), nullable=False),
        sa.Column("scope_type", sa.String(length=12), nullable=False),
        sa.Column("scope_id", sa.BigInteger(), nullable=True),
        sa.Column("sla_target_pct", sa.Float(), nullable=False),
        sa.Column("channels_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("delivery_time", sa.Time(timezone=False), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=True),
        sa.Column("day_of_month", sa.Integer(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("cadence IN ('daily','weekly','monthly')", name="cadence"),
        sa.CheckConstraint(
            "period IN ('24h','7d','30d','90d','365d','calendar_month')",
            name="period",
        ),
        sa.CheckConstraint("scope_type IN ('all','target','group','site')", name="scope_type"),
        sa.CheckConstraint(
            "(scope_type = 'all' AND scope_id IS NULL) OR "
            "(scope_type <> 'all' AND scope_id IS NOT NULL)",
            name="scope_id",
        ),
        sa.CheckConstraint("weekday IS NULL OR weekday BETWEEN 0 AND 6", name="weekday"),
        sa.CheckConstraint(
            "day_of_month IS NULL OR day_of_month BETWEEN 1 AND 28",
            name="day_of_month",
        ),
        sa.CheckConstraint("sla_target_pct > 0 AND sla_target_pct <= 100", name="sla_target"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_report_schedules_due",
        "report_schedules",
        ["enabled", "next_run_at"],
        unique=False,
    )

    op.add_column(
        "notification_outbox",
        sa.Column("report_schedule_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        None,
        "notification_outbox",
        "report_schedules",
        ["report_schedule_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.alter_column(
        "notification_outbox", "incident_id", existing_type=sa.BigInteger(), nullable=True
    )
    op.create_check_constraint(
        "owner",
        "notification_outbox",
        "incident_id IS NOT NULL OR report_schedule_id IS NOT NULL",
    )


def downgrade() -> None:
    op.execute("DELETE FROM notification_outbox WHERE report_schedule_id IS NOT NULL")
    op.drop_constraint(
        "owner",
        "notification_outbox",
        type_="check",
    )
    op.alter_column(
        "notification_outbox", "incident_id", existing_type=sa.BigInteger(), nullable=False
    )
    op.drop_constraint(
        "fk_notification_outbox_report_schedule_id_report_schedules",
        "notification_outbox",
        type_="foreignkey",
    )
    op.drop_column("notification_outbox", "report_schedule_id")
    op.drop_index("ix_report_schedules_due", table_name="report_schedules")
    op.drop_table("report_schedules")

    op.drop_index("ix_maintenance_windows_group_starts", table_name="maintenance_windows")
    op.drop_index("ix_maintenance_windows_site_starts", table_name="maintenance_windows")
    op.drop_constraint(
        "fk_maintenance_windows_group_id_device_groups",
        "maintenance_windows",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_maintenance_windows_site_id_sites",
        "maintenance_windows",
        type_="foreignkey",
    )
    op.drop_column("maintenance_windows", "group_id")
    op.drop_column("maintenance_windows", "site_id")

    op.drop_constraint(
        "scope",
        "alert_rules",
        type_="check",
    )
    op.drop_constraint("fk_alert_rules_site_id_sites", "alert_rules", type_="foreignkey")
    op.drop_constraint("fk_alert_rules_group_id_device_groups", "alert_rules", type_="foreignkey")
    op.drop_column("alert_rules", "site_id")
    op.drop_column("alert_rules", "group_id")

    op.drop_index("ix_targets_site_id", table_name="targets")
    op.drop_constraint("fk_targets_site_id_sites", "targets", type_="foreignkey")
    op.drop_column("targets", "site_id")

    op.drop_index("ix_target_group_memberships_group", table_name="target_group_memberships")
    op.drop_table("target_group_memberships")
    op.drop_index("ix_device_groups_parent", table_name="device_groups")
    op.drop_table("device_groups")
    op.drop_index("ix_sites_parent", table_name="sites")
    op.drop_table("sites")
