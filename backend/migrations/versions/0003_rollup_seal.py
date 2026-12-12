"""Mark sealed hourly rollups.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12

A sealed hour is never rewritten. The marker lives on the rollup row so a restart can tell which
hours are final without scanning raw history.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "probe_rollups_1h",
        sa.Column("sealed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("probe_rollups_1h", "sealed_at")
