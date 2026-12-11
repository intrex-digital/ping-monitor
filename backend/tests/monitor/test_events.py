"""Tests for up and down event recording."""

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from app.monitor.events import EventIntent, EventKind, EventRecorder, load_open_hosts
from app.monitor.state import HostState, Transition

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


class Collector:
    """A persister that records the intents it was asked to write."""

    def __init__(self, *, fail: bool = False) -> None:
        self.intents: list[EventIntent] = []
        self.fail = fail

    async def __call__(self, batch: Sequence[EventIntent]) -> int:
        if self.fail:
            raise RuntimeError("the database is stopped")
        self.intents.extend(batch)
        return len(batch)

    def kinds(self) -> list[tuple[EventKind, int]]:
        return [(intent.kind, intent.host_id) for intent in self.intents]


def going_down(host_id: int = 1) -> Transition:
    return Transition(host_id, HostState.SUSPECT, HostState.DOWN, NOW)


def recovering(host_id: int = 1) -> Transition:
    return Transition(host_id, HostState.DOWN, HostState.UP, NOW)


async def test_a_host_going_down_opens_one_event() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(going_down())
    await recorder.flush()

    assert persist.kinds() == [(EventKind.OPEN, 1)]
    assert recorder.open_hosts == {1}


async def test_a_second_down_transition_does_not_open_a_second_event() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(going_down())
    recorder.submit(going_down())
    await recorder.flush()

    assert persist.kinds() == [(EventKind.OPEN, 1)]


async def test_recovery_closes_the_event() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)
    recorder.submit(going_down())

    recorder.submit(recovering())
    await recorder.flush()

    assert persist.kinds() == [(EventKind.OPEN, 1), (EventKind.CLOSE, 1)]
    assert recorder.open_hosts == frozenset()


async def test_a_reply_to_a_host_that_was_only_suspect_records_nothing() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(Transition(1, HostState.SUSPECT, HostState.UP, NOW))
    await recorder.flush()

    assert persist.intents == []


async def test_becoming_suspect_is_not_an_event() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(Transition(1, HostState.UP, HostState.SUSPECT, NOW))
    await recorder.flush()

    assert persist.intents == []


async def test_pausing_is_not_an_outage() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(Transition(1, HostState.UP, HostState.PAUSED, NOW))
    recorder.submit(Transition(1, HostState.PAUSED, HostState.UP, NOW))
    await recorder.flush()

    assert persist.intents == []


async def test_a_failed_write_keeps_the_event_queued() -> None:
    persist = Collector(fail=True)
    recorder = EventRecorder(persist)

    recorder.submit(going_down())
    written = await recorder.flush()

    assert written == 0
    assert recorder.pending == 1
    assert recorder.write_failures == 1

    persist.fail = False
    assert await recorder.flush() == 1
    assert persist.kinds() == [(EventKind.OPEN, 1)]


async def test_an_outage_loaded_at_start_up_is_not_opened_again() -> None:
    # This is the restart case: the host went down before the service restarted, so the event is
    # already open in the database and must be closed rather than duplicated.
    persist = Collector()
    recorder = EventRecorder(persist, open_hosts=[1])

    recorder.submit(going_down())
    recorder.submit(recovering())
    await recorder.flush()

    assert persist.kinds() == [(EventKind.CLOSE, 1)]
    assert recorder.open_hosts == frozenset()


async def test_each_host_is_tracked_separately() -> None:
    persist = Collector()
    recorder = EventRecorder(persist)

    recorder.submit(going_down(1))
    recorder.submit(going_down(2))
    await recorder.flush()

    assert persist.kinds() == [(EventKind.OPEN, 1), (EventKind.OPEN, 2)]
    assert recorder.open_hosts == {1, 2}


@pytest.mark.integration
async def test_open_events_are_loaded_from_the_database(database_url: str) -> None:
    from app.core.database import create_engine, create_session_factory, session_scope
    from app.repositories import HostRepository, StatusEventRepository

    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as setup:
            host = await HostRepository(setup).add(name="events", address="10.9.9.8")
            await StatusEventRepository(setup).open(host.id, down_at=datetime.now(UTC))

        loaded = await load_open_hosts(factory)

        assert host.id in loaded

        async with session_scope(factory) as cleanup:
            await HostRepository(cleanup).delete(host.id)
    finally:
        await engine.dispose()
