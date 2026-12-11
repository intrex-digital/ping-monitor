"""Integration tests for the settings repository."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import SettingRepository

pytestmark = pytest.mark.integration


async def test_a_value_round_trips(session: AsyncSession) -> None:
    settings = SettingRepository(session)

    await settings.set("interval_seconds", 5)

    assert await settings.get("interval_seconds") == 5


async def test_an_unset_key_is_none(session: AsyncSession) -> None:
    assert await SettingRepository(session).get("missing") is None


async def test_setting_the_same_key_twice_replaces_the_value(session: AsyncSession) -> None:
    settings = SettingRepository(session)

    await settings.set("latency_warning_ms", 150)
    await settings.set("latency_warning_ms", 200)

    assert await settings.get("latency_warning_ms") == 200


async def test_structured_values_survive(session: AsyncSession) -> None:
    settings = SettingRepository(session)
    thresholds = {"latency_ms": 150, "loss_percent": 2.0}

    await settings.set("warning", thresholds)

    assert await settings.get("warning") == thresholds


async def test_all_returns_every_setting(session: AsyncSession) -> None:
    settings = SettingRepository(session)
    await settings.set("interval_seconds", 5)
    await settings.set("timeout_ms", 1000)

    assert await settings.all() == {"interval_seconds": 5, "timeout_ms": 1000}


async def test_delete_removes_a_setting(session: AsyncSession) -> None:
    settings = SettingRepository(session)
    await settings.set("timeout_ms", 1000)

    assert await settings.delete("timeout_ms") is True
    assert await settings.get("timeout_ms") is None
    assert await settings.delete("timeout_ms") is False
