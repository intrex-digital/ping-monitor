"""Clearing ping statistics for one host or for all of them.

The dashboard's Reset buttons delete the stored results and hourly summaries, then reset the
in-memory counters the live grid shows. Status events are history, not statistics, so they are kept:
the outage log still explains what happened before the reset.
"""

from __future__ import annotations

import logging
from typing import Protocol

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import ProbeRollup1h, ProbeRollup1m, ProbeSample, Target, TargetState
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
        target_monitor: MonitorCounters | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._monitor = monitor
        self._target_monitor = target_monitor

    async def reset_host(self, host_id: int) -> None:
        """Remove one host's stored results and start its counters again."""
        async with session_scope(self._session_factory) as session:
            if await HostRepository(session).get(host_id) is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            target_id = await session.scalar(
                select(Target.id).where(Target.legacy_host_id == host_id)
            )
            if target_id is None:
                await PingResultRepository(session).delete_for_host(host_id)
            else:
                await self._delete_target_stats(session, [target_id])

        if self._monitor is not None:
            self._monitor.reset_stats(host_id)
        if self._target_monitor is not None:
            self._target_monitor.reset_stats(host_id)
        logger.info("statistics reset for host %d", host_id)

    async def reset_all(self) -> None:
        """Remove every stored result and start every counter again."""
        async with session_scope(self._session_factory) as session:
            target_ids = list(
                (
                    await session.execute(
                        select(Target.id).where(Target.legacy_host_id.is_not(None))
                    )
                ).scalars()
            )
            if target_ids:
                await self._delete_target_stats(session, target_ids)
            else:
                await PingResultRepository(session).delete_all()

        if self._monitor is not None:
            self._monitor.reset_stats(None)
        if self._target_monitor is not None:
            self._target_monitor.reset_stats(None)
        logger.info("all ping statistics were reset")

    @staticmethod
    async def _delete_target_stats(session: AsyncSession, target_ids: list[int]) -> None:
        for model in (ProbeSample, ProbeRollup1m, ProbeRollup1h):
            await session.execute(delete(model).where(model.target_id.in_(target_ids)))
        await session.execute(
            update(TargetState)
            .where(TargetState.target_id.in_(target_ids), TargetState.worker_id == 1)
            .values(last_rtt_us=None, last_sample_at=None, current_loss_streak=0)
        )


__all__ = ["MonitorCounters", "StatsService"]
