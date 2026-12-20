"""Tests for the GitHub release update check and apply service."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from app.services.updates import UpdateService, parse_version_tuple
from app.version import APP_VERSION


def test_parse_version_tuple_handles_v_prefix() -> None:
    assert parse_version_tuple("v1.9.10") == (1, 9, 10)
    assert parse_version_tuple("1.9.11") > parse_version_tuple("v1.9.10")
    assert parse_version_tuple("1.10.0") > parse_version_tuple("1.9.99")


@pytest.mark.asyncio
async def test_check_for_updates_detects_newer_github_release(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    service = UpdateService(repo_root=tmp_path)
    fake_payload = {
        "tag_name": "v99.0.0",
        "name": "PingMonitor v99.0.0",
        "html_url": "https://github.com/intrex-digital/ping-monitor/releases/tag/v99.0.0",
        "published_at": "2026-12-20T12:00:00Z",
        "body": "Major improvements",
        "assets": [
            {
                "name": "PingMonitor-Setup.exe",
                "browser_download_url": "https://example.com/PingMonitor-Setup.exe",
                "size": 123456,
            }
        ],
    }

    with patch.object(service, "_fetch_latest_release_sync", return_value=fake_payload):
        result = await service.check_for_updates()

    assert result.current_version == APP_VERSION
    assert result.latest_version == "99.0.0"
    assert result.update_available is True
    assert result.install_mode == "source"
    assert result.installer_url == "https://example.com/PingMonitor-Setup.exe"
    assert result.installer_size_bytes == 123456
    assert isinstance(result.checked_at, datetime)
    assert result.checked_at.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_apply_update_returns_up_to_date_when_versions_match(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    service = UpdateService(repo_root=tmp_path)
    fake_payload = {
        "tag_name": f"v{APP_VERSION}",
        "name": f"PingMonitor v{APP_VERSION}",
        "html_url": f"https://github.com/intrex-digital/ping-monitor/releases/tag/v{APP_VERSION}",
        "body": "",
        "assets": [],
    }

    with patch.object(service, "_fetch_latest_release_sync", return_value=fake_payload):
        result = await service.apply_update()

    assert result.status == "up_to_date"
    assert result.current_version == APP_VERSION
    assert result.target_version == APP_VERSION
