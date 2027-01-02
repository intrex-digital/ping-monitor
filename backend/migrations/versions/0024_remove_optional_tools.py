"""Remove optional tools and enterprise directory.

Revision ID: 0024
Revises: 0023
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("agent_samples")
    op.drop_table("config_snapshots")
    op.drop_table("server_agents")
    op.drop_table("config_backup_profiles")
    op.drop_table("snmp_samples")
    op.drop_table("snmp_traps")
    op.drop_table("syslog_events")
    op.drop_table("observability_pattern_rules")
    op.drop_table("snmp_profiles")
    op.drop_table("discovery_results")
    op.drop_table("discovery_runs")
    op.drop_table("api_tokens")
    op.drop_table("backup_records")
    op.drop_table("directory_config")
    op.drop_column("users", "directory_subject")
    op.execute(
        sa.text(
            """
            DELETE FROM settings
            WHERE key IN (
                'public_status_enabled',
                'public_profile_firewall_explicit',
                'backup_enabled',
                'backup_interval_hours',
                'backup_retention_count',
                'log_max_bytes',
                'log_backup_count'
            )
            """
        )
    )


def downgrade() -> None:
    raise NotImplementedError("removed optional-tool tables cannot be restored by downgrade")
