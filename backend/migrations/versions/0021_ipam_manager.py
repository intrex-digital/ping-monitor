"""ISP IPAM provenance, customers, assignments, history and integrity.

Revision ID: 0021
Revises: 0020
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ip_reservations",
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_constraint(
        "uq_ip_reservations_subnet_address_vrf",
        "ip_reservations",
        type_="unique",
    )
    op.drop_constraint(
        "uq_ip_reservations_prefix_address",
        "ip_reservations",
        type_="unique",
    )
    op.create_index(
        "uq_ip_reservations_subnet_address_vrf",
        "ip_reservations",
        ["subnet", "address", "vrf"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )
    op.create_index(
        "uq_ip_reservations_prefix_address",
        "ip_reservations",
        ["prefix_id", "address"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )
    op.create_table(
        "ipam_customers",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=True),
        sa.Column("primary_contact", sa.String(length=200), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("abuse_email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f("ck_ipam_customers_name_nonempty")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_customers")),
        sa.UniqueConstraint("code", name=op.f("uq_ipam_customers_code")),
    )
    op.create_index("ix_ipam_customers_name", "ipam_customers", ["name"], unique=False)

    op.create_table(
        "ipam_import_batches",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="previewed", nullable=False),
        sa.Column(
            "mapping_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "preview_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('previewed','committed','undone','failed')",
            name=op.f("ck_ipam_import_batches_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_import_batches")),
    )
    op.create_index(
        "ix_ipam_import_batches_created", "ipam_import_batches", ["created_at"], unique=False
    )

    op.add_column(
        "ipam_prefixes",
        sa.Column("kind", sa.String(length=24), server_default="pool", nullable=False),
    )
    op.add_column(
        "ipam_prefixes",
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "ipam_prefixes",
        sa.Column("quarantine_until", sa.Date(), nullable=True),
    )
    op.execute(
        "UPDATE ipam_prefixes SET quarantine_until = CURRENT_DATE + 90 "
        "WHERE status = 'quarantine' AND quarantine_until IS NULL"
    )
    op.add_column(
        "ipam_prefixes",
        sa.Column("import_batch_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_ipam_prefixes_import_batch_id_ipam_import_batches",
        "ipam_prefixes",
        "ipam_import_batches",
        ["import_batch_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(op.f("ck_ipam_prefixes_status"), "ipam_prefixes", type_="check")
    op.create_check_constraint(
        op.f("ck_ipam_prefixes_status"),
        "ipam_prefixes",
        "status IN ('active','reserved','quarantine','released')",
    )
    op.create_check_constraint(
        op.f("ck_ipam_prefixes_quarantine_period"),
        "ipam_prefixes",
        "status <> 'quarantine' OR quarantine_until IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_ipam_prefixes_release_timestamp"),
        "ipam_prefixes",
        "(status = 'released') = (released_at IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_ipam_prefixes_kind"),
        "ipam_prefixes",
        "kind IN ('registry','pool','sub-allocation','assignment','infrastructure','reserved')",
    )
    op.drop_constraint("uq_ipam_prefixes_cidr_vrf", "ipam_prefixes", type_="unique")
    op.alter_column(
        "ipam_prefixes",
        "cidr",
        existing_type=sa.String(length=43),
        type_=postgresql.CIDR(),
        existing_nullable=False,
        postgresql_using="cidr::cidr",
    )
    op.create_index(
        "uq_ipam_prefixes_active_cidr_vrf",
        "ipam_prefixes",
        ["cidr", "vrf"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )
    op.execute(
        """
        CREATE FUNCTION ipam_enforce_prefix_invariants() RETURNS trigger AS $$
        DECLARE
            parent_network cidr;
            parent_vrf text;
            parent_status text;
        BEGIN
            PERFORM pg_advisory_xact_lock(hashtext(NEW.vrf));
            IF NEW.released_at IS NULL AND EXISTS (
                SELECT 1 FROM ipam_prefixes sibling
                WHERE sibling.id <> NEW.id
                  AND sibling.released_at IS NULL
                  AND sibling.parent_id IS NOT DISTINCT FROM NEW.parent_id
                  AND sibling.vrf = NEW.vrf
                  AND (
                      NEW.cidr <<= sibling.cidr
                      OR sibling.cidr <<= NEW.cidr
                  )
            ) THEN
                RAISE EXCEPTION 'IPAM sibling prefixes cannot overlap in the same VRF'
                    USING ERRCODE = 'exclusion_violation';
            END IF;
            IF NEW.released_at IS NULL AND NEW.parent_id IS NOT NULL THEN
                SELECT cidr, vrf, status INTO parent_network, parent_vrf, parent_status
                FROM ipam_prefixes
                WHERE id = NEW.parent_id AND released_at IS NULL
                FOR KEY SHARE;
                IF NOT FOUND OR parent_status = 'quarantine' OR NEW.vrf <> parent_vrf
                   OR NOT (NEW.cidr <<= parent_network)
                   OR NEW.cidr = parent_network THEN
                    RAISE EXCEPTION
                        'IPAM child prefix must be strictly contained '
                        'in its active parent'
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            IF NEW.released_at IS NULL AND EXISTS (
                SELECT 1 FROM ipam_prefixes child
                WHERE child.parent_id = NEW.id
                  AND child.released_at IS NULL
                  AND (NOT (child.cidr <<= NEW.cidr) OR child.cidr = NEW.cidr)
            ) THEN
                RAISE EXCEPTION 'IPAM parent prefix must contain every active child'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'UPDATE' AND OLD.released_at IS NULL
               AND NEW.released_at IS NOT NULL THEN
                IF EXISTS (
                    SELECT 1 FROM ipam_prefixes child
                    WHERE child.parent_id = NEW.id AND child.released_at IS NULL
                ) OR EXISTS (
                    SELECT 1 FROM ipam_assignments assignment
                    WHERE assignment.prefix_id = NEW.id
                      AND assignment.end_date IS NULL
                      AND assignment.cancelled_at IS NULL
                ) OR EXISTS (
                    SELECT 1 FROM ip_reservations reservation
                    WHERE (
                        reservation.prefix_id = NEW.id
                        OR (
                            reservation.prefix_id IS NULL
                            AND reservation.subnet = OLD.cidr::text
                            AND reservation.vrf = OLD.vrf
                        )
                    )
                      AND reservation.released_at IS NULL
                ) THEN
                    RAISE EXCEPTION
                        'IPAM prefix with active children, assignments or '
                        'address records cannot be retired'
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ipam_prefix_invariants
        BEFORE INSERT OR UPDATE OF parent_id, cidr, vrf, released_at
        ON ipam_prefixes
        FOR EACH ROW EXECUTE FUNCTION ipam_enforce_prefix_invariants()
        """
    )

    op.create_table(
        "ipam_registry_blocks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("prefix_id", sa.BigInteger(), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=200), nullable=True),
        sa.Column("contract_reference", sa.String(length=200), nullable=True),
        sa.Column("netname", sa.String(length=200), nullable=True),
        sa.Column("date_received", sa.Date(), nullable=True),
        sa.Column("return_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "source_type IN ('apnic','upstream','other')",
            name=op.f("ck_ipam_registry_blocks_source_type"),
        ),
        sa.CheckConstraint(
            "return_date IS NULL OR date_received IS NULL OR return_date >= date_received",
            name=op.f("ck_ipam_registry_blocks_valid_dates"),
        ),
        sa.ForeignKeyConstraint(["prefix_id"], ["ipam_prefixes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_registry_blocks")),
        sa.UniqueConstraint("prefix_id", name=op.f("uq_ipam_registry_blocks_prefix")),
    )
    op.create_index(
        "ix_ipam_registry_blocks_provider", "ipam_registry_blocks", ["provider"], unique=False
    )

    op.create_table(
        "ipam_assignments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("prefix_id", sa.BigInteger(), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("assignment_kind", sa.String(length=24), nullable=False),
        sa.Column("order_reference", sa.String(length=200), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "assignment_kind IN ('assignment','sub-allocation')",
            name=op.f("ck_ipam_assignments_assignment_kind"),
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name=op.f("ck_ipam_assignments_valid_dates"),
        ),
        sa.CheckConstraint(
            "cancelled_at IS NULL OR end_date IS NULL",
            name=op.f("ck_ipam_assignments_cancelled_not_released"),
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["ipam_customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prefix_id"], ["ipam_prefixes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["import_batch_id"], ["ipam_import_batches.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ipam_assignments")),
    )
    op.create_index(
        "ix_ipam_assignments_customer_dates",
        "ipam_assignments",
        ["customer_id", "start_date", "end_date"],
        unique=False,
    )
    op.create_index(
        "uq_ipam_assignments_open_prefix",
        "ipam_assignments",
        ["prefix_id"],
        unique=True,
        postgresql_where=sa.text("end_date IS NULL AND cancelled_at IS NULL"),
    )
    op.execute(
        """
        CREATE FUNCTION ipam_enforce_assignment_invariants() RETURNS trigger AS $$
        DECLARE
            prefix_status text;
            prefix_released_at timestamptz;
        BEGIN
            IF NEW.end_date IS NULL AND NEW.cancelled_at IS NULL THEN
                SELECT status, released_at INTO prefix_status, prefix_released_at
                FROM ipam_prefixes
                WHERE id = NEW.prefix_id
                FOR KEY SHARE;
                IF NOT FOUND OR prefix_released_at IS NOT NULL
                   OR prefix_status IN ('quarantine', 'released') THEN
                    RAISE EXCEPTION 'IPAM assignment requires an active non-quarantined prefix'
                        USING ERRCODE = 'check_violation';
                END IF;
                IF NEW.assignment_kind <> 'sub-allocation' AND EXISTS (
                    SELECT 1 FROM ipam_prefixes child
                    WHERE child.parent_id = NEW.prefix_id AND child.released_at IS NULL
                ) THEN
                    RAISE EXCEPTION 'IPAM prefix with children must be assigned as a sub-allocation'
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ipam_assignment_invariants
        BEFORE INSERT OR UPDATE OF prefix_id, assignment_kind, end_date, cancelled_at
        ON ipam_assignments
        FOR EACH ROW EXECUTE FUNCTION ipam_enforce_assignment_invariants()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_ipam_assignment_invariants ON ipam_assignments")
    op.execute("DROP FUNCTION ipam_enforce_assignment_invariants()")
    op.drop_index("uq_ipam_assignments_open_prefix", table_name="ipam_assignments")
    op.drop_index("ix_ipam_assignments_customer_dates", table_name="ipam_assignments")
    op.drop_table("ipam_assignments")
    op.drop_index("ix_ipam_registry_blocks_provider", table_name="ipam_registry_blocks")
    op.drop_table("ipam_registry_blocks")
    op.execute("DROP TRIGGER trg_ipam_prefix_invariants ON ipam_prefixes")
    op.execute("DROP FUNCTION ipam_enforce_prefix_invariants()")
    op.drop_index("uq_ipam_prefixes_active_cidr_vrf", table_name="ipam_prefixes")
    op.alter_column(
        "ipam_prefixes",
        "cidr",
        existing_type=postgresql.CIDR(),
        type_=sa.String(length=43),
        existing_nullable=False,
        postgresql_using="cidr::text",
    )
    op.create_unique_constraint("uq_ipam_prefixes_cidr_vrf", "ipam_prefixes", ["cidr", "vrf"])
    op.drop_constraint(op.f("ck_ipam_prefixes_kind"), "ipam_prefixes", type_="check")
    op.drop_constraint(
        op.f("ck_ipam_prefixes_quarantine_period"),
        "ipam_prefixes",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_ipam_prefixes_release_timestamp"),
        "ipam_prefixes",
        type_="check",
    )
    op.drop_constraint(op.f("ck_ipam_prefixes_status"), "ipam_prefixes", type_="check")
    op.create_check_constraint(
        op.f("ck_ipam_prefixes_status"),
        "ipam_prefixes",
        "status IN ('active','reserved','quarantine')",
    )
    op.drop_constraint(
        "fk_ipam_prefixes_import_batch_id_ipam_import_batches",
        "ipam_prefixes",
        type_="foreignkey",
    )
    op.drop_column("ipam_prefixes", "import_batch_id")
    op.drop_column("ipam_prefixes", "quarantine_until")
    op.drop_column("ipam_prefixes", "released_at")
    op.drop_column("ipam_prefixes", "kind")
    op.drop_index("ix_ipam_import_batches_created", table_name="ipam_import_batches")
    op.drop_table("ipam_import_batches")
    op.drop_index("ix_ipam_customers_name", table_name="ipam_customers")
    op.drop_table("ipam_customers")
    op.drop_index("uq_ip_reservations_prefix_address", table_name="ip_reservations")
    op.drop_index("uq_ip_reservations_subnet_address_vrf", table_name="ip_reservations")
    op.create_unique_constraint(
        "uq_ip_reservations_prefix_address",
        "ip_reservations",
        ["prefix_id", "address"],
    )
    op.create_unique_constraint(
        "uq_ip_reservations_subnet_address_vrf",
        "ip_reservations",
        ["subnet", "address", "vrf"],
    )
    op.drop_column("ip_reservations", "released_at")
