from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.network import service_checks as checks
from app.network.lookup.dns_rr import DnsLookup, DnsRecord
from app.network.lookup.rdap import DomainWhoisResult
from app.schemas.service_checks import ServiceCheckCreate, validate_check_config
from app.services.service_checks import ServiceCheckService


class _Handler(BaseHTTPRequestHandler):
    auth_headers: ClassVar[list[str | None]] = []

    def do_GET(self) -> None:
        if self.path == "/external-redirect":
            self.send_response(302)
            self.send_header("Location", "https://example.com/health")
            self.end_headers()
            return
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.2:{self.server.server_port}/health")
            self.end_headers()
            return
        if self.path == "/missing":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/large":
            body = b"x" * 300_000
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.auth_headers.append(self.headers.get("Authorization"))
        body = b"service is ready"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


@pytest.fixture
def http_server() -> tuple[ThreadingHTTPServer, threading.Thread]:
    _Handler.auth_headers.clear()
    server = ThreadingHTTPServer(("0.0.0.0", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, thread
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_service_check_create_validates_kind_specific_configuration() -> None:
    request = ServiceCheckCreate.model_validate(
        {
            "target_id": 1,
            "name": "web",
            "kind": "http",
            "config": {
                "method": "POST",
                "body": "health?",
                "max_redirects": 5,
                "max_response_bytes": 32,
            },
        }
    )
    assert request.name == "web"
    assert request.config["method"] == "POST"
    assert request.config["max_response_bytes"] == 32
    assert validate_check_config("http", {})["max_response_bytes"] == 1_048_576

    with pytest.raises(ValidationError):
        validate_check_config("http", {"max_redirects": 6})
    with pytest.raises(ValidationError):
        validate_check_config("http", {"headers": {"Authorization": "Bearer secret"}})
    with pytest.raises(ValidationError):
        validate_check_config("http", {"url": "file:///etc/passwd"})
    with pytest.raises(ValidationError):
        validate_check_config("smtp", {"auth_username": "operator"})
    with pytest.raises(ValidationError):
        validate_check_config("tls", {"verify_chain": False})


def test_tls_check_marks_expired_certificates_without_disabling_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def expired_certificate(
        _config: dict[str, object], _host: str, _settings: Settings
    ) -> checks.ServiceCheckOutcome:
        raise checks.ssl.SSLCertVerificationError("certificate has expired")

    monkeypatch.setattr(checks, "_tls_check", expired_certificate)
    result = checks.run_service_check(
        "tls", {}, "example.com", settings=Settings(external_lookups=True)
    )

    assert result.status == "certificate_expired"
    assert result.severity == "critical"


def test_unexpected_service_check_errors_are_not_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def programming_error(
        _config: dict[str, object], _host: str, _settings: Settings
    ) -> checks.ServiceCheckOutcome:
        raise TypeError("unexpected programming error")

    monkeypatch.setattr(checks, "_http_check", programming_error)
    with pytest.raises(TypeError, match="unexpected programming error"):
        checks.run_service_check(
            "http", {}, "example.com", settings=Settings(external_lookups=True)
        )


def test_http_check_bounds_response_and_follows_limited_redirects(
    http_server: tuple[ThreadingHTTPServer, threading.Thread], monkeypatch: pytest.MonkeyPatch
) -> None:
    server, _thread = http_server
    monkeypatch.setenv("SERVICE_CHECK_TOKEN", "secret")
    result = checks.run_service_check(
        "http",
        {
            "url": f"http://127.0.0.1:{server.server_port}/redirect",
            "headers": {"Authorization": "${SERVICE_CHECK_TOKEN}"},
            "keyword_present": "ready",
            "max_redirects": 1,
            "max_response_bytes": 32,
        },
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )

    assert result.ok
    assert result.details["redirects"] == 1
    assert _Handler.auth_headers == [None]


def test_http_check_fails_closed_for_external_redirects_when_egress_is_off(
    http_server: tuple[ThreadingHTTPServer, threading.Thread],
) -> None:
    server, _thread = http_server
    result = checks.run_service_check(
        "http",
        {"url": f"http://127.0.0.1:{server.server_port}/external-redirect"},
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )

    assert not result.ok
    assert "enable external HTTP checks" in (result.error or "")


def test_http_check_marks_a_capped_response_as_failed(
    http_server: tuple[ThreadingHTTPServer, threading.Thread],
) -> None:
    server, _thread = http_server
    result = checks.run_service_check(
        "http",
        {
            "url": f"http://127.0.0.1:{server.server_port}/health?token=private",
            "max_response_bytes": 4,
        },
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )
    assert not result.ok
    assert result.details["truncated"] is True
    assert result.details["response_bytes"] == 4
    assert "private" not in str(result.details["final_url"])


def test_http_check_default_response_limit_is_one_mebibyte(
    http_server: tuple[ThreadingHTTPServer, threading.Thread],
) -> None:
    server, _thread = http_server
    result = checks.run_service_check(
        "http",
        {"url": f"http://127.0.0.1:{server.server_port}/large"},
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )

    assert result.ok
    assert result.details["status_code"] == 200
    assert result.details["response_bytes"] == 300_000
    assert result.details["truncated"] is False


def test_http_check_reports_the_actual_status_outside_the_expected_range(
    http_server: tuple[ThreadingHTTPServer, threading.Thread],
) -> None:
    server, _thread = http_server
    result = checks.run_service_check(
        "http",
        {
            "url": f"http://127.0.0.1:{server.server_port}/missing",
            "expected_status_min": 200,
            "expected_status_max": 399,
        },
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )

    assert not result.ok
    assert result.status == "assertion_failed"
    assert result.details["status_code"] == 404
    assert result.error == "HTTP response status 404 was outside expected range 200-399"


def test_dns_check_compares_expected_answers_and_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        checks,
        "query_dns",
        lambda *_args, **_kwargs: DnsLookup(
            query="service.example",
            record_type="A",
            resolver="127.0.0.1",
            records=(DnsRecord("A", "service.example", "192.0.2.10", 60),),
        ),
    )
    result = checks.run_service_check(
        "dns",
        {
            "query_name": "service.example",
            "record_type": "A",
            "resolver": "127.0.0.1",
            "expected_answers": ["192.0.2.10"],
        },
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )
    assert result.ok
    assert result.details["resolver_matches"] is True
    assert result.details["answers_match"] is True


def test_smtp_check_authenticates_without_sending_mail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    class FakeSmtp:
        def __init__(self, *, timeout: int) -> None:
            calls.append(f"timeout:{timeout}")

        def __enter__(self) -> FakeSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def connect(self, _host: str, _port: int) -> tuple[int, bytes]:
            return 220, b"ready"

        def ehlo(self, _name: str) -> tuple[int, bytes]:
            return 250, b"ready"

        def has_extn(self, _name: str) -> bool:
            return True

        def starttls(self, *, context: object) -> None:
            calls.append("starttls")

        def login(self, _username: str, _password: str) -> None:
            calls.append("login")

    monkeypatch.setenv("SMTP_CHECK_PASSWORD", "secret")
    monkeypatch.setattr(checks.smtplib, "SMTP", FakeSmtp)
    result = checks.run_service_check(
        "smtp",
        {
            "port": 587,
            "starttls": True,
            "auth_username": "monitor",
            "auth_password_env": "SMTP_CHECK_PASSWORD",
        },
        "127.0.0.1",
        settings=Settings(external_lookups=False),
    )

    assert result.ok
    assert result.details["mail_sent"] is False
    assert calls == ["timeout:10", "starttls", "login"]


@pytest.mark.parametrize(
    ("days_left", "warning_window", "severity"),
    [(30, 30, "warning"), (14, 14, "warning"), (7, 7, "critical"), (31, None, None)],
)
def test_domain_expiry_warnings_cover_all_thresholds(
    days_left: int, warning_window: int | None, severity: str | None
) -> None:
    expiration_date = datetime.now(UTC).date() + timedelta(days=days_left)

    def lookup(_domain: str, **_kwargs: object) -> DomainWhoisResult:
        return DomainWhoisResult(
            domain="example.com",
            expiration_date=expiration_date.isoformat(),
            cached=True,
        )

    result = checks._domain_check(
        {"domain": "example.com"},
        "example.com",
        Settings(external_lookups=True, rdap_lookups=True),
        lookup=lookup,
    )
    assert result.details["warning_window"] == warning_window
    assert result.severity == severity


def test_external_domain_expiry_is_refused_when_egress_is_disabled() -> None:
    result = checks.run_service_check(
        "domain",
        {"domain": "example.com"},
        "example.com",
        settings=Settings(external_lookups=False, rdap_lookups=True),
    )

    assert not result.ok
    assert "disabled" in (result.error or "")


def test_external_service_switch_allows_domain_rdap() -> None:
    def lookup(_domain: str, **_kwargs: object) -> DomainWhoisResult:
        return DomainWhoisResult(
            domain="example.com",
            expiration_date=(datetime.now(UTC).date() + timedelta(days=30)).isoformat(),
            cached=True,
        )

    result = checks._domain_check(
        {"domain": "example.com"},
        "example.com",
        Settings(external_lookups=False, external_http_checks=True, rdap_lookups=False),
        lookup=lookup,
    )

    assert result.ok


def test_public_target_checks_are_blocked_by_default() -> None:
    result = checks.run_service_check(
        "tls",
        {"port": 443},
        "8.8.8.8",
        settings=Settings(external_lookups=False),
    )
    assert not result.ok
    assert "PINGMONITOR_EXTERNAL_LOOKUPS" in (result.error or "")


def test_external_http_policy_is_separate_from_global_external_lookups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        checks,
        "socket",
        type(
            "Socket",
            (),
            {
                "AF_UNSPEC": 0,
                "SOCK_STREAM": 1,
                "getaddrinfo": lambda *_args, **_kwargs: [
                    (0, 1, 6, "", ("8.8.8.8", 0))
                ],
            },
        ),
    )
    checks._require_network_access(
        "example.com",
        Settings(external_lookups=False, external_http_checks=True),
        source="HTTP",
    )
    with pytest.raises(PermissionError, match="external HTTP checks"):
        checks._require_network_access(
            "example.com",
            Settings(external_lookups=True, external_http_checks=False),
            source="HTTP",
        )


