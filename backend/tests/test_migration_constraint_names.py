"""Offline SQL regression tests for migration constraint naming."""

import os
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_alert_outbox_migration_uses_the_existing_constraint_name() -> None:
    environment = os.environ.copy()
    environment["PINGMONITOR_DATABASE_URL"] = (
        "postgresql+asyncpg://offline:offline@127.0.0.1:1/offline"
    )
    environment["PINGMONITOR_CONFIG_DIR"] = str(BACKEND_ROOT / "tests" / "_config")

    for command, revisions in (
        ("upgrade", "0007:0008"),
        ("downgrade", "0008:0007"),
    ):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                command,
                "--sql",
                revisions,
            ],
            cwd=BACKEND_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert "ck_notification_outbox_ck_notification_outbox_status" not in result.stdout
        assert "CONSTRAINT ck_notification_outbox_status" in result.stdout
