"""Link diagnostic jobs to their trigger and incident.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "diagnostic_jobs",
        sa.Column(
            "triggered_by",
            sa.String(length=16),
            server_default="manual",
            nullable=False,
        ),
    )
    op.add_column(
        "diagnostic_jobs",
        sa.Column(
            "incident_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_diagnostic_jobs_target_auto",
        "diagnostic_jobs",
        ["target_id", "created_at"],
        postgresql_where=sa.text("triggered_by = 'auto_rule'"),
    )


def downgrade() -> None:
    op.drop_index("ix_diagnostic_jobs_target_auto", table_name="diagnostic_jobs")
    op.drop_column("diagnostic_jobs", "incident_id")
    op.drop_column("diagnostic_jobs", "triggered_by")
