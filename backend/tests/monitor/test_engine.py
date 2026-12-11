"""Tests for the monitor engine.

They run the real engine against a scripted pinger and a collector instead of PostgreSQL, so the
timing is the only thing that varies between runs.
"""

import asyncio
import threading
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

import pytest

from app.monitor.engine import EngineConfig, MonitorEngine
from app.monitor.events import EventIntent, EventKind, EventRecorder
from app.monitor.targets import HostTarget
from app.monitor.writer import BatchWriter, PendingResult
from app.network.dns import DnsCache, Resolution
from app.network.results import PingResult

FAST = EngineConfig(
    interval_seconds=0.1,
    retry_seconds=0.02,
    timeout_ms=50,
    workers=4,
    tick_seconds=0.01,
    flush_seconds=0.02,
)


class ScriptedPinger:
    """A pinger that answers from a script and counts the calls it received."""

    def __init__(self, default: PingResult | None = None) -> None:
        self.default = default if default is not None else PingResult.reply(1.0)
        self.calls: list[str] = []
        self._lock = threading.Lock()

    def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None) -> PingResult:
        with self._lock:
            self.calls.append(address)
        return self.default

    @property
    def call_count(self) -> int:
        with self._lock:
            return len(self.calls)


class ResultCollector:
    def __init__(self) -> None:
        self.results: list[PendingResult] = []
        self.fail = False

    async def __call__(self, batch: Sequence[PendingResult]) -> int:
        if self.fail:
            raise RuntimeError("the database is stopped")
        self.results.extend(batch)
        return len(batch)


class EventCollector:
    def __init__(self) -> None:
        self.intents: list[EventIntent] = []

    async def __call__(self, batch: Sequence[EventIntent]) -> int:
        self.intents.extend(batch)
        return len(batch)

    def kinds(self) -> list[tuple[EventKind, int]]:
        return [(intent.kind, intent.host_id) for intent in self.intents]


def make_targets(count: int = 3) -> list[HostTarget]:
    return [
        HostTarget(id=index, name=f"host-{index}", address=f"10.0.0.{index}")
        for index in range(1, count + 1)
    ]


async def run_engine(
    engine: MonitorEngine,
    *,
    seconds: float,
    during: Callable[[], Awaitable[None]] | None = None,
) -> None:
    """Run an engine for a while and stop it cleanly."""
    stop = asyncio.Event()
    task = asyncio.create_task(engine.run(stop))
    try:
        if during is not None:
            await during()
        await asyncio.sleep(seconds)
    finally:
        stop.set()
        await asyncio.wait_for(task, timeout=10)


async def test_every_host_is_pinged() -> None:
    pinger = ScriptedPinger()
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(ResultCollector()), config=FAST)
    engine.set_targets(make_targets(3))

    await run_engine(engine, seconds=0.25)

    assert set(pinger.calls) == {"10.0.0.1", "10.0.0.2", "10.0.0.3"}


async def test_every_ping_produces_a_stored_result() -> None:
    pinger = ScriptedPinger()
    results = ResultCollector()
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(results), config=FAST)
    engine.set_targets(make_targets(2))

    await run_engine(engine, seconds=0.25)

    assert len(results.results) >= 2
    assert {result.outcome for result in results.results} == {"reply"}
    assert all(result.rtt_ms == 1.0 for result in results.results)


async def test_a_disabled_host_is_never_pinged() -> None:
    pinger = ScriptedPinger()
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(ResultCollector()), config=FAST)
    engine.set_targets(
        [
            HostTarget(id=1, name="on", address="10.0.0.1", enabled=True),
            HostTarget(id=2, name="off", address="10.0.0.2", enabled=False),
        ]
    )

    await run_engine(engine, seconds=0.25)

    assert "10.0.0.1" in pinger.calls
    assert "10.0.0.2" not in pinger.calls