def test_private_hostname_resolves_without_external_lookups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        checks.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(0, 1, 6, "", ("192.168.1.20", 0))],
    )
    checks._require_network_access(
        "server.local",
        Settings(external_lookups=False),
        source="HTTP",
    )


def test_hostname_mixed_public_private_resolution_requires_external_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        checks.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (0, 1, 6, "", ("192.168.1.20", 0)),
            (0, 1, 6, "", ("8.8.8.8", 0)),
        ],
    )
    with pytest.raises(PermissionError, match="external HTTP checks"):
        checks._require_network_access(
            "server.local",
            Settings(external_lookups=False, external_http_checks=False),
            source="HTTP",
        )
    checks._require_network_access(
        "server.local",
        Settings(external_lookups=False, external_http_checks=True),
        source="HTTP",
    )


def test_applying_external_http_policy_does_not_mutate_global_external_lookups() -> None:
    service = ServiceCheckService.__new__(ServiceCheckService)
    service._settings = Settings(external_lookups=False, external_http_checks=False)
    service.apply_external_http_checks(True)
    assert service._settings.external_lookups is False
    assert service._settings.external_http_checks is True


def test_applying_service_check_settings_updates_policy_lookups_and_resolvers() -> None:
    service = ServiceCheckService.__new__(ServiceCheckService)
    service._settings = Settings(
        external_lookups=False,
        external_http_checks=False,
        dns_resolver=None,
        dns_resolver_secondary=None,
    )
    service.apply_service_check_settings(
        external_http_checks=True,
        external_lookups=True,
        dns_resolver=" 1.1.1.1 ",
        dns_resolver_secondary=" 8.8.8.8 ",
    )
    assert service._settings.external_http_checks is True
    assert service._settings.external_lookups is True
    assert service._settings.dns_resolver == "1.1.1.1"
    assert service._settings.dns_resolver_secondary == "8.8.8.8"


