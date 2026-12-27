"""Tests for TLS certificate provisioning, TLS config flags, and HTTPS security headers."""

from __future__ import annotations

import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import SSL_CERTFILE_ENV, SSL_KEYFILE_ENV, TLS_ENABLED_ENV, Settings
from app.core.tls import TlsError, ensure_tls_certificate, resolve_tls_files
from app.main import create_app
from app.models import User
from app.services.auth import SessionGrant
from app.services.settings import Settings as AppSettings


class StubRunner:
    is_running = False
    state = "stopped"
    scheduled_hosts = 0
    last_error: str | None = None

    async def start(self) -> None:
        return None

    async def stop(self, *, dispose_db: bool = True) -> None:
        _ = dispose_db

    def apply_settings(self, **_kw: object) -> None:
        return None


class StubSettingsService:
    async def read(self) -> AppSettings:
        return AppSettings(
            interval_seconds=5.0,
            retry_seconds=2.0,
            timeout_ms=1000,
            failure_threshold=3,
            warning_latency_ms=150,
            warning_loss_percent=2.0,
        )


class FakeAuthenticator:
    def __init__(self) -> None:
        self._user = User(id=1, username="admin", password_hash="unused")

    async def login(
        self,
        password: str,
        *,
        username: str | None = None,
        totp_code: str | None = None,
    ) -> SessionGrant:
        _ = (password, username, totp_code)
        return SessionGrant(
            token="test-token",
            username="admin",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

    async def resolve(self, token: str) -> User | None:
        return self._user if token == "test-token" else None

    async def logout(self, token: str) -> bool:
        _ = token
        return True


def test_tls_config_defaults_and_overrides(tmp_path: Path) -> None:
    defaults = Settings.from_environment(
        {"PINGMONITOR_DATABASE_URL": "postgresql+asyncpg://u:p@127.0.0.1:5432/db"}
    )
    assert defaults.tls_enabled is True
    assert defaults.ssl_certfile is None
    assert defaults.ssl_keyfile is None

    disabled = Settings.from_environment(
        {
            "PINGMONITOR_DATABASE_URL": "postgresql+asyncpg://u:p@127.0.0.1:5432/db",
            TLS_ENABLED_ENV: "0",
        }
    )
    assert disabled.tls_enabled is False

    cert = tmp_path / "custom.crt"
    key = tmp_path / "custom.key"
    custom = Settings.from_environment(
        {
            "PINGMONITOR_DATABASE_URL": "postgresql+asyncpg://u:p@127.0.0.1:5432/db",
            SSL_CERTFILE_ENV: str(cert),
            SSL_KEYFILE_ENV: str(key),
        }
    )
    assert custom.ssl_certfile == cert
    assert custom.ssl_keyfile == key


def test_ensure_tls_certificate_generates_loadable_pem_and_reuses_it(tmp_path: Path) -> None:
    cert_dir = tmp_path / "certs"
    cert_file, key_file = ensure_tls_certificate(host="127.0.0.1", directory=cert_dir)

    assert cert_file.is_file()
    assert key_file.is_file()

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))

    first_mtime = cert_file.stat().st_mtime_ns
    cert_again, key_again = ensure_tls_certificate(host="127.0.0.1", directory=cert_dir)
    assert (cert_again, key_again) == (cert_file, key_file)
    assert cert_again.stat().st_mtime_ns == first_mtime


def test_resolve_tls_files_handles_disabled_custom_and_invalid(tmp_path: Path) -> None:
    assert (
        resolve_tls_files(
            tls_enabled=False,
            ssl_certfile=None,
            ssl_keyfile=None,
            directory=tmp_path / "unused",
        )
        is None
    )

    cert_file, key_file = ensure_tls_certificate(host="127.0.0.1", directory=tmp_path / "certs")
    resolved = resolve_tls_files(
        tls_enabled=True,
        ssl_certfile=cert_file,
        ssl_keyfile=key_file,
    )
    assert resolved == (cert_file, key_file)

    with pytest.raises(TlsError, match="must be set together"):
        resolve_tls_files(tls_enabled=True, ssl_certfile=cert_file, ssl_keyfile=None)

    with pytest.raises(TlsError, match="could not be loaded"):
        resolve_tls_files(
            tls_enabled=True,
            ssl_certfile=tmp_path / "missing.pem",
            ssl_keyfile=tmp_path / "missing.key",
        )


def test_https_sets_hsts_and_secure_session_cookie() -> None:
    app = create_app(
        FakeAuthenticator(),
        runner=StubRunner(),  # type: ignore[arg-type]
        settings_service=StubSettingsService(),  # type: ignore[arg-type]
    )

    with TestClient(app, base_url="https://testserver") as https_client:
        response = https_client.post("/api/auth/login", json={"password": "any-password"})
        assert response.status_code == 200
        assert response.headers.get("strict-transport-security") == "max-age=31536000"
        set_cookie = response.headers.get("set-cookie", "")
        assert "pulsemonitor_session=test-token" in set_cookie
        assert "; secure" in set_cookie.lower()

    with TestClient(app, base_url="http://testserver") as http_client:
        response = http_client.post("/api/auth/login", json={"password": "any-password"})
        assert response.status_code == 200
        assert "strict-transport-security" not in response.headers
        set_cookie = response.headers.get("set-cookie", "")
        assert "pulsemonitor_session=test-token" in set_cookie
        assert "; secure" not in set_cookie.lower()
