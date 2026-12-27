"""Tests for the v2 TargetProbeRunner orchestrator."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models import ProbeSample, ProbeWorker, Target, TargetState
from app.monitor.probe_scheduler import ProbeTarget
from app.monitor.target_runner import TargetProbeRunner


class _FakeSession:
    def __init__(
        self,
        *,
        worker: ProbeWorker | None,
        targets: list[Target],
        samples: list[ProbeSample],
        state: TargetState | None,
    ) -> None:
        self._worker = worker
        self._targets = targets
        self._samples = samples
        self._state = state
        self.added: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)
        if isinstance(obj, TargetState):
            self._state = obj

    async def flush(self) -> None:
        if isinstance(self._worker, ProbeWorker) and getattr(self._worker, "id", None) is None:
            self._worker.id = 1

    async def get(self, model: type[object], pk: object) -> object | None:
        if model is ProbeWorker:
            return self._worker
        if model is TargetState:
            return self._state
        return None

    async def execute(self, stmt: object) -> MagicMock:
        text_sql = str(stmt)
        result = MagicMock()
        if "FROM targets" in text_sql:
            result.scalars.return_value.all.return_value = self._targets
        elif "FROM probe_samples" in text_sql:
            result.scalars.return_value.all.return_value = self._samples
            result.scalar_one_or_none.return_value = self._samples[-1] if self._samples else None
        elif "FROM probe_workers" in text_sql:
            result.scalar_one_or_none.return_value = self._worker
        else:
            result.scalars.return_value.all.return_value = []
            result.scalar_one_or_none.return_value = None
        return result


@pytest.mark.asyncio
async def test_evaluate_once_syncs_target_state_from_samples_without_rules() -> None:
    now = datetime.now(UTC)
    worker = ProbeWorker(name="local", region_or_site="local", status="active")
    worker.id = 1
    target = Target(
        id=42,
        name="MOGBAZAR-HM-GW",
        host_or_ip="192.0.2.1",
        protocol="icmp",
        interval_ms=5000,
        timeout_ms=1000,
        payload_bytes=56,
        enabled=True,
    )
    samples = [
        ProbeSample(
            target_id=42,
            worker_id=1,
            ts=now - timedelta(seconds=5),
            status=0,
            rtt_us=12400,
        )
    ]
    fake_session = _FakeSession(worker=worker, targets=[target], samples=samples, state=None)

    class _SessionCtx:
        async def __aenter__(self) -> _FakeSession:
            return fake_session

        async def __aexit__(self, *args: object) -> None:
            return None

    runner = TargetProbeRunner(session_factory=MagicMock())
    fake_report = MagicMock(rules=0)

    with (
        patch("app.monitor.target_runner.session_scope", return_value=_SessionCtx()),
        patch.object(runner._evaluator, "evaluate", new=AsyncMock(return_value=fake_report)),
    ):
        await runner.evaluate_once()

    assert fake_session._state is not None
    assert fake_session._state.target_id == 42
    assert fake_session._state.health_state == "up"
    assert fake_session._state.last_rtt_us == 12400
    assert fake_session._state.current_loss_streak == 0


@pytest.mark.asyncio
async def test_reload_updates_scheduler_when_running() -> None:
    runner = TargetProbeRunner(session_factory=MagicMock())
    runner._running = True
    loaded = [
        ProbeTarget(
            id=7,
            name="MOGBAZAR-HM-GW",
            address="192.0.2.1",
            interval_ms=5000,
            timeout_ms=1000,
        )
    ]
    with (
        patch("app.monitor.target_runner.load_probe_targets", new=AsyncMock(return_value=loaded)),
        patch.object(runner, "_load_legacy_target_ids", new=AsyncMock()),
    ):
        count = await runner.reload()

    assert count == 1
    assert runner.scheduled_targets == 1


@pytest.mark.asyncio
async def test_start_and_stop_runs_local_probe_worker_cleanly() -> None:
    runner = TargetProbeRunner(session_factory=MagicMock(), eval_interval_seconds=60.0)
    with (
        patch.object(runner, "_ensure_local_worker", new=AsyncMock(return_value=1)),
        patch("app.monitor.target_runner.load_probe_targets", new=AsyncMock(return_value=[])),
        patch.object(runner, "_load_status_totals", new=AsyncMock()),
        patch.object(runner._writer, "start", new=AsyncMock()),
        patch.object(runner._writer, "stop", new=AsyncMock()),
        patch.object(runner, "evaluate_once", new=AsyncMock()),
    ):
        await runner.start()
        assert runner.running is True
        assert runner._worker_task is not None
        await runner.stop()
        assert runner.running is False