@pytest.mark.parametrize("source", ["DNS", "SMTP", "TLS"])
def test_external_service_switch_allows_dns_smtp_and_tls(source: str) -> None:
    checks._require_network_access(
        "example.com",
        Settings(external_lookups=False, external_http_checks=True),
        source=source,
    )


def test_dns_check_uses_secondary_resolver_and_accepts_fallback_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def query(
        _name: str,
        _record_type: str,
        *,
        resolver: str | None,
        fallback_resolver: str | None,
        timeout: float,
    ) -> object:
        captured.update(
            resolver=resolver,
            fallback_resolver=fallback_resolver,
            timeout=timeout,
        )
        return type(
            "Lookup",
            (),
            {
                "records": (),
                "error": None,
                "resolver": "8.8.8.8",
                "record_type": "A",
                "duration_ms": 1,
            },
        )()

    monkeypatch.setattr(checks, "query_dns", query)
    result = checks._dns_check(
        {},
        "example.com",
        Settings(
            external_lookups=False,
            external_http_checks=True,
            dns_resolver="1.1.1.1",
            dns_resolver_secondary="8.8.8.8",
        ),
    )
    assert result.ok
    assert captured["resolver"] == "1.1.1.1"
    assert captured["fallback_resolver"] == "8.8.8.8"


