"""Keeping the database tidy: hourly summaries, partitions and retention.

The rules come from ARCHITECTURE.md: raw pings are kept for seven days in daily partitions, hourly
summaries for a year, and the up and down log for a year. Raw results are removed by dropping a
whole partition, which is why the day is summarised before its partition goes.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories.maintenance import MaintenanceRepository, PartitionInfo

logger = logging.getLogger(__name__)

DEFAULT_RUN_INTERVAL_SECONDS = 900.0


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    """How long each kind of data is kept."""

    raw_days: int = 7
    hourly_days: int = 365
    events_days: int = 365
    partition_days_ahead: int = 7
    run_interval_seconds: float = DEFAULT_RUN_INTERVAL_SECONDS

    def __post_init__(self) -> None:
        if self.raw_days < 1:
            raise ValueError("raw results must be kept for at least one day")
        if self.hourly_days < 1 or self.events_days < 1:
            raise ValueError("summaries and events must be kept for at least one day")
        if self.partition_days_ahead < 1:
            raise ValueError("at least one day of partitions must exist ahead of today")
        if self.run_interval_seconds <= 0:
            raise ValueError("the run interval must be positive")

    def raw_cutoff(self, today: date) -> date:
        """Partitions before this day can be summarised and dropped."""
        return today - timedelta(days=self.raw_days)


@dataclass(slots=True)
class MaintenanceReport:
    """What one maintenance run did."""

    partitions_ensured: int = 0
    partitions_dropped: int = 0
    hourly_buckets_written: int = 0
    hourly_deleted: int = 0
    events_deleted: int = 0
    sessions_deleted: int = 0
    dropped_partitions: list[str] = field(default_factory=list)


class MaintenanceService:
    """Runs the rollup and retention work, on a timer or once."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        policy: RetentionPolicy | None = None,
        today: Callable[[], date] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._policy = policy if policy is not None else RetentionPolicy()
        self._today = today if today is not None else (lambda: datetime.now(UTC).date())
        self._now = now if now is not None else (lambda: datetime.now(UTC))

    @property
    def policy(self) -> RetentionPolicy:
        """The retention rules in force."""
        return self._policy

    async def run_once(self) -> MaintenanceReport:
        """Do one pass of the work and report what happened."""
        report = MaintenanceReport()
        today = self._today()

        async with session_scope(self._session_factory) as session:
            repository = MaintenanceRepository(session)

            report.partitions_ensured = await self._ensure_partitions(repository, today)

            cutoff = self._policy.raw_cutoff(today)
            for partition in await repository.partitions():
                if partition.day >= cutoff:
                    continue
                if await self._summarise_and_drop(repository, partition, report):
                    report.partitions_dropped += 1

            report.hourly_deleted = await repository.delete_hourly_before(
                _midnight(today - timedelta(days=self._policy.hourly_days))
            )
            report.events_deleted = await repository.delete_events_before(
                _midnight(today - timedelta(days=self._policy.events_days))
            )
            report.sessions_deleted = await repository.delete_expired_sessions(self._now())

        logger.info(
            "maintenance: %d partition(s) created, %d summarised and dropped, "
            "%d hourly rows deleted, %d events deleted, %d sessions deleted",
            report.partitions_ensured,
            report.partitions_dropped,
            report.hourly_deleted,
            report.events_deleted,
            report.sessions_deleted,
        )
        return report

    async def run_forever(self, stop: asyncio.Event) -> None:
        """Run on the policy interval until `stop` is set."""
        while not stop.is_set():
            try:
                await self.run_once()
            except Exception:
                # Maintenance failing must not take the service down; the next run tries again.
                logger.exception("a maintenance run failed")

            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self._policy.run_interval_seconds)

    async def _ensure_partitions(self, repository: MaintenanceRepository, today: date) -> int:
        created = 0
        for offset in range(-1, self._policy.partition_days_ahead + 1):
            await repository.ensure_partition(today + timedelta(days=offset))
            created += 1
        return created

    async def _summarise_and_drop(
        self,
        repository: MaintenanceRepository,
        partition: PartitionInfo,
        report: MaintenanceReport,
    ) -> bool:
        """Summarise one day, then drop its partition.

        The partition is only dropped once the summary has been written, so a failure loses nothing
        but time: the next run tries the same day again.
        """
        start = _midnight(partition.day)
        end = _midnight(partition.day + timedelta(days=1))

        try:
            report.hourly_buckets_written += await repository.aggregate_hourly(start=start, end=end)
            await repository.drop_partition(partition.name)
        except Exception:
            logger.exception("could not summarise and drop %s", partition.name)
            return False

        report.dropped_partitions.append(partition.name)
        return True


def _midnight(day: date) -> datetime:
    """Midnight UTC on `day`, which is the boundary every partition uses."""
    return datetime.combine(day, time.min, tzinfo=UTC)


__all__ = [
    "DEFAULT_RUN_INTERVAL_SECONDS",
    "MaintenanceReport",
    "MaintenanceService",
    "RetentionPolicy",
]
