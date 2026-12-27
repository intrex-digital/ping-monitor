"""Add remote probe enrollment/assignments and topology graph state.

Revision ID: 0015
Revises: 0014
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("probe_workers", sa.Column("remote_token_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "probe_workers",
        sa.Column("transport", sa.String(length=16), server_default="local", nullable=False),
    )
    op.add_column(
        "probe_workers",
        sa.Column("stale_after_seconds", sa.Integer(), server_default="300", nullable=False),
    )
    op.create_check_constraint(
        "transport",
        "probe_workers",
        "transport IN ('local','remote')",
    )

    op.create_table(
        "remote_probe_assignments",
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["worker_id"], ["probe_workers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("worker_id", "target_id"),
    )
    op.create_index(
        "ix_remote_probe_assignments_target",
        "remote_probe_assignments",
        ["target_id"],
        unique=False,
    )

    op.create_table(
        "topology_nodes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("layout_x", sa.Float(), nullable=False),
        sa.Column("layout_y", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", name="uq_topology_nodes_target"),
    )
    op.create_index(
        "ix_topology_nodes_layout",
        "topology_nodes",
        ["layout_x", "layout_y"],
        unique=False,
    )

    op.create_table(
        "topology_edges",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_target_id", sa.BigInteger(), nullable=False),
        sa.Column("target_target_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_target_id <> target_target_id",
            name="distinct",
        ),
        sa.ForeignKeyConstraint(
            ["source_target_id"], ["targets.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["target_target_id"], ["targets.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_target_id",
            "target_target_id",
            "kind",
            name="uq_topology_edges",
        ),
    )
    op.create_index(
        "ix_topology_edges_target",
        "topology_edges",
        ["target_target_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_topology_edges_target", table_name="topology_edges")
    op.drop_table("topology_edges")
    op.drop_index("ix_topology_nodes_layout", table_name="topology_nodes")
    op.drop_table("topology_nodes")
    op.drop_index(
        "ix_remote_probe_assignments_target",
        table_name="remote_probe_assignments",
    )
    op.drop_table("remote_probe_assignments")
    op.drop_constraint("transport", "probe_workers", type_="check")
    op.drop_column("probe_workers", "stale_after_seconds")
    op.drop_column("probe_workers", "transport")
    op.drop_column("probe_workers", "remote_token_hash")
