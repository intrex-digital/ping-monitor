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


class FakeProbe:
    """A probe executor that records how many calls overlap."""

    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self.calls = 0
        self.records: list[tuple[str, str, int | None, int, int]] = []
        self._lock = threading.Lock()

    def probe(
        self,
        address: str,
        *,
        protocol: str = "icmp",
        port: int | None = None,
        timeout_ms: int = 1000,
        payload_bytes: int = 56,
    ) -> PingResult:
        with self._lock:
            self.calls += 1
            self.records.append((address, protocol, port, timeout_ms, payload_bytes))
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
    probe = FakeProbe()
    leases = FakeLeases()
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        probe=probe,
        leases=leases,
        on_result=collect,
        concurrency=2,
        tick_seconds=0.01,
    )

    results = await worker.run_once(now=10.0)

    assert len(results) == 4
    assert len(outcomes) == 4
    assert probe.calls == 4
    assert probe.max_active <= 2
    assert len(leases.released) == 4
    assert all(outcome.result.is_reply for outcome in results)
    assert scheduler.due(now=10.0) == []


async def test_the_worker_passes_protocol_port_timeout_and_payload() -> None:
    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets(
        [
            ProbeTarget(
                id=9,
                name="https",
                address="example.test",
                interval_ms=1000,
                timeout_ms=250,
                protocol="tcp",
                port=443,
                payload_bytes=12,
            )
        ],
        now=0.0,
    )
    probe = FakeProbe()

    async def collect(_outcome: ProbeOutcome) -> None:
        return

    worker = LocalProbeWorker(
        scheduler=scheduler,
        probe=probe,
        leases=FakeLeases(),
        on_result=collect,
    )
    await worker.run_once(now=1.0)

    assert probe.records == [("example.test", "tcp", 443, 250, 12)]


async def test_a_lease_conflict_defers_without_delivering_a_result() -> None:
    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(1)], now=0.0)
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        probe=FakeProbe(),
        leases=FakeLeases(acquired=False),
        on_result=collect,
    )

    results = await worker.run_once(now=1.0)

    assert results == []
    assert outcomes == []
    assert scheduler.due_count() == 1


async def test_a_broken_probe_becomes_an_error_result() -> None:
    class BrokenProbe:
        def probe(self, address: str, **_kwargs: object) -> PingResult:
            raise RuntimeError("socket broke")

    scheduler = ProbeScheduler(jitter=lambda _id, _round: 0.0)
    scheduler.set_targets([make_target(1)], now=0.0)
    outcomes: list[ProbeOutcome] = []

    async def collect(outcome: ProbeOutcome) -> None:
        outcomes.append(outcome)

    worker = LocalProbeWorker(
        scheduler=scheduler,
        probe=BrokenProbe(),  # type: ignore[arg-type]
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
        probe=FakeProbe(),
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
    async def collect(_outcome: ProbeOutcome) -> None:
        return

    with pytest.raises(ValueError, match="at least 1"):
        LocalProbeWorker(
            scheduler=ProbeScheduler(),
            probe=FakeProbe(),
            leases=FakeLeases(),
            on_result=collect,
            concurrency=concurrency,
        )
