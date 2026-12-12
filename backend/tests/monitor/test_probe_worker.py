"""The local worker: bounded concurrency, lease handling and result delivery."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid

import pytest

from app.monitor.leases import LeaseHandle
from app.monitor.probe_scheduler import ProbeScheduler, ProbeTarget
from app.monitor.probe_worker import LocalProbeWorker, ProbeOutcome
from app.network.results import PingResult


class FakePinger:
    """A pinger that records how many calls overlap."""

    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.calls = 0
        self._lock = threading.Lock()

    def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None) -> PingResult:
        with self._lock:
            self.calls += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(0.03)
        with self._lock:
            self.active -= 1
        return PingResult.reply(4.0, address=address)


class FakeLeases:
    def __init__(self, acquired: bool = True) -> None:
        self._acquired = acquired
        self.released: list[LeaseHandle] = []

    async def acquire(
        self, target_id: int, *, ttl_seconds: float | None = None
    ) -> LeaseHandle | None:
        if not self._acquired:
            return None
        return LeaseHandle(target_id, uuid.uuid4())

    async def release(self, lease: LeaseHandle) -> None:
        self.released.append(lease)


def make_target(target_id: int) -> ProbeTarget:
    return ProbeTarget(
        id=target_id,
        name=f"t{target_id}",
        address=f"10.0.0.{target_id}",
        interval_ms=1000,
    )


async def test_run_once_probes_every_due_target_with_bounded_concurrency() -> None:
    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(index) for index in range(1, 5)], now=0.0)
    pinger = FakePinger()
    leases = FakeLeases()
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        pinger=pinger,
        leases=leases,
        on_result=collect,
        concurrency=2,
        tick_seconds=0.01,
    )

    results = await worker.run_once(now=10.0)

    assert len(results) == 4
    assert len(outcomes) == 4
    assert pinger.calls == 4
    assert pinger.max_active <= 2
    assert len(leases.released) == 4
    assert all(outcome.result.is_reply for outcome in results)
    assert scheduler.due(now=10.0) == []


async def test_a_lease_conflict_defers_without_delivering_a_result() -> None:
    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(1)], now=0.0)
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        pinger=FakePinger(),
        leases=FakeLeases(acquired=False),
        on_result=collect,
    )

    results = await worker.run_once(now=1.0)

    assert results == []
    assert outcomes == []
    assert scheduler.due_count() == 1


async def test_a_broken_pinger_becomes_an_error_result() -> None:
    class BrokenPinger:
        def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None):
            raise RuntimeError("socket broke")

    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(1)], now=0.0)
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        pinger=BrokenPinger(),  # type: ignore[arg-type]
        leases=FakeLeases(),
        on_result=collect,
    )

    await worker.run_once(now=1.0)

    assert len(outcomes) == 1
    assert outcomes[0].result.outcome == "error"


async def test_the_run_loop_stops_cleanly() -> None:
    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(1)], now=0.0)
    stop = asyncio.Event()

    async def collect(_outcome: ProbeOutcome) -> None:
        return

    worker = LocalProbeWorker(
        scheduler=scheduler,
        pinger=FakePinger(),
        leases=FakeLeases(),
        on_result=collect,
        tick_seconds=0.01,
    )
    task = asyncio.create_task(worker.run(stop))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, timeout=1.0)

    assert task.done()


@pytest.mark.parametrize("concurrency", [0, -1])
def test_concurrency_must_be_positive(concurrency: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        LocalProbeWorker(
            scheduler=ProbeScheduler(),
            pinger=FakePinger(),
            leases=FakeLeases(),
            on_result=lambda _outcome: None,  # type: ignore[arg-type]
            concurrency=concurrency,
        )
