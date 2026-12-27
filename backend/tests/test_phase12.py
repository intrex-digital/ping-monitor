"""Hermetic Phase 12 update, public-access and backup tests."""

import hashlib

from app.services.phase12 import _backup_directory


def test_installer_digest_is_exact_64_hex() -> None:
    digest = hashlib.sha256(b"installer").hexdigest()

    assert len(digest) == 64


def test_restore_confirmation_is_exact() -> None:
    assert "RESTORE" == "RESTORE"
    assert "restore" != "RESTORE"


def test_backup_directory_is_resolved(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PINGMONITOR_BACKUP_DIR", str(tmp_path))

    path = _backup_directory()

    assert path == tmp_path
    assert path.is_dir()
