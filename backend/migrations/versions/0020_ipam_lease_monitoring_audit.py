"""Track customer lease terms and durable IPAM change history.

Revision ID: 0020
Revises: 0019
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ipam_prefixes",
        sa.Column("customer_name", sa.String(length=200), nullable=True),
    )
    op.create_index(
        "ix_ipam_prefixes_expiry",
        "ipam_prefixes",
        ["expiry_date"],
        unique=False,
    )
    op.add_column(
        "ip_reservations",
        sa.Column("customer_name", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "ip_reservations",
        sa.Column("allocation_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "ip_reservations",
        sa.Column("expiry_date", sa.Date(), nullable=True),
    )
    op.create_index(
        "ix_ip_reservations_expiry",
        "ip_reservations",
        ["expiry_date"],
        unique=False,
    )
    op.create_table(
        "ipam_audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("object_type", sa.String(length=16), nullable=False),
        sa.Column("object_id", sa.BigInteger(), nullable=True),
        sa.Column("prefix_id", sa.BigInteger(), nullable=True),
        sa.Column("cidr", sa.String(length=43), nullable=True),
        sa.Column("address", sa.String(length=45), nullable=True),
        sa.Column("actor", sa.String(length=100), nullable=False),
        sa.Column(
            "before_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "after_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "detail_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_audit_events")),
    )
    op.create_index(
        "ix_ipam_audit_events_created",
        "ipam_audit_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ipam_audit_events_prefix_created",
        "ipam_audit_events",
        ["prefix_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ipam_audit_events_prefix_created", table_name="ipam_audit_events")
    op.drop_index("ix_ipam_audit_events_created", table_name="ipam_audit_events")
    op.drop_table("ipam_audit_events")
    op.drop_index("ix_ip_reservations_expiry", table_name="ip_reservations")
    op.drop_column("ip_reservations", "expiry_date")
    op.drop_column("ip_reservations", "allocation_date")
    op.drop_column("ip_reservations", "customer_name")
    op.drop_index("ix_ipam_prefixes_expiry", table_name="ipam_prefixes")
    op.drop_column("ipam_prefixes", "customer_name")
