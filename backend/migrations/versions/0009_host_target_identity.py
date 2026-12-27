"""Link Console hosts to their canonical targets.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_hosts_address", "hosts", type_="unique")
    op.add_column("targets", sa.Column("legacy_host_id", sa.BigInteger(), nullable=True))
    op.add_column("targets", sa.Column("notes", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_targets_legacy_host_id_hosts",
        "targets",
        "hosts",
        ["legacy_host_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "uq_targets_legacy_host_id",
        "targets",
        ["legacy_host_id"],
        unique=True,
        postgresql_where=sa.text("legacy_host_id IS NOT NULL"),
    )
    op.create_index(
        "uq_targets_legacy_address",
        "targets",
        ["host_or_ip"],
        unique=True,
        postgresql_where=sa.text("legacy_host_id IS NOT NULL"),
    )

    # Preserve an existing target's identity only when it is the same ICMP endpoint.
    op.execute(
        """
        UPDATE targets AS t
        SET legacy_host_id = h.id
        FROM hosts AS h
        WHERE t.legacy_host_id IS NULL
          AND t.id = h.id
          AND t.host_or_ip = h.address
          AND t.protocol = 'icmp'
        """
    )
    op.execute(
        """
        SELECT setval(
            pg_get_serial_sequence('targets', 'id'),
            GREATEST(COALESCE((SELECT max(id) FROM targets), 0), 1),
            (SELECT count(*) > 0 FROM targets)
        )
        """
    )
    op.execute(
        """
        UPDATE targets AS t
        SET legacy_host_id = h.id
        FROM hosts AS h
        WHERE t.legacy_host_id IS NULL
          AND t.protocol = 'icmp'
          AND t.host_or_ip = h.address
          AND NOT EXISTS (
              SELECT 1 FROM targets AS linked
              WHERE linked.legacy_host_id = h.id
          )
        """
    )
    op.execute(
        """
        INSERT INTO targets
            (name, host_or_ip, site, notes, protocol, port, interval_ms, timeout_ms,
             payload_bytes, df_flag, dscp, dns_check_enabled, enabled, created_at,
             updated_at, legacy_host_id)
        SELECT h.name, h.address, h.group_name, h.notes, 'icmp', NULL, 5000, 1000,
               56, false, 0, false, h.enabled, h.created_at, h.updated_at, h.id
        FROM hosts AS h
        WHERE NOT EXISTS (
            SELECT 1 FROM targets AS linked WHERE linked.legacy_host_id = h.id
        )
        """
    )


def downgrade() -> None:
    op.drop_index("uq_targets_legacy_address", table_name="targets")
    op.drop_index("uq_targets_legacy_host_id", table_name="targets")
    op.drop_constraint("fk_targets_legacy_host_id_hosts", "targets", type_="foreignkey")
    op.drop_column("targets", "notes")
    op.drop_column("targets", "legacy_host_id")
    op.create_unique_constraint("uq_hosts_address", "hosts", ["address"])
