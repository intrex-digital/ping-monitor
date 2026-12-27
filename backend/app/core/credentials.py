"""The database connection string, protected by Windows DPAPI.

ARCHITECTURE.md asks for the database password to be encrypted with DPAPI and the configuration file
to have restricted permissions. DPAPI is scoped to the machine here (`CRYPTPROTECT_LOCAL_MACHINE`)
because the service runs as `LocalService`, not as the administrator who ran the installer: a
user-scoped key would be unreadable by the account that needs it.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path

CONFIG_DIR_ENV = "PINGMONITOR_CONFIG_DIR"
CONFIG_FILE = "database.json"
IPINFO_CONFIG_FILE = "ipinfo.json"

#: Machine scope, so LocalService can read what the administrator wrote.
CRYPTPROTECT_LOCAL_MACHINE = 0x4
CRYPTPROTECT_UI_FORBIDDEN = 0x1

DESCRIPTION = "PulseMonitor database connection"


class CredentialError(Exception):
    """The stored connection string cannot be read or written."""


class _DataBlob(ctypes.Structure):
    _fields_ = (
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    )


def _crypt32() -> ctypes.WinDLL:
    library = ctypes.WinDLL("crypt32.dll", use_last_error=True)

    library.CryptProtectData.argtypes = (
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    )
    library.CryptProtectData.restype = wintypes.BOOL

    library.CryptUnprotectData.argtypes = (
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    )
    library.CryptUnprotectData.restype = wintypes.BOOL

    return library


def _blob(data: bytes) -> _DataBlob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))


def _blob_bytes(blob: _DataBlob) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def protect(secret: str, *, scope: int = CRYPTPROTECT_LOCAL_MACHINE) -> str:
    """Encrypt a secret and return it base64 encoded."""
    library = _crypt32()
    data_in = _blob(secret.encode("utf-8"))
    data_out = _DataBlob()

    if not library.CryptProtectData(
        ctypes.byref(data_in),
        DESCRIPTION,
        None,
        None,
        None,
        scope | CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    ):
        code = ctypes.get_last_error()
        raise CredentialError(f"Windows could not protect the secret (error {code})")

    try:
        return base64.b64encode(_blob_bytes(data_out)).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(data_out.pbData)


def unprotect(encoded: str, *, scope: int = CRYPTPROTECT_LOCAL_MACHINE) -> str:
    """Decrypt a secret produced by `protect`."""
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise CredentialError("the stored secret is not valid base64") from error

    library = _crypt32()
    data_in = _blob(raw)
    data_out = _DataBlob()
    description = wintypes.LPWSTR()

    if not library.CryptUnprotectData(
        ctypes.byref(data_in),
        ctypes.byref(description),
        None,
        None,
        None,
        scope | CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    ):
        code = ctypes.get_last_error()
        raise CredentialError(
            f"Windows could not unprotect the secret (error {code}); it may have been written by "
            "another machine or another account scope"
        )

    try:
        return _blob_bytes(data_out).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(data_out.pbData)
        if description:
            ctypes.windll.kernel32.LocalFree(description)


def config_directory() -> Path:
    """Where the encrypted configuration lives.

    `%ProgramData%\\PulseMonitor\\config` by default, which is where the installer puts it and where
    `LocalService` has been granted access. The environment variable is for tests and for a
    development copy that must not touch an installed one.
    """
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override)

    program_data = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return Path(program_data) / "PulseMonitor" / "config"


def config_path(directory: Path | None = None) -> Path:
    """The configuration file itself."""
    return (directory if directory is not None else config_directory()) / CONFIG_FILE


def ipinfo_path(directory: Path | None = None) -> Path:
    """The DPAPI-protected IPinfo.io token file."""
    return (directory if directory is not None else config_directory()) / IPINFO_CONFIG_FILE


def write_database_url(url: str, *, directory: Path | None = None) -> Path:
    """Store the connection string, protected, and return the file it was written to."""
    path = config_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)

    document = {"database_url": protect(url), "scope": "machine"}
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")

    return path


def read_database_url(*, directory: Path | None = None) -> str | None:
    """The stored connection string, or None when this copy has never been configured.

    A file that exists but cannot be read is an error rather than a silent fallback: quietly using a
    different database would be far worse than refusing to start.
    """
    path = config_path(directory)
    if not path.is_file():
        return None

    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CredentialError(f"{path} could not be read: {error}") from error

    encoded = document.get("database_url")
    if not isinstance(encoded, str):
        raise CredentialError(f"{path} does not contain a database_url")

    return unprotect(encoded)


def write_ipinfo_token(token: str, *, directory: Path | None = None) -> Path:
    """Store the IPinfo.io API token (DPAPI on Windows) and return its path."""
    cleaned = token.strip()
    if not cleaned:
        raise CredentialError("the IPinfo.io token cannot be empty")
    path = ipinfo_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        document = {"token": protect(cleaned), "scope": "machine"}
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    else:
        document = {"token_plain": cleaned, "scope": "posix-file"}
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        with contextlib.suppress(OSError):
            path.chmod(0o600)
    return path


def read_ipinfo_token(*, directory: Path | None = None) -> str | None:
    """Return the stored IPinfo.io API token, or None when absent."""
    path = ipinfo_path(directory)
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CredentialError(f"{path} could not be read: {error}") from error
    if not isinstance(document, dict):
        raise CredentialError(f"{path} does not contain a valid token object")
    encoded = document.get("token")
    if isinstance(encoded, str) and encoded:
        if os.name != "nt":
            raise CredentialError(f"{path} requires Windows DPAPI to decrypt")
        return unprotect(encoded).strip() or None
    plain = document.get("token_plain")
    if os.name != "nt" and isinstance(plain, str) and plain.strip():
        return plain.strip()
    return None


def clear_ipinfo_token(*, directory: Path | None = None) -> bool:
    """Remove the stored IPinfo.io API token file if present."""
    path = ipinfo_path(directory)
    if not path.is_file():
        return False
    path.unlink()
    return True


__all__ = [
    "CONFIG_DIR_ENV",
    "CONFIG_FILE",
    "IPINFO_CONFIG_FILE",
    "CredentialError",
    "clear_ipinfo_token",
    "config_directory",
    "config_path",
    "ipinfo_path",
    "protect",
    "read_database_url",
    "read_ipinfo_token",
    "unprotect",
    "write_database_url",
    "write_ipinfo_token",
]
