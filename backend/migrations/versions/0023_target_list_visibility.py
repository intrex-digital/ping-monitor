"""Keep Console-linked targets out of the Targets page until explicitly added.

Revision ID: 0023
Revises: 0022
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "targets",
        sa.Column("show_in_target_list", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.execute("UPDATE targets SET show_in_target_list = false WHERE legacy_host_id IS NOT NULL")


def downgrade() -> None:
    op.drop_column("targets", "show_in_target_list")
