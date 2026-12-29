"""Allow each device group to belong to one site.

Revision ID: 0022
Revises: 0021
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("device_groups", sa.Column("site_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_device_groups_site_id_sites",
        "device_groups",
        "sites",
        ["site_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_device_groups_site_id", "device_groups", ["site_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_device_groups_site_id", table_name="device_groups")
    op.drop_constraint("fk_device_groups_site_id_sites", "device_groups", type_="foreignkey")
    op.drop_column("device_groups", "site_id")
