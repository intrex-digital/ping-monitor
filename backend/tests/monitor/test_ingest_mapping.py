"""Pure tests for ingestion mapping and the bounded queue."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from app.monitor.ingest import IngestedSample, IngestionWriter
from app.monitor.probe_scheduler import ProbeTarget
from app.monitor.probe_worker import ProbeOutcome
from app.network.results import PingResult


def _outcome(result: PingResult, target_id: int = 1) -> ProbeOutcome:
    now = datetime.now(UTC)
    return ProbeOutcome(
        target=ProbeTarget(
            id=target_id,
            name=f"t{target_id}",
            address="10.0.0.1",
            interval_ms=1000,
        ),
        result=result,
        started_at=now,
        finished_at=now,
    )


def test_reply_maps_to_ok_with_microseconds_and_dns_time() -> None:
    result = replace(PingResult.reply(5.5), dns_lookup_us=1234)
    sample = IngestedSample.from_outcome(_outcome(result))

    assert sample.status == 0
    assert sample.rtt_us == 5500
    assert sample.dns_lookup_us == 1234
    assert sample.error_detail is None


def test_timeout_and_error_map_to_non_ok() -> None:
    timeout = IngestedSample.from_outcome(_outcome(PingResult.timeout()))
    error = IngestedSample.from_outcome(_outcome(PingResult.failed("no route")))

    assert (timeout.status, timeout.rtt_us) == (1, None)
    assert (error.status, error.rtt_us) == (2, None)
    assert error.error_detail == "no route"


def test_writer_queue_drops_the_oldest_when_full() -> None:
    writer = IngestionWriter(None, queue_capacity=2, batch_size=2)  # type: ignore[arg-type]

    for index in range(3):
        writer.enqueue(_outcome(PingResult.reply(1.0), target_id=index + 1))

    assert len(writer) == 2
    assert writer.dropped == 1