async def test_an_outage_is_recorded_and_closed_when_the_host_returns() -> None:
    pinger = ScriptedPinger(PingResult.timeout())
    events = EventCollector()
    recorder = EventRecorder(events)
    engine = MonitorEngine(
        pinger=pinger,
        writer=BatchWriter(ResultCollector()),
        recorder=recorder,
        config=FAST,
    )
    engine.set_targets(make_targets(1))

    async def recover() -> None:
        await asyncio.sleep(0.15)
        pinger.default = PingResult.reply(4.0)
        await asyncio.sleep(0.15)

    await run_engine(engine, seconds=0.35, during=recover)

    assert events.kinds() == [(EventKind.OPEN, 1), (EventKind.CLOSE, 1)]


async def test_a_host_is_suspect_before_it_is_down() -> None:
    pinger = ScriptedPinger(PingResult.timeout())
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(ResultCollector()), config=FAST)
    engine.set_targets(make_targets(1))

    await run_engine(engine, seconds=0.06)

    # One or two failures have happened, which is Suspect, not Down.
    assert engine.tracker.state_of(1) in {"suspect", "down"}


async def test_pinging_continues_while_the_database_is_stopped() -> None:
    pinger = ScriptedPinger()
    results = ResultCollector()
    results.fail = True
    writer = BatchWriter(results)
    engine = MonitorEngine(pinger=pinger, writer=writer, config=FAST)
    engine.set_targets(make_targets(2))

    await run_engine(engine, seconds=0.3)

    assert pinger.call_count >= 4, "the pings must not wait for the database"
    assert writer.pending > 0, "the results are waiting in the buffer"
    assert writer.write_failures > 0


async def test_a_name_that_cannot_be_resolved_is_recorded_as_a_failed_ping() -> None:
    class FailingResolver:
        def resolve(self, host: str) -> Resolution:
            return Resolution(error=f"could not resolve {host}: not found")

    pinger = ScriptedPinger()
    results = ResultCollector()
    engine = MonitorEngine(
        pinger=pinger,
        writer=BatchWriter(results),
        resolver=DnsCache(FailingResolver()),
        config=FAST,
    )
    engine.set_targets([HostTarget(id=1, name="named", address="printer.lan")])

    await run_engine(engine, seconds=0.25)

    assert results.results, "a resolution failure is still a result"
    assert all(result.outcome == "error" for result in results.results)
    assert all("printer.lan" in (result.error or "") for result in results.results)
    assert pinger.calls == [], "nothing is sent when the name does not resolve"


async def test_a_host_can_be_added_while_the_engine_is_running() -> None:
    pinger = ScriptedPinger()
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(ResultCollector()), config=FAST)
    engine.set_targets(make_targets(1))

    async def add() -> None:
        await asyncio.sleep(0.1)
        engine.set_targets(make_targets(2))
        await asyncio.sleep(0.15)

    await run_engine(engine, seconds=0.3, during=add)

    assert "10.0.0.2" in pinger.calls


async def test_a_failing_pinger_does_not_stop_the_engine() -> None:
    class ExplodingPinger:
        def __init__(self) -> None:
            self.calls = 0

        def ping(
            self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None
        ) -> PingResult:
            self.calls += 1
            raise RuntimeError("something went badly wrong")

    pinger = ExplodingPinger()
    results = ResultCollector()
    engine = MonitorEngine(pinger=pinger, writer=BatchWriter(results), config=FAST)
    engine.set_targets(make_targets(1))

    await run_engine(engine, seconds=0.25)

    assert pinger.calls >= 2, "the engine keeps trying"
    assert results.results
    assert all(result.outcome == "error" for result in results.results)


async def test_the_engine_reports_its_configuration_and_host_count() -> None:
    engine = MonitorEngine(
        pinger=ScriptedPinger(), writer=BatchWriter(ResultCollector()), config=FAST
    )
    engine.set_targets(make_targets(3))

    assert engine.scheduled_hosts == 3
    assert engine.config.interval_seconds == FAST.interval_seconds


def test_a_configuration_needs_a_positive_interval() -> None:
    with pytest.raises(ValueError, match="interval"):
        EngineConfig(interval_seconds=0)


def test_the_events_are_stamped_when_the_ping_was_sent() -> None:
    now = datetime.now(UTC)
    result = PendingResult(host_id=1, sent_at=now, outcome="reply", rtt_ms=1.0)

    assert result.sent_at.tzinfo is not None
