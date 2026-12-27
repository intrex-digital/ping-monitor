"""The administrator account and its logins."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    """An account that can sign in. Version 1 has exactly one."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin','operator','viewer')",
            name="role",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    username: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    # An Argon2 hash. The plain password is never stored or logged.
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[str] = mapped_column(String(16), server_default="admin", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=func.true(), nullable=False)
    totp_secret: Mapped[str | None] = mapped_column(Text)
    totp_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default=func.false(), nullable=False
    )
    directory_subject: Mapped[str | None] = mapped_column(String(255))
    failed_attempts: Mapped[int] = mapped_column(server_default="0", nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    """A server side login.

    Only a hash of the cookie value is stored, so a copy of this table cannot be used to sign in.
    """

    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_expires_at", "expires_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, server_default=func.gen_random_uuid()
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserSiteScope(Base):
    __tablename__ = "user_site_scopes"
    __table_args__ = (
        Index("ix_user_site_scopes_site", "site_id"),
        Index("ix_user_site_scopes_user", "user_id"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    site_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sites.id", ondelete="CASCADE"), primary_key=True
    )


class DirectoryConfig(Base):
    __tablename__ = "directory_config"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=func.false(), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), server_default="ldap", nullable=False)
    server: Mapped[str | None] = mapped_column(String(253))
    base_dn: Mapped[str | None] = mapped_column(String(512))
    bind_user: Mapped[str | None] = mapped_column(String(512))
    encrypted_bind_password: Mapped[str | None] = mapped_column(Text)
    allowed_group: Mapped[str | None] = mapped_column(String(512))
    user_filter: Mapped[str] = mapped_column(
        String(512), server_default="(sAMAccountName={username})", nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
