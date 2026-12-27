"""Configuration backup profiles/snapshots and authenticated server agents."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ConfigBackupProfile(Base):
    __tablename__ = "config_backup_profiles"
    __table_args__ = (
        CheckConstraint("protocol IN ('ssh','telnet')", name="protocol"),
        CheckConstraint(
            "vendor IN ('cisco_ios','cisco_nxos','juniper_junos','generic')",
            name="vendor",
        ),
        Index("ix_config_backup_profiles_due", "enabled", "next_run_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    protocol: Mapped[str] = mapped_column(String(8), nullable=False)
    vendor: Mapped[str] = mapped_column(String(16), nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)
    host_key: Mapped[str | None] = mapped_column(Text)
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConfigSnapshot(Base):
    __tablename__ = "config_snapshots"
    __table_args__ = (
        CheckConstraint("status IN ('complete','failed')", name="status"),
        Index("ix_config_snapshots_target_at", "target_id", "captured_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("config_backup_profiles.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    diff_from_previous: Mapped[str | None] = mapped_column(Text)
    error_detail: Mapped[str | None] = mapped_column(String(1000))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ServerAgent(Base):
    __tablename__ = "server_agents"
    __table_args__ = (
        CheckConstraint("platform IN ('windows','linux')", name="platform"),
        CheckConstraint("status IN ('pending','active','disabled','revoked')", name="status"),
        UniqueConstraint("target_id", name="uq_server_agents_target"),
        UniqueConstraint("token_hash", name="uq_server_agents_token_hash"),
        Index("ix_server_agents_heartbeat", "status", "last_heartbeat_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AgentSample(Base):
    __tablename__ = "agent_samples"
    __table_args__ = (
        Index("ix_agent_samples_agent_at", "agent_id", "sampled_at"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    agent_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("server_agents.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cpu_pct: Mapped[float | None] = mapped_column(Float)
    memory_pct: Mapped[float | None] = mapped_column(Float)
    disk_pct: Mapped[float | None] = mapped_column(Float)
    os_name: Mapped[str | None] = mapped_column(String(200))
    process_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    service_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
