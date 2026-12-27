"""Add users, roles, site scopes, TOTP and directory authentication.

Revision ID: 0017
Revises: 0016
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=16), server_default="admin", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("users", sa.Column("totp_secret", sa.Text(), nullable=True))
    op.add_column(
        "users",
        sa.Column("totp_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("users", sa.Column("directory_subject", sa.String(length=255), nullable=True))
    op.add_column(
        "users",
        sa.Column("failed_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "role",
        "users",
        "role IN ('admin','operator','viewer')",
    )

    op.create_table(
        "user_site_scopes",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("site_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "site_id"),
    )
    op.create_index(
        "ix_user_site_scopes_user",
        "user_site_scopes",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_site_scopes_site",
        "user_site_scopes",
        ["site_id"],
        unique=False,
    )

    op.create_table(
        "directory_config",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("kind", sa.String(length=16), server_default="ldap", nullable=False),
        sa.Column("server", sa.String(length=253), nullable=True),
        sa.Column("base_dn", sa.String(length=512), nullable=True),
        sa.Column("bind_user", sa.String(length=512), nullable=True),
        sa.Column("encrypted_bind_password", sa.Text(), nullable=True),
        sa.Column("allowed_group", sa.String(length=512), nullable=True),
        sa.Column(
            "user_filter",
            sa.String(length=512),
            server_default="(sAMAccountName={username})",
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        "UPDATE users SET role='admin' WHERE role IS NULL OR role=''"
    )


def downgrade() -> None:
    op.drop_table("directory_config")
    op.drop_index("ix_user_site_scopes_site", table_name="user_site_scopes")
    op.drop_index("ix_user_site_scopes_user", table_name="user_site_scopes")
    op.drop_table("user_site_scopes")
    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_role")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_attempts")
    op.drop_column("users", "directory_subject")
    op.drop_column("users", "totp_enabled")
    op.drop_column("users", "totp_secret")
    op.drop_column("users", "enabled")
    op.drop_column("users", "role")
