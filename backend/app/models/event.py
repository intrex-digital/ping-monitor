"""The up and down log."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class StatusEvent(Base):
    """One outage: when the host went down, and when it came back.

    `up_at` is null while the host is still down, so a restart in the middle of an outage can find
    the open event and close it instead of recording a second one (TASK-014).
    """

    __tablename__ = "status_events"
    __table_args__ = (Index("ix_status_events_host_id_down_at", "host_id", "down_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    host_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hosts.id", ondelete="CASCADE"), nullable=False
    )
    down_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
