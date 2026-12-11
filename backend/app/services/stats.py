"""Clearing ping statistics for one host or for all of them.

The dashboard's Reset buttons delete the stored results and hourly summaries, then reset the
in-memory counters the live grid shows. Status events are history, not statistics, so they are kept:
the outage log still explains what happened before the reset.
"""

from __future__ import annotations

import logging
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories import HostRepository, PingResultRepository
from app.services.hosts import HostNotFoundError

logger = logging.getLogger(__name__)


class MonitorCounters(Protocol):
    """What the service needs from the running monitor."""

    def reset_stats(self, host_id: int | None) -> None:
        """Clear the counters for one host, or all of them when None."""
        ...


class StatsService:
    """Reset ping statistics without touching the host list."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        monitor: MonitorCounters | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._monitor = monitor

    async def reset_host(self, host_id: int) -> None:
        """Remove one host's stored results and start its counters again."""
        async with session_scope(self._session_factory) as session:
            if await HostRepository(session).get(host_id) is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            await PingResultRepository(session).delete_for_host(host_id)

        if self._monitor is not None:
            self._monitor.reset_stats(host_id)
        logger.info("statistics reset for host %d", host_id)

    async def reset_all(self) -> None:
        """Remove every stored result and start every counter again."""
        async with session_scope(self._session_factory) as session:
            await PingResultRepository(session).delete_all()

        if self._monitor is not None:
            self._monitor.reset_stats(None)
        logger.info("all ping statistics were reset")


__all__ = ["MonitorCounters", "StatsService"]
