"""The hosts being monitored."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Identity, Index, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Host(Base):
    """One monitored address, with the details the dashboard shows."""

    __tablename__ = "hosts"
    __table_args__ = (Index("ix_hosts_enabled_name", "enabled", "name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Unique because PRD.md rejects duplicate addresses.
    address: Mapped[str] = mapped_column(String(253), nullable=False, unique=True)
    group_name: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
