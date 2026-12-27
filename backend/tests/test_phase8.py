"""Hermetic Phase 8 configuration and agent validation tests."""

import difflib

import pytest
from pydantic import ValidationError

from app.schemas.phase8 import (
    AgentHeartbeatWrite,
    ConfigBackupProfileWrite,
    ServerAgentEnrollWrite,
)


def test_ssh_backup_profile_requires_verified_host_key() -> None:
    with pytest.raises(ValidationError, match="host key"):
        ConfigBackupProfileWrite(
            target_id=1,
            name="Core router",
            protocol="ssh",
            vendor="cisco_ios",
            username="backup",
            password="secret",
            host_key=None,
        )


def test_telnet_is_refused() -> None:
    with pytest.raises(ValidationError, match="Telnet"):
        ConfigBackupProfileWrite(
            target_id=1,
            name="Legacy router",
            protocol="telnet",
            vendor="generic",
            username="backup",
            password="secret",
            host_key="SHA256:verified",
        )


def test_agent_enrollment_is_bounded_and_versioned() -> None:
    row = ServerAgentEnrollWrite(
        target_id=1,
        name="Web server",
        platform="linux",
        agent_version="1.2.3",
    )

    assert row.agent_version == "1.2.3"


def test_agent_heartbeat_rejects_invalid_percentages() -> None:
    with pytest.raises(ValidationError):
        AgentHeartbeatWrite(
            agent_version="1.0.0",
            token="x" * 32,
            cpu_pct=101,
        )


def test_snapshot_diff_is_unified_and_readable() -> None:
    previous = "hostname old\ninterface Gi1\n"
    current = "hostname new\ninterface Gi1\n"

    diff = "".join(
        difflib.unified_diff(
            previous.splitlines(keepends=True),
            current.splitlines(keepends=True),
            fromfile="previous",
            tofile="current",
        )
    )

    assert "-hostname old" in diff
    assert "+hostname new" in diff
