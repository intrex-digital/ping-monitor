"""Application settings, read from the environment.

The defaults are what an installed copy uses: the private PostgreSQL instance ARCHITECTURE.md
describes, the web port from the PRD, and the web UI bundled next to the program.
"""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from app.core.credentials import read_database_url

DATABASE_URL_ENV = "PINGMONITOR_DATABASE_URL"
STATIC_DIR_ENV = "PINGMONITOR_STATIC_DIR"
HOST_ENV = "PINGMONITOR_HOST"
PORT_ENV = "PINGMONITOR_PORT"
DOCS_ENV = "PINGMONITOR_ENABLE_DOCS"
EXTRA_HOSTS_ENV = "PINGMONITOR_EXTRA_HOSTS"

# The private development instance from ARCHITECTURE.md: 127.0.0.1, port 15432.
DEFAULT_DATABASE_URL = "postgresql+asyncpg://pingmonitor:pingmonitor@127.0.0.1:15432/pingmonitor"

#: PRD.md: the dashboard listens on 59698 unless the installer was given another port.
DEFAULT_PORT = 59698
#: Blank in the installer means "listen everywhere", so the LAN can reach it.
DEFAULT_HOST = "0.0.0.0"


def bundled_static_dir() -> Path | None:
    """The built web UI, whether frozen by PyInstaller or run from the source tree."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if isinstance(frozen_root, str):
        candidate = Path(frozen_root) / "static"
    else:
        candidate = Path(__file__).resolve().parents[3] / "frontend" / "dist"

    return candidate if (candidate / "index.html").is_file() else None


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the application reads from its environment."""

    database_url: str = DEFAULT_DATABASE_URL
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    static_dir: Path | None = field(default_factory=bundled_static_dir)
    #: `SECURITY.md` says documentation pages are off in production. A developer turns them on with
    #: the environment variable; an installed copy never sets it.
    enable_docs: bool = False
    #: Extra names the `Host` header may carry. A test client uses `testserver`; a reverse proxy
    #: would be configured with its public name. Empty for an installed copy.
    extra_hosts: tuple[str, ...] = ()

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from `environ`, falling back to this module's defaults."""
        source = os.environ if environ is None else environ

        return cls(
            database_url=source.get(DATABASE_URL_ENV) or DEFAULT_DATABASE_URL,
            host=source.get(HOST_ENV) or DEFAULT_HOST,
            port=_port(source.get(PORT_ENV)),
            static_dir=_static_dir(source.get(STATIC_DIR_ENV)),
            enable_docs=_flag(source.get(DOCS_ENV)),
            extra_hosts=_names(source.get(EXTRA_HOSTS_ENV)),
        )


def _port(value: str | None) -> int:
    if value is None or not value.strip():
        return DEFAULT_PORT

    try:
        port = int(value)
    except ValueError:
        return DEFAULT_PORT

    return port if 1 <= port <= 65535 else DEFAULT_PORT


def _flag(value: str | None) -> bool:
    """True for the values a person types to mean yes."""
    return value is not None and value.strip().lower() in {"1", "true", "yes", "on"}


def _names(value: str | None) -> tuple[str, ...]:
    """Split a comma-separated list of names, lowercased."""
    if not value:
        return ()
    return tuple(part.strip().lower() for part in value.split(",") if part.strip())


def _static_dir(value: str | None) -> Path | None:
    if value is None or not value.strip():
        return bundled_static_dir()

    candidate = Path(value)
    return candidate if (candidate / "index.html").is_file() else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """The settings for this process, read once.

    The environment wins, then the connection string the installer stored under DPAPI, then the
    development default. Reading the stored copy only happens when the variable is absent, so a
    developer can point the application anywhere without touching an installed configuration.
    """
    settings = Settings.from_environment()

    if os.environ.get(DATABASE_URL_ENV) is None:
        stored = read_database_url()
        if stored is not None:
            settings = replace(settings, database_url=stored)

    return settings
