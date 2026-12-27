"""Persistence tests for the path-diagnostic job queue."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.models import Target
from app.monitor.path_engine import PathHop, PathRun, TcpTiming
from app.network.results import PingResult
from app.services.diagnostics import DiagnosticBusyError, PathDiagnosticsService

pytestmark = pytest.mark.integration


class FakePathEngine:
    async def trace(self, address: str, **kwargs: object) -> PathRun:
        now = datetime.now(UTC)
        return PathRun(
            address=address,
            mode="icmp",
            probes_per_hop=3,
            max_hops=30,
            packet_size=32,
            df=False,
            hops=(
                PathHop(
                    hop_num=1,
                    hop_ips=("10.0.0.1",),
                    hostname="router.local",
                    asn=None,
                    as_org=None,
                    sent_count=3,
                    recv_count=3,
                    loss_pct=0,
                    rtt_min_us=1000,
                    rtt_avg_us=1200,
                    rtt_max_us=1400,
                    jitter_us=200,
                    last_rtt_us=1200,
                    statuses=("IP_TTL_EXPIRED_TRANSIT",),
                ),
            ),
            path_hash="a" * 64,
            reached=True,
            started_at=now,
            finished_at=now + timedelta(seconds=1),
        )

    async def pmtud(self, address: str) -> object:
        raise AssertionError("not used")

    async def tcp_timing(self, address: str, *, port: int, timeout_ms: int) -> object:
        raise AssertionError("not used")


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


class SilentEngine(FakePathEngine):
    async def trace(self, address: str, **kwargs: object) -> PathRun:
        now = datetime.now(UTC)
        return PathRun(
            address=address,
            mode="icmp",
            probes_per_hop=3,
            max_hops=2,
            packet_size=32,
            df=False,
            hops=(
                PathHop(
                    hop_num=1,
                    hop_ips=(),
                    hostname=None,
                    asn=None,
                    as_org=None,
                    sent_count=3,
                    recv_count=0,
                    loss_pct=100,
                    rtt_min_us=None,
                    rtt_avg_us=None,
                    rtt_max_us=None,
                    jitter_us=None,
                    last_rtt_us=None,
                    statuses=("IP_REQ_TIMED_OUT",),
                ),
            ),
            path_hash="c" * 64,
            reached=False,
            started_at=now,
            finished_at=now,
        )

    async def tcp_timing(self, address: str, *, port: int, timeout_ms: int) -> TcpTiming:
        return TcpTiming(
            address=address,
            port=port,
            result=PingResult.reply(12.0, address=address),
        )


async def test_an_mtr_job_persists_run_and_hops(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_scope(factory) as session:
        target = Target(name="path-target", host_or_ip="10.200.0.1")
        session.add(target)
        await session.flush()
        target_id = target.id

    service = PathDiagnosticsService(factory, engine=FakePathEngine())  # type: ignore[arg-type]
    started = await service.start_mtr(target_id, requested_by="tester")

    for _ in range(200):
        job = await service.job(started.job_id)
        if job is not None and job.status == "completed":
            break
        await asyncio.sleep(0.01)

    assert job is not None
    assert job.status == "completed"
    assert job.output_summary is not None
    run_id = job.output_summary["run_id"]

    run, hops = await service.trace(cast(int, run_id))
    assert run is not None
    assert run.path_hash == "a" * 64
    assert len(hops) == 1
    assert str(hops[0].hop_ip) == "10.0.0.1"
    assert hops[0].hop_hostname == "router.local"
    assert hops[0].probable_rate_limit is False

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})
    await service.stop()


async def test_silent_icmp_trace_attaches_tcp_fallback_evidence(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_scope(factory) as session:
        target = Target(name="filtered-target", host_or_ip="10.200.0.4")
        session.add(target)
        await session.flush()
        target_id = target.id

    service = PathDiagnosticsService(factory, engine=SilentEngine())  # type: ignore[arg-type]
    started = await service.start_mtr(target_id, requested_by="tester")
    for _ in range(200):
        job = await service.job(started.job_id)
        if job is not None and job.status == "completed":
            break
        await asyncio.sleep(0.01)

    assert job is not None
    assert job.output_summary is not None
    fallback = job.output_summary["fallback"]
    assert isinstance(fallback, dict)
    assert fallback["kind"] == "tcp"
    assert fallback["port"] == 443
    await service.stop()

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})


async def test_one_active_diagnostic_per_target(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_scope(factory) as session:
        target = Target(name="path-target-2", host_or_ip="10.200.0.2")
        session.add(target)
        await session.flush()
        target_id = target.id

    service = PathDiagnosticsService(factory, engine=FakePathEngine())  # type: ignore[arg-type]
    first = await service.start_mtr(target_id, requested_by="tester")
    assert first.job_id
    with pytest.raises(DiagnosticBusyError, match="already running"):
        await service.start_mtr(target_id, requested_by="tester")
    await service.stop()

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})


async def test_auto_trace_respects_cooldown_and_suppression(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_scope(factory) as session:
        target = Target(name="auto-target", host_or_ip="10.200.0.3")
        session.add(target)
        await session.flush()
        target_id = target.id

    service = PathDiagnosticsService(factory, engine=FakePathEngine())  # type: ignore[arg-type]
    first = await service.maybe_auto_trace(
        target_id, worker_id=1, incident_id=None, reason="consecutive_timeouts"
    )
    assert first is not None
    second = await service.maybe_auto_trace(
        target_id, worker_id=1, incident_id=None, reason="consecutive_timeouts"
    )
    assert second is None
    suppressed = await service.maybe_auto_trace(
        target_id,
        worker_id=1,
        incident_id=None,
        reason="consecutive_timeouts",
        upstream_down=True,
    )
    assert suppressed is None
    await service.stop()

    async with session_scope(factory) as session:
        await session.execute(text("DELETE FROM targets WHERE id = :id"), {"id": target_id})
