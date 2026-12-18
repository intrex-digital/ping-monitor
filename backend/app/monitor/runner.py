"""Owning the monitor engine inside the API process.

ADR-004 puts the API and the engine in one process, so the application starts the engine in its
lifespan and it runs until the process stops. A host change goes through `reload`, so adding or
pausing a host takes effect without restarting anything.

A database that is not ready yet must not stop the dashboard: `start` retries in the background and
`/healthz` reports the gap, so an operator can see why nothing is being pinged.
"""

import asyncio
import contextlib
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import dispose_engine
from app.monitor.assembly import build_engine, load_targets
from app.monitor.engine import EngineConfig, MonitorEngine
from app.monitor.live import LiveHub
from app.monitor.maintenance import MaintenanceService
from app.network.base import Pinger
from app.network.dns import DnsCache

logger = logging.getLogger(__name__)

STOP_TIMEOUT_SECONDS = 10
#: How long to wait before trying to build the engine again when the database is not ready.
RETRY_START_SECONDS = 5.0


class EngineRunner:
    """Starts the engine, keeps it running, and reloads its hosts on demand."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        config: EngineConfig | None = None,
        pinger: Pinger | None = None,
        resolver: DnsCache | None = None,
        hub: LiveHub | None = None,
        run_maintenance: bool = True,
    ) -> None:
        self._session_factory = session_factory
        self._config = config
        self._pinger = pinger
        self._resolver = resolver
        self._hub = hub
        self._run_maintenance = run_maintenance

        self._engine: MonitorEngine | None = None
        self._stop: asyncio.Event | None = None
        self._engine_task: asyncio.Task[None] | None = None
        self._maintenance_task: asyncio.Task[None] | None = None
        self._retry_task: asyncio.Task[None] | None = None
        self._last_error: str | None = None

    def apply_settings(
        self,
        *,
        interval_seconds: float,
        retry_seconds: float,
        timeout_ms: int,
        failure_threshold: int,
    ) -> None:
        """Change the timing and the failure threshold while the engine runs."""
        if self._engine is None:
            return

        self._engine.tracker.set_failure_threshold(failure_threshold)
        self._engine.apply_settings(
            interval_seconds=interval_seconds,
            retry_seconds=retry_seconds,
            timeout_ms=timeout_ms,
        )
        logger.info(
            "settings applied: %g s interval, %d ms timeout, %d failure(s) before down",
            interval_seconds,
            timeout_ms,
            failure_threshold,
        )

    @property
    def engine(self) -> MonitorEngine | None:
        """The running engine, for the publisher and for diagnostics."""
        return self._engine

    @property
    def is_running(self) -> bool:
        """True once the engine has been built and its task is alive."""
        return self._engine_task is not None and not self._engine_task.done()

    @property
    def state(self) -> str:
        """Current engine state: ``running``, ``starting``, or ``stopped``."""
        if self.is_running:
            return "running"
        if self._retry_task is not None and not self._retry_task.done():
            return "starting"
        return "stopped"

    @property
    def scheduled_hosts(self) -> int:
        """How many hosts are currently scheduled by the engine."""
        return 0 if self._engine is None else self._engine.scheduled_hosts

    @property
    def last_error(self) -> str | None:
        """Why the engine is not running, for the health probe."""
        return self._last_error

    async def start(self) -> None:
        """Build the engine, retrying in the background if the database is not ready."""
        if self._engine_task is not None or self._retry_task is not None:
            return

        self._stop = asyncio.Event()

        try:
            await self._build_and_run()
        except Exception as error:
            self._last_error = str(error)
            logger.warning(
                "the monitor engine could not start yet (%s); retrying every %g s while the "
                "dashboard stays available",
                error,
                RETRY_START_SECONDS,
            )
            self._retry_task = asyncio.create_task(self._retry_forever(), name="monitor-start")

    async def _build_and_run(self) -> None:
        """Build the engine from the database and start its task. Raises if the database is down."""
        if self._stop is None:
            self._stop = asyncio.Event()

        engine = await build_engine(
            self._session_factory,
            pinger=self._pinger,
            resolver=self._resolver,
            hub=self._hub,
            config=self._config,
        )
        self._engine = engine
        self._engine_task = asyncio.create_task(engine.run(self._stop), name="monitor-engine")

        if self._run_maintenance:
            maintenance = MaintenanceService(self._session_factory)
            self._maintenance_task = asyncio.create_task(
                maintenance.run_forever(self._stop), name="maintenance"
            )

        self._last_error = None
        logger.info("engine started with %d host(s)", engine.scheduled_hosts)

    async def _retry_forever(self) -> None:
        """Try to build the engine until it works or the process stops."""
        assert self._stop is not None
        while not self._stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop.wait(), timeout=RETRY_START_SECONDS)
            if self._stop.is_set():
                return

            try:
                await self._build_and_run()
            except Exception as error:
                self._last_error = str(error)
                logger.warning("the monitor engine still cannot start: %s", error)
            else:
                return

    async def stop(self, *, dispose_db: bool = True) -> None:
        """Stop the engine and everything running with it."""
        if self._stop is not None:
            self._stop.set()

        for task in (self._retry_task, self._engine_task, self._maintenance_task):
            if task is None:
                continue
            with contextlib.suppress(TimeoutError, asyncio.CancelledError, Exception):
                await asyncio.wait_for(task, timeout=STOP_TIMEOUT_SECONDS)

        self._engine_task = None
        self._maintenance_task = None
        self._retry_task = None
        self._engine = None
        self._stop = None

        if dispose_db:
            await dispose_engine()
        logger.info("engine stopped")

    async def reload(self) -> int:
        """Re-read the hosts from the database and apply them to the running engine.

        Returns how many hosts are monitored. Before the engine has started, nothing is applied and
        zero is returned, because `start` loads the hosts itself.
        """
        if self._engine is None:
            return 0

        targets = await load_targets(self._session_factory)
        self._engine.set_targets(targets)
        logger.info("the engine is now monitoring %d host(s)", self._engine.scheduled_hosts)
        return self._engine.scheduled_hosts

    def reset_stats(self, host_id: int | None) -> None:
        """Clear the in-memory counters that feed the dashboard grid."""
        if self._engine is not None:
            self._engine.reset_stats(host_id)


__all__ = ["EngineRunner"]
