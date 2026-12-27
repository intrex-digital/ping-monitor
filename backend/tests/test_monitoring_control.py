"""Tests for runtime monitoring engine start/stop endpoints and runner disposal control."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import SESSION_COOKIE
from app.main import create_app
from app.models import User
from app.monitor.runner import EngineRunner
from app.services.auth import SessionGrant
from app.services.settings import Settings


class FakeAuthenticator:
    def __init__(self) -> None:
        self._user = User(id=1, username="admin", password_hash="unused")

    async def login(
        self,
        password: str,
        *,
        username: str | None = None,
        totp_code: str | None = None,
    ) -> SessionGrant:
        raise AssertionError(f"unexpected login call: {password}, {username}, {totp_code}")

    async def resolve(self, token: str) -> User | None:
        return self._user if token == "admin-session" else None

    async def logout(self, token: str) -> bool:
        _ = token
        return True


class FakeSettingsService:
    async def read(self) -> Settings:
        return Settings(
            interval_seconds=10.0,
            retry_seconds=3.0,
            timeout_ms=1500,
            failure_threshold=4,
            warning_latency_ms=120,
            warning_loss_percent=1.5,
        )


class FakeRunner:
    def __init__(self) -> None:
        self.is_running = True
        self.state = "running"
        self.scheduled_hosts = 3
        self.last_error: str | None = None
        self.start_calls = 0
        self.stop_calls: list[bool] = []
        self.applied_settings: list[dict[str, Any]] = []

    async def start(self) -> None:
        self.start_calls += 1
        self.is_running = True
        self.state = "running"

    async def stop(self, *, dispose_db: bool = True) -> None:
        self.stop_calls.append(dispose_db)
        self.is_running = False
        self.state = "stopped"

    def apply_settings(self, **kwargs: Any) -> None:
        self.applied_settings.append(kwargs)


def test_monitoring_status_start_and_stop_routes(caplog: pytest.LogCaptureFixture) -> None:
    runner = FakeRunner()
    app = create_app(
        FakeAuthenticator(),
        runner=runner,  # type: ignore[arg-type]
        settings_service=FakeSettingsService(),  # type: ignore[arg-type]
    )

    with (
        caplog.at_level(logging.INFO, logger="pulsemonitor.audit"),
        TestClient(app, base_url="https://testserver") as client,
    ):
        client.cookies.set(SESSION_COOKIE, "admin-session")

        initial = client.get("/api/monitoring/status")
        assert initial.status_code == 200
        assert initial.json() == {
            "running": True,
            "state": "running",
            "hosts": 3,
            "last_error": None,
        }

        stopped = client.post("/api/monitoring/stop")
        assert stopped.status_code == 200
        assert stopped.json() == {
            "running": False,
            "state": "stopped",
            "hosts": 3,
            "last_error": None,
        }
        assert runner.stop_calls == [False]

        started = client.post("/api/monitoring/start")
        assert started.status_code == 200
        assert started.json() == {
            "running": True,
            "state": "running",
            "hosts": 3,
            "last_error": None,
        }
        assert runner.start_calls >= 2
        assert runner.applied_settings[-1] == {
            "interval_seconds": 10.0,
            "retry_seconds": 3.0,
            "timeout_ms": 1500,
            "failure_threshold": 4,
        }

    messages = [record.getMessage() for record in caplog.records]
    assert any("monitoring.stopped" in msg for msg in messages)
    assert any("monitoring.started" in msg for msg in messages)


@pytest.mark.asyncio
async def test_runner_stop_skips_engine_disposal_when_requested() -> None:
    runner = EngineRunner(session_factory=async_sessionmaker(class_=AsyncSession))

    with patch("app.monitor.runner.dispose_engine", new=AsyncMock()) as dispose_mock:
        await runner.stop(dispose_db=False)
        dispose_mock.assert_not_awaited()

        await runner.stop()
        dispose_mock.assert_awaited_once()
