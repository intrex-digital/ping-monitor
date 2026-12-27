"""Tests for the packaged service's setup modes.

The installer calls these instead of shipping Python, so their failure modes are install failures.
"""

import socket
import subprocess
from pathlib import Path

import pytest

from app import service
from app.core.config import get_settings


class Completed:
    """The part of `subprocess.CompletedProcess` the mode reads."""

    def __init__(self, returncode: int = 0, stderr: str = "", stdout: str = "") -> None:
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = stdout


def test_the_backup_never_puts_the_password_on_the_command_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The mode only checks that the program exists before it runs it; the file itself is never read.
    pg_dump = Path("pyproject.toml")
    output = "C:/ProgramData/PulseMonitor/backup/before-upgrade.dump"

    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> Completed:
        captured["command"] = command
        captured["env"] = kwargs.get("env")
        return Completed()

    monkeypatch.setenv(
        "PINGMONITOR_DATABASE_URL",
        "postgresql+asyncpg://pingmonitor:sup3r-secret@127.0.0.1:15432/pingmonitor",
    )
    get_settings.cache_clear()
    monkeypatch.setattr(subprocess, "run", fake_run)

    try:
        assert service.backup_database(str(pg_dump), output) == 0
    finally:
        get_settings.cache_clear()

    command = captured["command"]
    environment = captured["env"]
    assert isinstance(command, list)
    assert isinstance(environment, dict)

    assert "sup3r-secret" not in " ".join(command)
    assert environment["PGPASSWORD"] == "sup3r-secret"
    assert "--format=custom" in command
    assert output in command


def test_a_missing_pg_dump_is_refused_without_running_anything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode(*_args: object, **_kwargs: object) -> Completed:
        raise AssertionError("nothing should have been executed")

    monkeypatch.setattr(subprocess, "run", explode)

    assert service.backup_database("definitely-absent.exe", "b.dump") == 1


def test_a_failed_dump_reports_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pg_dump = Path("pyproject.toml")

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: Completed(1, stderr="connection refused\n"),
    )

    assert service.backup_database(str(pg_dump), "b.dump") == 1
    printed = capsys.readouterr().out
    assert "connection refused" in printed
    assert "Traceback" not in printed


def test_a_busy_port_is_reported_with_the_address() -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    port = blocker.getsockname()[1]

    settings = get_settings()
    busy = type(settings)(
        database_url=settings.database_url,
        host="127.0.0.1",
        port=port,
        static_dir=None,
    )
    try:
        with pytest.raises(OSError, match="cannot listen on") as caught:
            service._listening_sockets(busy)  # the bind is what is under test
    finally:
        blocker.close()

    # The message the installer shows names the address, not a bare errno.
    assert "cannot listen on 127.0.0.1" in str(caught.value)
