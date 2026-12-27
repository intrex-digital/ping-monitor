"""Tests for the batch writer and its outage buffer."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.monitor.writer import BatchWriter, PendingResult, repository_persister

NOW = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)


def make_result(host_id: int = 1) -> PendingResult:
    return PendingResult(host_id=host_id, sent_at=NOW, outcome="reply", rtt_ms=5.0)


class Collector:
    """A persister that records what it was asked to write and can be made to fail."""

    def __init__(self) -> None:
        self.batches: list[list[PendingResult]] = []
        self.fail = False

    async def __call__(self, batch: Sequence[PendingResult]) -> int:
        if self.fail:
            raise RuntimeError("the database is stopped")
        self.batches.append(list(batch))
        return len(batch)

    @property
    def written(self) -> int:
        return sum(len(batch) for batch in self.batches)


async def test_a_buffered_result_is_written_on_the_next_flush() -> None:
    persist = Collector()
    writer = BatchWriter(persist)
    writer.submit(make_result())

    written = await writer.flush()

    assert written == 1
    assert persist.written == 1
    assert writer.pending == 0


async def test_flushing_an_empty_buffer_does_nothing() -> None:
    persist = Collector()
    writer = BatchWriter(persist)

    assert await writer.flush() == 0
    assert persist.batches == []


async def test_a_failed_write_keeps_the_results_for_the_next_attempt() -> None:
    persist = Collector()
    persist.fail = True
    writer = BatchWriter(persist)
    writer.submit(make_result())
    writer.submit(make_result())

    written = await writer.flush()

    assert written == 0
    assert writer.pending == 2, "nothing may be lost when the database is down"
    assert writer.write_failures == 1


async def test_the_results_are_written_once_the_database_comes_back() -> None:
    persist = Collector()
    persist.fail = True
    writer = BatchWriter(persist)
    writer.submit(make_result())
    await writer.flush()

    persist.fail = False
    written = await writer.flush()

    assert written == 1
    assert writer.pending == 0
    assert writer.write_failures == 0


async def test_pinging_keeps_producing_results_while_writes_fail() -> None:
    persist = Collector()
    persist.fail = True
    writer = BatchWriter(persist)

    for host_id in range(10):
        writer.submit(make_result(host_id))
        await writer.flush()

    assert writer.pending == 10
    assert writer.dropped == 0, "a hundred results is nothing against the buffer limit"


async def test_the_buffer_drops_the_oldest_results_once_it_is_full() -> None:
    persist = Collector()
    writer = BatchWriter(persist, max_buffer=3)

    for host_id in range(5):
        writer.submit(make_result(host_id))

    assert writer.pending == 3
    assert writer.dropped == 2

    await writer.flush()
    assert [result.host_id for result in persist.batches[0]] == [2, 3, 4]


async def test_large_batches_are_written_in_chunks() -> None:
    persist = Collector()
    writer = BatchWriter(persist, batch_size=10)
    for host_id in range(25):
        writer.submit(make_result(host_id))

    written = await writer.flush()

    assert written == 25
    assert [len(batch) for batch in persist.batches] == [10, 10, 5]


async def test_a_partial_failure_keeps_only_the_unwritten_results() -> None:
    written_first: list[int] = []

    async def persist(batch: Sequence[PendingResult]) -> int:
        if written_first:
            raise RuntimeError("the database went away")
        written_first.append(len(batch))
        return len(batch)

    writer = BatchWriter(persist, batch_size=2)
    for host_id in range(5):
        writer.submit(make_result(host_id))

    written = await writer.flush()

    assert written == 2
    assert writer.pending == 3


async def test_the_run_loop_flushes_until_it_is_stopped() -> None:
    persist = Collector()
    writer = BatchWriter(persist)
    stop = asyncio.Event()
    writer.submit(make_result())

    task = asyncio.create_task(writer.run(stop, interval_seconds=0.01))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, timeout=5)

    assert persist.written == 1


def test_a_buffer_limit_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="buffer limit"):
        BatchWriter(Collector(), max_buffer=0)


async def test_results_for_a_deleted_host_are_dropped_from_the_buffer() -> None:
    persist = Collector()
    writer = BatchWriter(persist)
    writer.submit(make_result(host_id=1))
    writer.submit(make_result(host_id=2))
    writer.submit(make_result(host_id=1))

    removed = writer.discard_host(1)
    await writer.flush()

    assert removed == 2
    assert [result.host_id for result in persist.batches[0]] == [2]


def test_a_batch_size_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="batch size"):
        BatchWriter(Collector(), batch_size=0)


@pytest.mark.integration
async def test_results_reach_the_database_through_the_repository(
    session: AsyncSession, database_url: str
) -> None:
    from app.core.database import create_engine, create_session_factory, session_scope
    from app.repositories import HostRepository, PingResultRepository

    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as write_session:
            host = await HostRepository(write_session).add(name="writer", address="10.9.9.9")

        writer = BatchWriter(repository_persister(factory))
        writer.submit(PendingResult(host.id, NOW, "reply", rtt_ms=7.0))
        writer.submit(PendingResult(host.id, NOW, "timeout"))

        assert await writer.flush() == 2

        async with session_scope(factory) as read_session:
            sent, received = await PingResultRepository(read_session).count_between(
                host.id, start=NOW.replace(hour=11), end=NOW.replace(hour=13)
            )
        assert (sent, received) == (2, 1)

        async with session_scope(factory) as cleanup_session:
            await HostRepository(cleanup_session).delete(host.id)
    finally:
        await engine.dispose()
