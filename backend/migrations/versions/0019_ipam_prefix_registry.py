"""Managed IP prefixes, richer address records, and IANA reference data.

Revision ID: 0019
Revises: 0018
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ipam_prefixes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("cidr", sa.String(length=43), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("source", sa.String(length=16), server_default="internal", nullable=False),
        sa.Column("source_reference", sa.String(length=512), nullable=True),
        sa.Column("allocation_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column("site_id", sa.BigInteger(), nullable=True),
        sa.Column("vrf", sa.String(length=100), server_default="default", nullable=False),
        sa.Column("vlan", sa.String(length=64), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "tags", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active','reserved','quarantine')",
            name=op.f("ck_ipam_prefixes_status"),
        ),
        sa.CheckConstraint(
            "source IN ('iana','rir','isp','internal','other')",
            name=op.f("ck_ipam_prefixes_source"),
        ),
        sa.ForeignKeyConstraint(["parent_id"], ["ipam_prefixes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_prefixes")),
        sa.UniqueConstraint("cidr", "vrf", name=op.f("uq_ipam_prefixes_cidr_vrf")),
    )
    op.create_index("ix_ipam_prefixes_parent", "ipam_prefixes", ["parent_id"], unique=False)
    op.create_index("ix_ipam_prefixes_site", "ipam_prefixes", ["site_id"], unique=False)

    op.add_column(
        "ip_reservations",
        sa.Column("prefix_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "ip_reservations",
        sa.Column("vrf", sa.String(length=100), server_default="default", nullable=False),
    )
    op.drop_constraint(
        "uq_ip_reservations_subnet_address",
        "ip_reservations",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_ip_reservations_subnet_address_vrf",
        "ip_reservations",
        ["subnet", "address", "vrf"],
    )
    op.create_unique_constraint(
        "uq_ip_reservations_prefix_address",
        "ip_reservations",
        ["prefix_id", "address"],
    )
    op.create_foreign_key(
        "fk_ip_reservations_prefix_id_ipam_prefixes",
        "ip_reservations",
        "ipam_prefixes",
        ["prefix_id"],
        ["id"],
        ondelete="SET NULL",
    )
    for column, length in (
        ("dns_name", 253),
        ("usage", 200),
        ("device_type", 100),
        ("interface_name", 100),
        ("department", 100),
        ("location", 200),
        ("vlan", 64),
        ("ticket_reference", 200),
    ):
        op.add_column(
            "ip_reservations",
            sa.Column(column, sa.String(length=length), nullable=True),
        )
    op.add_column(
        "ip_reservations",
        sa.Column(
            "custom_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_ip_reservations_prefix_address",
        "ip_reservations",
        ["prefix_id", "address"],
        unique=False,
    )

    op.create_table(
        "iana_special_prefixes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("prefix", sa.String(length=43), nullable=False),
        sa.Column("family", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=253), nullable=False),
        sa.Column("rfc", sa.String(length=512), nullable=True),
        sa.Column("allocation_date", sa.String(length=32), nullable=True),
        sa.Column("termination_date", sa.String(length=32), nullable=True),
        sa.Column("source_allowed", sa.Boolean(), nullable=True),
        sa.Column("destination_allowed", sa.Boolean(), nullable=True),
        sa.Column("forwardable", sa.Boolean(), nullable=True),
        sa.Column("globally_reachable", sa.Boolean(), nullable=True),
        sa.Column("reserved_by_protocol", sa.Boolean(), nullable=True),
        sa.Column("source_url", sa.String(length=512), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("family IN (4,6)", name=op.f("ck_iana_special_prefixes_family")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_iana_special_prefixes")),
        sa.UniqueConstraint("prefix", name=op.f("uq_iana_special_prefixes_prefix")),
    )
    op.create_index(
        "ix_iana_special_prefixes_family",
        "iana_special_prefixes",
        ["family"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_iana_special_prefixes_family", table_name="iana_special_prefixes")
    op.drop_table("iana_special_prefixes")
    op.drop_index("ix_ip_reservations_prefix_address", table_name="ip_reservations")
    op.drop_column("ip_reservations", "custom_fields")
    for column in (
        "ticket_reference",
        "vlan",
        "location",
        "department",
        "interface_name",
        "device_type",
        "usage",
        "dns_name",
    ):
        op.drop_column("ip_reservations", column)
    op.drop_constraint(
        "fk_ip_reservations_prefix_id_ipam_prefixes",
        "ip_reservations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_ip_reservations_prefix_address",
        "ip_reservations",
        type_="unique",
    )
    op.drop_constraint(
        "uq_ip_reservations_subnet_address_vrf",
        "ip_reservations",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_ip_reservations_subnet_address",
        "ip_reservations",
        ["subnet", "address"],
    )
    op.drop_column("ip_reservations", "vrf")
    op.drop_column("ip_reservations", "prefix_id")
    op.drop_index("ix_ipam_prefixes_site", table_name="ipam_prefixes")
    op.drop_index("ix_ipam_prefixes_parent", table_name="ipam_prefixes")
    op.drop_table("ipam_prefixes")
