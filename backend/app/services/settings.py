"""The adjustable settings, and applying them to the running engine.

The values live in the settings table so they survive a restart, and a change is pushed into the
engine immediately, which is what the Settings screen promises.
"""

from dataclasses import dataclass
from typing import Any, Final, Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories import SettingRepository

#: The values the Settings screen edits, with the defaults from ARCHITECTURE.md and DESIGN.md.
DEFAULTS: Final[dict[str, Any]] = {
    "interval_seconds": 5.0,
    "retry_seconds": 2.0,
    "timeout_ms": 1000,
    "failure_threshold": 3,
    "warning_latency_ms": 150,
    "warning_loss_percent": 2.0,
}


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the Settings screen can change."""

    interval_seconds: float
    retry_seconds: float
    timeout_ms: int
    failure_threshold: int
    warning_latency_ms: int
    warning_loss_percent: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "interval_seconds": self.interval_seconds,
            "retry_seconds": self.retry_seconds,
            "timeout_ms": self.timeout_ms,
            "failure_threshold": self.failure_threshold,
            "warning_latency_ms": self.warning_latency_ms,
            "warning_loss_percent": self.warning_loss_percent,
        }


class SettingsApplier(Protocol):
    """What the settings service needs from the running engine."""

    def apply_settings(
        self,
        *,
        interval_seconds: float,
        retry_seconds: float,
        timeout_ms: int,
        failure_threshold: int,
    ) -> None:
        """Take effect without a restart."""
        ...


def _settings_from(values: dict[str, Any]) -> Settings:
    return Settings(
        interval_seconds=float(values["interval_seconds"]),
        retry_seconds=float(values["retry_seconds"]),
        timeout_ms=int(values["timeout_ms"]),
        failure_threshold=int(values["failure_threshold"]),
        warning_latency_ms=int(values["warning_latency_ms"]),
        warning_loss_percent=float(values["warning_loss_percent"]),
    )


class SettingsService:
    """Reads, writes and applies the settings."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        runner: SettingsApplier | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._runner = runner

    async def read(self) -> Settings:
        """The stored settings, with the defaults filling any gap."""
        async with session_scope(self._session_factory) as session:
            stored = await SettingRepository(session).all()

        return _settings_from({**DEFAULTS, **stored})

    async def update(self, changes: Settings) -> Settings:
        """Store the settings and apply them to the running engine."""
        async with session_scope(self._session_factory) as session:
            repository = SettingRepository(session)
            for key, value in changes.as_dict().items():
                await repository.set(key, value)

        if self._runner is not None:
            self._runner.apply_settings(
                interval_seconds=changes.interval_seconds,
                retry_seconds=changes.retry_seconds,
                timeout_ms=changes.timeout_ms,
                failure_threshold=changes.failure_threshold,
            )

        return changes


__all__ = ["DEFAULTS", "Settings", "SettingsApplier", "SettingsService"]
