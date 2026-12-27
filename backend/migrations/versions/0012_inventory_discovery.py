"""Add IPAM reservations and bounded subnet discovery history.

Revision ID: 0012
Revises: 0011
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ip_reservations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("subnet", sa.String(length=43), nullable=False),
        sa.Column("address", sa.String(length=45), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("mac", sa.String(length=17), nullable=True),
        sa.Column("owner", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("site_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.CheckConstraint("kind IN ('reserved','allocated','dhcp')", name="kind"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subnet", "address", name="uq_ip_reservations_subnet_address"),
    )
    op.create_index(
        "ix_ip_reservations_subnet", "ip_reservations", ["subnet"], unique=False
    )

    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("subnet", sa.String(length=43), nullable=False),
        sa.Column("method", sa.String(length=8), nullable=False),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_addresses", sa.Integer(), nullable=False),
        sa.Column("responsive_addresses", sa.Integer(), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('queued','running','complete','failed')", name="status"),
        sa.CheckConstraint("method IN ('icmp','tcp')", name="method"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_discovery_runs_started", "discovery_runs", ["started_at"], unique=False
    )

    op.create_table(
        "discovery_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("address", sa.String(length=45), nullable=False),
        sa.Column("hostname", sa.String(length=253), nullable=True),
        sa.Column("mac", sa.String(length=17), nullable=True),
        sa.Column("vendor", sa.String(length=100), nullable=True),
        sa.Column("responsive", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("change_type", sa.String(length=12), nullable=False),
        sa.Column(
            "details_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.CheckConstraint(
            "change_type IN ('new','changed','unchanged','missing')",
            name="change_type",
        ),
        sa.ForeignKeyConstraint(["run_id"], ["discovery_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "address", name="uq_discovery_results_run_address"),
    )
    op.create_index(
        "ix_discovery_results_run",
        "discovery_results",
        ["run_id", "address"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_discovery_results_run", table_name="discovery_results")
    op.drop_table("discovery_results")
    op.drop_index("ix_discovery_runs_started", table_name="discovery_runs")
    op.drop_table("discovery_runs")
    op.drop_index("ix_ip_reservations_subnet", table_name="ip_reservations")
    op.drop_table("ip_reservations")
