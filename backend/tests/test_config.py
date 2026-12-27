"""Tests for the settings read from the environment."""

from app.core.config import (
    DATABASE_URL_ENV,
    DEFAULT_DATABASE_URL,
    Settings,
    get_settings,
)


def test_the_default_database_url_matches_the_documented_instance() -> None:
    # ARCHITECTURE.md: PostgreSQL on 127.0.0.1, port 15432.
    assert "127.0.0.1:15432" in DEFAULT_DATABASE_URL
    assert DEFAULT_DATABASE_URL.startswith("postgresql+asyncpg://")


def test_an_empty_environment_gives_the_defaults() -> None:
    assert Settings.from_environment({}) == Settings()


def test_the_database_url_can_be_overridden() -> None:
    url = "postgresql+asyncpg://someone:secret@db.example:5432/other"

    settings = Settings.from_environment({DATABASE_URL_ENV: url})

    assert settings.database_url == url


def test_a_blank_database_url_falls_back_to_the_default() -> None:
    assert Settings.from_environment({DATABASE_URL_ENV: ""}).database_url == DEFAULT_DATABASE_URL


def test_evaluation_interval_is_configurable_and_bounded() -> None:
    from app.core.config import EVALUATION_INTERVAL_ENV

    assert (
        Settings.from_environment({EVALUATION_INTERVAL_ENV: "5.5"}).evaluation_interval_seconds
        == 5.5
    )
    assert (
        Settings.from_environment({EVALUATION_INTERVAL_ENV: "1"}).evaluation_interval_seconds == 2.0
    )
    assert (
        Settings.from_environment({EVALUATION_INTERVAL_ENV: "invalid"}).evaluation_interval_seconds
        == 2.0
    )


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
