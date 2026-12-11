"""The monitor engine: scheduling, pinging, state, and persistence.

The engine is one asyncio loop. It dispatches the hosts that are due, runs each ping in a bounded
thread pool, folds the result into the state tracker, and hands it to the batch writer. Nothing in
that path waits for the database: the writer buffers, so a stopped database delays writes without
pausing the pinging.

The engine works with no browser open; the WebSocket publisher (TASK-024) reads the same state.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime

from app.monitor.events import EventRecorder
from app.monitor.live import HostStatus, LiveHub, snapshot_of
from app.monitor.scheduler import DEFAULT_INTERVAL_SECONDS, Scheduler
from app.monitor.state import StateTracker
from app.monitor.targets import HostTarget
from app.monitor.writer import BatchWriter, PendingResult
from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.dns import DnsCache
from app.network.results import PingResult

logger = logging.getLogger(__name__)

#: ARCHITECTURE.md: a host that has just failed is retried every two seconds so a failure is
#: confirmed inside the fifteen second detection target.
DEFAULT_RETRY_SECONDS = 2.0
#: ARCHITECTURE.md: 256 workers in the ping pool.
DEFAULT_WORKERS = 256
DEFAULT_TICK_SECONDS = 0.25
DEFAULT_FLUSH_SECONDS = 1.0


@dataclass(frozen=True, slots=True)
class EngineConfig:
    """The knobs the Settings screen will eventually expose."""

    interval_seconds: float = DEFAULT_INTERVAL_SECONDS
    retry_seconds: float = DEFAULT_RETRY_SECONDS
    timeout_ms: int = DEFAULT_TIMEOUT_MS
    workers: int = DEFAULT_WORKERS
    tick_seconds: float = DEFAULT_TICK_SECONDS
    flush_seconds: float = DEFAULT_FLUSH_SECONDS

    def __post_init__(self) -> None:
        if self.interval_seconds <= 0:
            raise ValueError("the interval must be positive")
        if self.retry_seconds <= 0:
            raise ValueError("the retry interval must be positive")
        if self.timeout_ms < 1:
            raise ValueError("the timeout must be at least 1 millisecond")
        if self.workers < 1:
            raise ValueError("at least one worker is needed")
        if self.tick_seconds <= 0 or self.flush_seconds <= 0:
            raise ValueError("the tick and flush intervals must be positive")


class MonitorEngine:
    """Pings the monitored hosts and keeps their state."""

    def __init__(
        self,
        *,
        pinger: Pinger,
        writer: BatchWriter,
        recorder: EventRecorder | None = None,
        resolver: DnsCache | None = None,
        tracker: StateTracker | None = None,
        scheduler: Scheduler | None = None,
        hub: LiveHub | None = None,
        config: EngineConfig | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._pinger = pinger
        self._writer = writer
        self._recorder = recorder
        self._resolver = resolver
        self._hub = hub
        self._tracker = tracker if tracker is not None else StateTracker()
        self._scheduler = scheduler if scheduler is not None else Scheduler()
        self._config = config if config is not None else EngineConfig()
        self._clock = clock

        self._queue: asyncio.Queue[tuple[HostTarget, PingResult, datetime]] = asyncio.Queue()
        #: The hosts that exist right now. A result that arrives after its host was deleted is
        #: dropped here, before it can reach the database and fail a foreign key.
        self._known: set[int] = set()

    @property
    def tracker(self) -> StateTracker:
        """The state tracker, which the publisher and the API read."""
        return self._tracker

    @property
    def config(self) -> EngineConfig:
        """The configuration the engine is running with."""
        return self._config

    @property
    def scheduled_hosts(self) -> int:
        """How many hosts are being pinged."""
        return len(self._scheduler)

    @property
    def open_outages(self) -> frozenset[int]:
        """Hosts with an outage already recorded, which a restart has to carry forward."""
        if self._recorder is None:
            return frozenset()
        return self._recorder.open_hosts

    def statuses(self) -> list[HostStatus]:
        """The current state of every host, as the live channel sends it."""
        now = datetime.now(UTC)
        statuses: list[HostStatus] = []
        for host_id in self._tracker.hosts():
            sent_10m, received_10m = self._tracker.window_counts(host_id, now=now)
            loss_10m = (
                0.0 if sent_10m == 0 else round((sent_10m - received_10m) / sent_10m * 100, 2)
            )
            sent, received = self._tracker.totals(host_id)
            statuses.append(
                HostStatus(
                    host_id=host_id,
                    state=self._tracker.display_state(host_id).value,
                    rtt_ms=self._tracker.last_rtt_ms(host_id),
                    failures=self._tracker.failure_count(host_id),
                    loss_percent=self._tracker.loss_percent(host_id, now=now),
                    state_since=self._tracker.state_since(host_id),
                    sent=sent,
                    received=received,
                    sent_10m=sent_10m,
                    received_10m=received_10m,
                    loss_10m=loss_10m,
                )
            )
        return statuses

    def reset_stats(self, host_id: int | None) -> None:
        """Clear counters after the stored results for a host (or all hosts) were deleted."""
        now = datetime.now(UTC)
        if host_id is None:
            self._tracker.reset_all(at=now)
        else:
            self._tracker.reset(host_id, at=now)

    def apply_settings(
        self, *, interval_seconds: float, retry_seconds: float, timeout_ms: int
    ) -> None:
        """Take a new interval, retry or timeout without restarting the engine."""
        self._config = EngineConfig(
            interval_seconds=interval_seconds,
            retry_seconds=retry_seconds,
            timeout_ms=timeout_ms,
            workers=self._config.workers,
            tick_seconds=self._config.tick_seconds,
            flush_seconds=self._config.flush_seconds,
        )

        now = self._clock()
        for host_id in self._tracker.hosts():
            delay = (
                self._config.retry_seconds
                if self._tracker.should_retry_soon(host_id)
                else self._config.interval_seconds
            )
            self._scheduler.schedule(host_id, now=now, delay_seconds=delay)

    def set_targets(self, targets: Iterable[HostTarget]) -> None:
        """Apply the host list. Safe to call while the engine is running.

        Disabled hosts leave the schedule and are marked paused, so adding or pausing a host takes
        effect without a restart (TASK-019). A host that was removed leaves the tracker and has its
        queued results dropped, so a ping that was already in flight cannot write a row for a host
        that no longer exists.
        """
        target_list = list(targets)
        now = datetime.now(UTC)
        current = {target.id for target in target_list}

        for removed in self._known - current:
            self._tracker.remove(removed)
            self._writer.discard_host(removed)
            if self._recorder is not None:
                self._recorder.forget_host(removed)
            logger.info("host %d was removed, so its pending results were dropped", removed)

        self._known = current

        for target in target_list:
            self._tracker.register(target.id)
            self._tracker.set_paused(target.id, paused=not target.enabled, at=now)

        self._scheduler.set_targets(
            target_list,
            now=self._clock(),
            interval_seconds=self._config.interval_seconds,
        )

    async def run(self, stop: asyncio.Event) -> None:
        """Ping and persist until `stop` is set."""
        loop = asyncio.get_running_loop()
        pool = ThreadPoolExecutor(max_workers=self._config.workers, thread_name_prefix="ping")

        logger.info(
            "monitor engine starting: %d host(s), %g s interval, %d workers",
            len(self._scheduler),
            self._config.interval_seconds,
            self._config.workers,
        )

        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(self._dispatch_loop(stop, loop, pool))
                group.create_task(self._persist_loop(stop))
                group.create_task(self._publish_loop(stop))
        finally:
            pool.shutdown(wait=False)
            await self._flush_once()
            logger.info("monitor engine stopped")

    async def _dispatch_loop(
        self,
        stop: asyncio.Event,
        loop: asyncio.AbstractEventLoop,
        pool: ThreadPoolExecutor,
    ) -> None:
        while not stop.is_set():
            now = self._clock()

            for target in self._scheduler.due(now):
                self._start_probe(target, loop, pool)

            self._collect_results()

            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self._config.tick_seconds)

    async def _persist_loop(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self._config.flush_seconds)
            await self._flush_once()

    async def _flush_once(self) -> None:
        await self._writer.flush()
        if self._recorder is not None:
            await self._recorder.flush()

    async def _publish_loop(self, stop: asyncio.Event) -> None:
        """Send the current state to the browsers once a second, and only if anyone is watching."""
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self._config.flush_seconds)

            if self._hub is not None and self._hub.subscriber_count > 0:
                self._hub.publish_snapshot(snapshot_of(self.statuses()))

    def _start_probe(
        self,
        target: HostTarget,
        loop: asyncio.AbstractEventLoop,
        pool: ThreadPoolExecutor,
    ) -> None:
        sent_at = datetime.now(UTC)
        future = loop.run_in_executor(pool, self._probe, target)

        def done(completed: asyncio.Future[PingResult]) -> None:
            try:
                result = completed.result()
            except Exception as error:  # a broken pinger must not kill the engine
                result = PingResult.failed(f"the ping raised {error!r}")

            # The loop is already closed, which only happens on shutdown.
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._queue.put_nowait, (target, result, sent_at))

        future.add_done_callback(done)

    def _probe(self, target: HostTarget) -> PingResult:
        """Resolve if needed, then send one echo request. Runs in a worker thread."""
        address = target.address

        if self._resolver is not None:
            resolution = self._resolver.resolve(address)
            if not resolution.ok:
                return PingResult.failed(resolution.error or f"could not resolve {address}")
            address = resolution.address or address

        return self._pinger.ping(address, timeout_ms=self._config.timeout_ms)

    def _collect_results(self) -> None:
        while True:
            try:
                target, result, sent_at = self._queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            self._handle(target, result, sent_at)

    def _handle(self, target: HostTarget, result: PingResult, sent_at: datetime) -> None:
        if target.id not in self._known:
            # The host was deleted while this ping was in flight. Recording it would fail the
            # foreign key and stall every later write, so it is simply dropped.
            logger.debug("dropped a result for host %d, which is no longer monitored", target.id)
            return

        if result.is_reply:
            transition = self._tracker.record_reply(target.id, at=sent_at, rtt_ms=result.rtt_ms)
        else:
            transition = self._tracker.record_failure(target.id, at=sent_at)

        self._writer.submit(
            PendingResult(
                host_id=target.id,
                sent_at=sent_at,
                outcome=result.outcome.value,
                rtt_ms=result.rtt_ms,
                error=result.error,
            )
        )

        if transition is not None and self._recorder is not None:
            self._recorder.submit(transition)

        delay = (
            self._config.retry_seconds
            if self._tracker.should_retry_soon(target.id)
            else self._config.interval_seconds
        )
        self._scheduler.schedule(target.id, now=self._clock(), delay_seconds=delay)


__all__ = ["DEFAULT_RETRY_SECONDS", "DEFAULT_WORKERS", "EngineConfig", "MonitorEngine"]
