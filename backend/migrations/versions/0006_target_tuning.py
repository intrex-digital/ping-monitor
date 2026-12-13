"""Add per-target diagnostic profile and alert overrides.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "targets",
        sa.Column(
            "auto_trace_profile",
            sa.String(length=8),
            server_default="default",
            nullable=False,
        ),
    )
    op.add_column(
        "targets",
        sa.Column(
            "alert_overrides_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_targets_auto_trace_profile",
        "targets",
        "auto_trace_profile IN ('default','clean','noisy')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_targets_auto_trace_profile", "targets", type_="check")
    op.drop_column("targets", "alert_overrides_json")
    op.drop_column("targets", "auto_trace_profile")