def test_smtp_timeout_error_reports_target_port_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class TimeoutSmtp:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> TimeoutSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            pass

        def connect(self, *_args: object, **_kwargs: object) -> tuple[int, bytes]:
            raise TimeoutError

    monkeypatch.setattr(checks.smtplib, "SMTP", TimeoutSmtp)
    result = checks.run_service_check(
        "smtp",
        {"port": 25, "timeout_seconds": 10},
        "smtp.example.com",
        settings=Settings(external_lookups=False, external_http_checks=True),
    )
    assert "SMTP smtp.example.com:25 during connect after 10s" in (result.error or "")


def test_smtp_timeout_error_reports_operation_phase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class TimeoutSmtp:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> TimeoutSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            pass

        def connect(self, *_args: object, **_kwargs: object) -> tuple[int, bytes]:
            return 220, b"ready"

        def ehlo(self, *_args: object, **_kwargs: object) -> tuple[int, bytes]:
            raise TimeoutError

    monkeypatch.setattr(checks.smtplib, "SMTP", TimeoutSmtp)
    result = checks.run_service_check(
        "smtp",
        {"port": 587, "timeout_seconds": 7},
        "smtp.example.com",
        settings=Settings(external_lookups=False, external_http_checks=True),
    )
    assert "SMTP smtp.example.com:587 during EHLO after 7s" in (result.error or "")


def test_smtp_implicit_tls_uses_smtp_ssl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    class FakeSmtpSsl:
        def __init__(self, *, timeout: int) -> None:
            calls.append(f"timeout:{timeout}")

        def __enter__(self) -> FakeSmtpSsl:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def connect(self, host: str, port: int) -> tuple[int, bytes]:
            calls.append(f"connect:{host}:{port}")
            return 220, b"ready"

        def ehlo(self, _name: str) -> tuple[int, bytes]:
            calls.append("ehlo")
            return 250, b"ready"

    monkeypatch.setattr(checks.smtplib, "SMTP_SSL", FakeSmtpSsl)
    result = checks.run_service_check(
        "smtp",
        {"port": 465, "implicit_tls": True, "starttls": False},
        "smtp.example.com",
        settings=Settings(external_lookups=False, external_http_checks=True),
    )
    assert result.ok
    assert result.details["implicit_tls"] is True
    assert calls == ["timeout:10", "connect:smtp.example.com:465", "ehlo"]
