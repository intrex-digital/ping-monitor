"""The status_events table, which is the up and down log."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import StatusEvent


class StatusEventRepository:
    """Records outages and their recovery."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def open(self, host_id: int, *, down_at: datetime) -> StatusEvent:
        """Start an outage for a host."""
        event = StatusEvent(host_id=host_id, down_at=down_at)
        self._session.add(event)
        await self._session.flush()
        return event

    async def get_open(self, host_id: int) -> StatusEvent | None:
        """The outage still running for a host, if there is one."""
        statement = (
            select(StatusEvent)
            .where(StatusEvent.host_id == host_id)
            .where(StatusEvent.up_at.is_(None))
            .order_by(StatusEvent.down_at.desc())
            .limit(1)
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def close_open(self, host_id: int, *, up_at: datetime) -> int:
        """Close any outage still open for a host, and return how many were closed.

        This is what makes a service restart safe: the engine can ask for the open event instead of
        recording a second outage for the same failure (TASK-014).
        """
        result = await self._session.execute(
            update(StatusEvent)
            .where(StatusEvent.host_id == host_id)
            .where(StatusEvent.up_at.is_(None))
            .values(up_at=up_at)
            .returning(StatusEvent.id)
        )
        return len(result.scalars().all())

    async def list_filtered(
        self,
        *,
        host_id: int | None = None,
        open_only: bool | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 200,
    ) -> Sequence[StatusEvent]:
        """The log, newest first, with the filters the Logs screen offers."""
        statement = select(StatusEvent)

        if host_id is not None:
            statement = statement.where(StatusEvent.host_id == host_id)
        if open_only is True:
            statement = statement.where(StatusEvent.up_at.is_(None))
        elif open_only is False:
            statement = statement.where(StatusEvent.up_at.is_not(None))
        if start is not None:
            statement = statement.where(StatusEvent.down_at >= start)
        if end is not None:
            statement = statement.where(StatusEvent.down_at < end)

        statement = statement.order_by(StatusEvent.down_at.desc()).limit(limit)
        result = await self._session.execute(statement)
        return result.scalars().all()

    async def list_open(self) -> Sequence[StatusEvent]:
        """Every outage that has not been closed, which is what a restart has to reconcile."""
        statement = (
            select(StatusEvent).where(StatusEvent.up_at.is_(None)).order_by(StatusEvent.down_at)
        )
        result = await self._session.execute(statement)
        return result.scalars().all()

    async def list_for_host(self, host_id: int) -> Sequence[StatusEvent]:
        """The outage history for one host, newest first."""
        statement = (
            select(StatusEvent)
            .where(StatusEvent.host_id == host_id)
            .order_by(StatusEvent.down_at.desc())
        )
        result = await self._session.execute(statement)
        return result.scalars().all()
