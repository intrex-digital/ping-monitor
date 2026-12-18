"""Tests for the DPAPI-protected database connection string."""

import json
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.core.credentials import (
    CONFIG_DIR_ENV,
    CredentialError,
    clear_ipinfo_token,
    config_directory,
    protect,
    read_database_url,
    read_ipinfo_token,
    unprotect,
    write_database_url,
    write_ipinfo_token,
)

# DPAPI lives in crypt32.dll. The rest of the suite is portable, so these tests skip elsewhere
# instead of failing the whole run on a Linux runner.
pytestmark = pytest.mark.skipif(
    os.name != "nt", reason="Windows DPAPI is only available on Windows"
)

URL = "postgresql+asyncpg://pingmonitor:s3cret@127.0.0.1:15432/pingmonitor"


@pytest.fixture
def directory() -> Iterator[Path]:
    """A scratch folder under the repository, removed afterwards.

    `tmp_path` is avoided because the sandbox on this machine cannot create its temporary folders.
    """
    path = Path(__file__).resolve().parent / "_credentials"
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def test_a_secret_survives_the_round_trip() -> None:
    assert unprotect(protect(URL)) == URL


def test_the_protected_value_is_not_the_secret() -> None:
    protected = protect(URL)

    assert protected != URL
    assert "s3cret" not in protected


def test_protecting_twice_gives_different_values() -> None:
    assert protect(URL) != protect(URL)


def test_a_damaged_value_is_refused() -> None:
    with pytest.raises(CredentialError, match="not valid base64"):
        unprotect("not base64 at all !!")


def test_a_value_that_was_not_protected_by_windows_is_refused() -> None:
    with pytest.raises(CredentialError, match="could not unprotect"):
        unprotect("YWJjZGVmZ2hpams=")


def test_a_connection_string_can_be_stored_and_read(directory: Path) -> None:
    path = write_database_url(URL, directory=directory)

    assert path.is_file()
    assert read_database_url(directory=directory) == URL


def test_the_stored_file_does_not_contain_the_password(directory: Path) -> None:
    path = write_database_url(URL, directory=directory)

    assert "s3cret" not in path.read_text(encoding="utf-8")


def test_nothing_stored_reads_as_none(directory: Path) -> None:
    assert read_database_url(directory=directory) is None


def test_a_broken_file_is_an_error_rather_than_a_silent_default(directory: Path) -> None:
    (directory / "database.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(CredentialError, match="could not be read"):
        read_database_url(directory=directory)


def test_a_file_without_a_url_is_refused(directory: Path) -> None:
    (directory / "database.json").write_text(json.dumps({"scope": "machine"}), encoding="utf-8")

    with pytest.raises(CredentialError, match="does not contain"):
        read_database_url(directory=directory)


def test_the_configuration_directory_can_be_pointed_elsewhere(
    monkeypatch: pytest.MonkeyPatch, directory: Path
) -> None:
    monkeypatch.setenv(CONFIG_DIR_ENV, str(directory))

    assert config_directory() == directory


def test_the_stored_string_is_used_when_the_environment_is_silent(
    monkeypatch: pytest.MonkeyPatch, directory: Path
) -> None:
    write_database_url(URL, directory=directory)
    monkeypatch.delenv("PINGMONITOR_DATABASE_URL", raising=False)
    monkeypatch.setattr("app.core.config.read_database_url", lambda: URL)
    get_settings.cache_clear()

    try:
        assert get_settings().database_url == URL
    finally:
        get_settings.cache_clear()


def test_the_environment_wins_over_the_stored_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PINGMONITOR_DATABASE_URL", "postgresql+asyncpg://env/db")
    monkeypatch.setattr(
        "app.core.config.read_database_url",
        lambda: "postgresql+asyncpg://stored/db",
    )
    get_settings.cache_clear()

    try:
        assert get_settings().database_url == "postgresql+asyncpg://env/db"
    finally:
        get_settings.cache_clear()


def test_ipinfo_token_round_trip_and_clear(directory: Path) -> None:
    assert read_ipinfo_token(directory=directory) is None
    path = write_ipinfo_token("sample-ipinfo-token", directory=directory)
    assert path.is_file()
    assert "sample-ipinfo-token" not in path.read_text(encoding="utf-8")
    assert read_ipinfo_token(directory=directory) == "sample-ipinfo-token"
    assert clear_ipinfo_token(directory=directory) is True
    assert read_ipinfo_token(directory=directory) is None
