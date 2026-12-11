"""Application settings, read from the environment.

Only what Phase 3 needs is here. The interval, timeouts and thresholds that the Settings screen
exposes arrive with TASK-029.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

DATABASE_URL_ENV = "PINGMONITOR_DATABASE_URL"

# The private development instance from ARCHITECTURE.md: 127.0.0.1, port 15432.
DEFAULT_DATABASE_URL = "postgresql+asyncpg://pingmonitor:pingmonitor@127.0.0.1:15432/pingmonitor"


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the application reads from its environment."""

    database_url: str = DEFAULT_DATABASE_URL

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from `environ`, falling back to this module's defaults."""
        source = os.environ if environ is None else environ
        return cls(database_url=source.get(DATABASE_URL_ENV) or DEFAULT_DATABASE_URL)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """The settings for this process, read once."""
    return Settings.from_environment()
