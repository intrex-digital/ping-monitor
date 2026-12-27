"""Remote probes and topology layout models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RemoteProbeAssignment(Base):
    __tablename__ = "remote_probe_assignments"
    __table_args__ = (
        Index("ix_remote_probe_assignments_target", "target_id"),
        PrimaryKeyConstraint("worker_id", "target_id"),
    )

    worker_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("probe_workers.id", ondelete="CASCADE"), nullable=False
    )
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )


class TopologyNode(Base):
    __tablename__ = "topology_nodes"
    __table_args__ = (
        UniqueConstraint("target_id", name="uq_topology_nodes_target"),
        Index("ix_topology_nodes_layout", "layout_x", "layout_y"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    layout_x: Mapped[float] = mapped_column(Float, nullable=False)
    layout_y: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TopologyEdge(Base):
    __tablename__ = "topology_edges"
    __table_args__ = (
        CheckConstraint("source_target_id <> target_target_id", name="distinct"),
        UniqueConstraint(
            "source_target_id",
            "target_target_id",
            "kind",
            name="uq_topology_edges",
        ),
        Index("ix_topology_edges_target", "target_target_id"),
        PrimaryKeyConstraint("id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    source_target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    target_target_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("targets.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
