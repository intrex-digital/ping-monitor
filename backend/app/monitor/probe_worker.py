"""The local probe worker.

The worker takes due targets from the scheduler, acquires a lease, runs the probe off the event
loop, hands the result to a callback, releases the lease and schedules the next round. It
deliberately does not write the database: ingestion is TASK-067 and the callback is the seam for it.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.monitor.leases import LeaseHandle
from app.monitor.probe_scheduler import ProbeScheduler, ProbeTarget
from app.network.probes import HostProbe
from app.network.results import PingResult

logger = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 256
DEFAULT_TICK_SECONDS = 0.25


class LeaseProvider(Protocol):
    """What the worker needs from the lease manager."""

    async def acquire(
        self, target_id: int, *, ttl_seconds: float | None = None
    ) -> LeaseHandle | None: ...

    async def release(self, lease: LeaseHandle) -> None: ...


@dataclass(frozen=True, slots=True)
class ProbeOutcome:
    """One completed probe, ready for the ingestion seam."""

    target: ProbeTarget
    result: PingResult
    started_at: datetime
    finished_at: datetime
    worker_id: int = 1


ResultSink = Callable[[ProbeOutcome], Awaitable[None]]


class LocalProbeWorker:
    """One in-process worker with a bounded number of probes in flight."""

    def __init__(
        self,
        *,
        scheduler: ProbeScheduler,
        probe: HostProbe,
        leases: LeaseProvider,
        on_result: ResultSink,
        worker_id: int = 1,
        concurrency: int = DEFAULT_CONCURRENCY,
        tick_seconds: float = DEFAULT_TICK_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if concurrency < 1:
            raise ValueError("the concurrency must be at least 1")
        if tick_seconds <= 0:
            raise ValueError("the tick must be positive")

        self._scheduler = scheduler
        self._probe_executor = probe
        self._leases = leases
        self._on_result = on_result
        self._worker_id = worker_id
        self._concurrency = concurrency
        self._tick_seconds = tick_seconds
        self._clock = clock
        self._semaphore = asyncio.Semaphore(concurrency)
        self._in_flight = 0

    @property
    def concurrency(self) -> int:
        return self._concurrency

    @property
    def in_flight(self) -> int:
        return self._in_flight

    async def run(self, stop: asyncio.Event) -> None:
        """Dispatch due targets until `stop` is set."""
        tasks: set[asyncio.Task[ProbeOutcome | None]] = set()
        try:
            while not stop.is_set():
                capacity = self._concurrency - len(tasks)
                if capacity > 0:
                    for target in self._scheduler.due(self._clock(), limit=capacity):
                        tasks.add(asyncio.create_task(self._probe(target)))
                    self._in_flight = len(tasks)

                if tasks:
                    done, pending = await asyncio.wait(
                        tasks,
                        timeout=self._tick_seconds,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in done:
                        with contextlib.suppress(Exception):
                            task.result()
                    tasks = set(pending)
                    self._in_flight = len(tasks)
                else:
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(stop.wait(), timeout=self._tick_seconds)
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            self._in_flight = 0

    async def run_once(self, *, now: float | None = None) -> list[ProbeOutcome]:
        """Probe every due target in bounded batches and wait; used by smoke tests."""
        moment = self._clock() if now is None else now
        outcomes: list[ProbeOutcome] = []
        while True:
            targets = self._scheduler.due(moment, limit=self._concurrency)
            if not targets:
                return outcomes
            results = await asyncio.gather(*(self._probe(target) for target in targets))
            outcomes.extend(outcome for outcome in results if outcome is not None)

    async def _probe(self, target: ProbeTarget) -> ProbeOutcome | None:
        async with self._semaphore:
            lease = await self._leases.acquire(
                target.id,
                ttl_seconds=max(5.0, target.timeout_seconds + 5.0),
            )
            if lease is None:
                # Another worker owns the target. Check again shortly; this is not a result.
                self._scheduler.defer(
                    target.id,
                    now=self._clock(),
                    seconds=min(target.interval_seconds, 1.0),
                )
                return None

            started_at = datetime.now(UTC)
            result: PingResult
            try:
                result = await asyncio.to_thread(
                    self._probe_executor.probe,
                    target.address,
                    protocol=target.protocol,
                    port=target.port,
                    timeout_ms=target.timeout_ms,
                    payload_bytes=target.payload_bytes,
                )
            except Exception as error:  # a broken pinger must not kill the worker
                logger.exception("probe for %s raised", target.label())
                result = PingResult.failed(f"the probe raised {error!r}")

            finished_at = datetime.now(UTC)
            outcome = ProbeOutcome(
                target=target,
                result=result,
                started_at=started_at,
                finished_at=finished_at,
                worker_id=self._worker_id,
            )
            try:
                await self._on_result(outcome)
            except Exception:
                logger.exception("the probe result sink failed for %s", target.label())
            finally:
                self._scheduler.finish(
                    target.id,
                    now=self._clock(),
                    failed=not result.is_reply,
                )
                try:
                    await self._leases.release(lease)
                except Exception:
                    logger.exception("could not release the lease for %s", target.label())
            return outcome


__all__ = [
    "DEFAULT_CONCURRENCY",
    "DEFAULT_TICK_SECONDS",
    "LeaseProvider",
    "LocalProbeWorker",
    "ProbeOutcome",
    "ResultSink",
]
