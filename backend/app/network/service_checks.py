"""Bounded network clients for application-layer service checks."""

from __future__ import annotations

import ipaddress
import os
import smtplib
import socket
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from app.core.config import Settings, get_settings
from app.network.lookup.cache import TtlCache
from app.network.lookup.dns_rr import DnsResponseError, query_dns
from app.network.lookup.errors import LookupToolError
from app.network.lookup.rdap import DomainWhoisResult, lookup_domain_rdap
from app.network.lookup.validation import validate_domain
from app.services.lookups import LookupPolicy


@dataclass(frozen=True, slots=True)
class ServiceCheckOutcome:
    ok: bool
    status: str
    details: dict[str, object]
    error: str | None = None
    severity: str | None = None


class SmtpTimeoutError(TimeoutError):
    """A timeout with the SMTP operation that timed out."""

    def __init__(self, phase: str, host: str, port: int, timeout: int) -> None:
        self.phase = phase
        self.host = host
        self.port = port
        self.timeout = timeout
        super().__init__(f"SMTP {phase} timed out")


class _HttpResponse(Protocol):
    code: int
    headers: Message

    def __enter__(self) -> _HttpResponse: ...

    def __exit__(self, *args: object) -> None: ...

    def read(self, size: int = -1) -> bytes: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        response: object,
        code: int,
        message: str,
        headers: object,
        new_url: str,
    ) -> None:
        return None


_DOMAIN_CACHE: TtlCache[object] = TtlCache(max_entries=512)
_LOCAL_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("::1/128"),
)


def _require_network_access(host: str, settings: Settings, *, source: str) -> None:
    if source == "HTTP":
        policy_enabled = settings.external_http_checks
    elif source in {"DNS", "SMTP", "TLS"}:
        policy_enabled = settings.external_http_checks or settings.external_lookups
    else:
        policy_enabled = settings.external_lookups

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if host.lower() == "localhost":
            return
        validate_domain(host)
        try:
            resolved = {
                ipaddress.ip_address(sockaddr[0])
                for *_, sockaddr in socket.getaddrinfo(
                    host, None, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM
                )
            }
        except OSError:
            resolved = set()
        if resolved:
            def is_local(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
                return any(
                    address.version == network.version and address in network
                    for network in _LOCAL_NETWORKS
                )

            local_addresses = {address for address in resolved if is_local(address)}
            if len(local_addresses) == len(resolved):
                return
            if any(not is_local(address) and not address.is_global for address in resolved):
                raise PermissionError(
                    "the destination address is not a routable service endpoint"
                ) from None
            if policy_enabled:
                return
        if not policy_enabled:
            raise PermissionError(
                f"external {source} checks are disabled; "
                + (
                    "enable external HTTP checks in Settings"
                    if source == "HTTP"
                    else "set PINGMONITOR_EXTERNAL_LOOKUPS=1"
                )
            ) from None
        return

    if any(
        address.version == network.version and address in network for network in _LOCAL_NETWORKS
    ):
        return
    if not address.is_global:
        raise PermissionError("the destination address is not a routable service endpoint")
    if not policy_enabled:
        raise PermissionError(
            f"external {source} checks are disabled; "
            + (
                "enable external HTTP checks in Settings"
                if source == "HTTP"
                else "set PINGMONITOR_EXTERNAL_LOOKUPS=1"
            )
        )


def _config_int(config: Mapping[str, object], key: str, default: int) -> int:
    value = config.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    return value


def _config_bool(config: Mapping[str, object], key: str, default: bool) -> bool:
    value = config.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be a boolean")
    return value


def _config_str(config: Mapping[str, object], key: str, default: str) -> str:
    value = config.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string")
    return value


def _default_http_url(host: str) -> str:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        authority = host
    else:
        authority = f"[{host}]" if address.version == 6 else host
    return f"https://{authority}/"


def _http_check(
    config: dict[str, object], target_host: str, settings: Settings
) -> ServiceCheckOutcome:
    url = _config_str(config, "url", "") or _default_http_url(target_host)
    method = _config_str(config, "method", "GET")
    headers = config.get("headers", {})
    if not isinstance(headers, dict):
        raise ValueError("headers must be a mapping of strings")
    body_value = config.get("body")
    body = None if body_value is None else _config_str(config, "body", "").encode("utf-8")
    verify_tls = _config_bool(config, "verify_tls", True)
    max_redirects = _config_int(config, "max_redirects", 3)
    max_bytes = _config_int(config, "max_response_bytes", 1048576)
    timeout = _config_int(config, "timeout_seconds", 10)
    min_status = _config_int(config, "expected_status_min", 200)
    max_status = _config_int(config, "expected_status_max", 399)
    keyword_present = config.get("keyword_present")
    keyword_absent = config.get("keyword_absent")
    if keyword_present is not None and not isinstance(keyword_present, str):
        raise ValueError("keyword_present must be a string")
    if keyword_absent is not None and not isinstance(keyword_absent, str):
        raise ValueError("keyword_absent must be a string")
    ssl_context = ssl.create_default_context() if verify_tls else ssl._create_unverified_context()
    opener = build_opener(_NoRedirect(), HTTPSHandler(context=ssl_context))
    current_url = url
    current_method = method
    current_body = body
    forward_credentials = True
    redirects = 0

    while True:
        parts = urlsplit(current_url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username:
            raise ValueError("redirect destination is not a valid HTTP(S) URL")
        _ = parts.port
        _require_network_access(parts.hostname, settings, source="HTTP")
        resolved_headers: dict[str, str] = {}
        for key, value in headers.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError("request headers must contain string names and values")
            if not forward_credentials and key.lower() in {
                "authorization",
                "proxy-authorization",
                "cookie",
            }:
                continue
            header_value = value
            if header_value.startswith("${") and header_value.endswith("}"):
                variable = header_value[2:-1]
                secret = os.environ.get(variable)
                if secret is None:
                    raise ValueError(f"HTTP header environment variable {variable} is not set")
                header_value = secret
            resolved_headers[key] = header_value
        request = Request(
            current_url,
            data=current_body,
            headers=resolved_headers,
            method=current_method,
        )
        response: _HttpResponse
        try:
            response = cast(_HttpResponse, opener.open(request, timeout=timeout))
        except HTTPError as error:
            response = cast(_HttpResponse, error)
        except (URLError, TimeoutError, OSError, ssl.SSLError) as error:
            return ServiceCheckOutcome(
                False,
                "unreachable",
                {},
                f"HTTP request failed ({type(error).__name__})",
            )

        with response:
            status_code = response.code
            response_headers = response.headers
            location = response_headers.get("Location")
            if status_code in {301, 302, 303, 307, 308} and location:
                if redirects >= max_redirects:
                    return ServiceCheckOutcome(
                        False,
                        "redirect_limit",
                        {"status_code": status_code, "redirects": redirects},
                        "the response exceeded the configured redirect limit",
                    )
                current_url = urljoin(current_url, location)
                next_parts = urlsplit(current_url)
                if (
                    next_parts.scheme,
                    next_parts.hostname,
                    next_parts.port,
                ) != (parts.scheme, parts.hostname, parts.port):
                    forward_credentials = False
                redirects += 1
                rewrite_method = status_code == 303 or (
                    status_code in {301, 302} and current_method not in {"GET", "HEAD"}
                )
                if rewrite_method:
                    current_method = "GET"
                    current_body = None
                continue
            content = response.read(max_bytes + 1)

        truncated = len(content) > max_bytes
        body_text = content[:max_bytes].decode("utf-8", errors="replace")
        checks: dict[str, object] = {
            "status_code": status_code,
            "final_url": urlunsplit(
                (parts.scheme, parts.netloc, parts.path, "", "")
            ),
            "redirects": redirects,
            "response_bytes": min(len(content), max_bytes),
            "truncated": truncated,
            "tls_verified": parts.scheme != "https" or verify_tls,
        }
        expectation_errors: list[str] = []
        status_in_range = min_status <= status_code <= max_status
        if not status_in_range:
            expectation_errors.append(
                f"HTTP response status {status_code} was outside expected range "
                f"{min_status}-{max_status}"
            )
        passed = status_in_range
        if truncated:
            checks["size_limit_exceeded"] = True
            passed = False
        if keyword_present is not None:
            present = keyword_present in body_text
            checks["keyword_present"] = present
            if not present:
                expectation_errors.append(
                    f"HTTP response did not contain required keyword {keyword_present!r}"
                )
            passed = passed and present
        if keyword_absent is not None:
            absent = keyword_absent not in body_text
            checks["keyword_absent"] = absent
            if not absent:
                expectation_errors.append(
                    f"HTTP response contained forbidden keyword {keyword_absent!r}"
                )
            passed = passed and absent
        if truncated:
            expectation_errors.append("HTTP response exceeded the configured size limit")
        return ServiceCheckOutcome(
            passed,
            "ok" if passed else "assertion_failed",
            checks,
            None
            if passed
            else "; ".join(expectation_errors)
            or "one or more HTTP response expectations were not met",
        )


def _dns_check(
    config: dict[str, object], target_host: str, settings: Settings
) -> ServiceCheckOutcome:
    resolver_value = config.get("resolver")
    if resolver_value is not None and not isinstance(resolver_value, str):
        raise ValueError("resolver must be an IP address")
    resolver = resolver_value or settings.dns_resolver
    fallback_resolver = settings.dns_resolver_secondary
    if resolver is None and not (
        settings.external_http_checks or settings.external_lookups
    ):
        raise PermissionError(
            "DNS checks using the system resolver are disabled; configure a resolver or enable "
            "enable external service checks in Settings or set PINGMONITOR_EXTERNAL_LOOKUPS=1"
        )
    configured_resolvers = tuple(
        str(value)
        for value in (resolver, fallback_resolver)
        if value is not None and str(value).strip()
    )
    for configured_resolver in configured_resolvers:
        _require_network_access(configured_resolver, settings, source="DNS")
    query_name_value = config.get("query_name")
    if query_name_value is not None and not isinstance(query_name_value, str):
        raise ValueError("query_name must be a hostname")
    query_name = validate_domain(query_name_value or target_host)
    result = query_dns(
        query_name,
        _config_str(config, "record_type", "A"),
        resolver=None if resolver is None else str(resolver),
        fallback_resolver=(
            None if fallback_resolver is None else str(fallback_resolver)
        ),
        timeout=float(_config_int(config, "timeout_seconds", 3)),
    )
    answers = [record.value for record in result.records]
    expected_values = config.get("expected_answers", [])
    if not isinstance(expected_values, list) or any(
        not isinstance(value, str) for value in expected_values
    ):
        raise ValueError("expected_answers must be a list of strings")
    expected = expected_values
    resolver_matches = True
    if configured_resolvers:
        try:
            resolver_matches = ipaddress.ip_address(result.resolver) in {
                ipaddress.ip_address(value) for value in configured_resolvers
            }
        except ValueError:
            resolver_matches = result.resolver in configured_resolvers
    answers_match = not expected or set(expected).issubset(set(answers))
    passed = result.error is None and resolver_matches and answers_match
    details = {
        "query_name": query_name,
        "record_type": result.record_type,
        "resolver": result.resolver,
        "answers": answers[:20],
        "resolver_matches": resolver_matches,
        "answers_match": answers_match,
        "duration_ms": result.duration_ms,
    }
    return ServiceCheckOutcome(
        passed,
        "ok" if passed else "dns_mismatch" if result.error is None else "dns_error",
        details,
        result.error
        if result.error is not None
        else (
            None if passed else "DNS resolver or answer did not match the configured expectation"
        ),
    )


def _smtp_check(
    config: dict[str, object], target_host: str, settings: Settings
) -> ServiceCheckOutcome:
    _require_network_access(target_host, settings, source="SMTP")
    port = _config_int(config, "port", 25)
    timeout = _config_int(config, "timeout_seconds", 10)
    implicit_tls = _config_bool(config, "implicit_tls", port == 465)
    smtp_class = smtplib.SMTP_SSL if implicit_tls else smtplib.SMTP
    starttls = _config_bool(config, "starttls", True)
    if implicit_tls:
        starttls = False

    def timed(phase: str, operation: Callable[..., object]) -> object:
        try:
            return operation()
        except TimeoutError as error:
            raise SmtpTimeoutError(phase, target_host, port, timeout) from error

    with smtp_class(timeout=timeout) as client:
        code, response = cast(
            tuple[int, bytes],
            timed("connect", lambda: client.connect(target_host, port)),
        )
        if code != 220:
            raise ConnectionError(f"SMTP server returned {code}: {response!r}")
        code, response = cast(
            tuple[int, bytes],
            timed(
                "EHLO",
                lambda: client.ehlo(_config_str(config, "ehlo_name", "pingmonitor.local")),
            ),
        )
        if code >= 400:
            raise ConnectionError(f"SMTP EHLO failed with {code}: {response!r}")
        if starttls:
            if not client.has_extn("starttls"):
                raise ConnectionError("SMTP server does not advertise STARTTLS")
            timed("STARTTLS", lambda: client.starttls(context=ssl.create_default_context()))
            code, response = cast(
                tuple[int, bytes],
                timed(
                    "EHLO after STARTTLS",
                    lambda: client.ehlo(
                        _config_str(config, "ehlo_name", "pingmonitor.local")
                    ),
                ),
            )
            if code >= 400:
                raise ConnectionError(f"SMTP EHLO after STARTTLS failed with {code}: {response!r}")
        username = config.get("auth_username")
        password_env = config.get("auth_password_env")
        if (username is None) != (password_env is None):
            raise ValueError(
                "SMTP username and password environment reference must be set together"
            )
        if username is not None and password_env is not None:
            if not isinstance(username, str) or not isinstance(password_env, str):
                raise ValueError("SMTP credentials are invalid")
            password = os.environ.get(password_env)
            if password is None:
                raise ValueError(f"SMTP password environment variable {password_env} is not set")
            timed("authentication", lambda: client.login(username, password))
        return ServiceCheckOutcome(
            True,
            "ok",
            {
                "server_code": code,
                "starttls": starttls,
                "implicit_tls": implicit_tls,
                "authenticated": username is not None,
                "mail_sent": False,
            },
        )


def _tls_check(
    config: dict[str, object], target_host: str, settings: Settings
) -> ServiceCheckOutcome:
    _require_network_access(target_host, settings, source="TLS")
    port = _config_int(config, "port", 443)
    timeout = _config_int(config, "timeout_seconds", 10)
    context = ssl.create_default_context()
    with (
        socket.create_connection((target_host, port), timeout=timeout) as raw,
        context.wrap_socket(raw, server_hostname=target_host) as connection,
    ):
        certificate = connection.getpeercert() or {}
        not_after = certificate.get("notAfter")
        expiration = (
            datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), tz=UTC)
            if isinstance(not_after, str)
            else None
        )
        days_left = (
            None if expiration is None else (expiration.date() - datetime.now(UTC).date()).days
        )
        subject = cast(tuple[tuple[tuple[str, str], ...], ...], certificate.get("subject", ()))
        issuer = cast(tuple[tuple[tuple[str, str], ...], ...], certificate.get("issuer", ()))
        sans = cast(tuple[tuple[str, str], ...], certificate.get("subjectAltName", ()))
        cipher = connection.cipher()
        details: dict[str, object] = {
            "host": target_host,
            "port": port,
            "tls_version": connection.version() or "unknown",
            "cipher": cipher[0] if cipher is not None else None,
            "verify_chain": True,
            "subject": _certificate_name(subject),
            "issuer": _certificate_name(issuer),
            "sans": [f"{kind}:{value}" for kind, value in sans][:100],
        }
        if expiration is not None:
            details["expires_at"] = expiration.isoformat()
            details["days_left"] = days_left
        level, details["warning_window"] = _expiry_alert(days_left)
        return ServiceCheckOutcome(
            True,
            "expiry_critical" if level == "critical" else "expiry_warning" if level else "ok",
            details,
            severity=level,
        )


def _certificate_name(value: tuple[tuple[tuple[str, str], ...], ...]) -> str:
    return ", ".join(f"{name}={content}" for part in value for name, content in part)[:1000]


def _expiry_alert(days_left: int | None) -> tuple[str | None, int | None]:
    warning_window = next(
        (days for days in (7, 14, 30) if days_left is not None and days_left <= days), None
    )
    severity = (
        "critical"
        if days_left is not None and days_left <= 7
        else "warning"
        if days_left is not None and days_left <= 30
        else None
    )
    return severity, warning_window


def _parse_expiry(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _domain_check(
    config: dict[str, object],
    target_host: str,
    settings: Settings,
    *,
    lookup: Callable[..., DomainWhoisResult] = lookup_domain_rdap,
) -> ServiceCheckOutcome:
    policy_settings = (
        replace(settings, external_lookups=True, rdap_lookups=True)
        if settings.external_http_checks
        else settings
    )
    policy = LookupPolicy(policy_settings)
    policy.allow("rdap", scope="external")
    domain_value = config.get("domain")
    if domain_value is not None and not isinstance(domain_value, str):
        raise ValueError("domain must be a hostname")
    domain = validate_domain(domain_value or target_host)
    result = lookup(domain, cache=_DOMAIN_CACHE)
    expiration = _parse_expiry(result.expiration_date)
    if result.error is not None:
        return ServiceCheckOutcome(
            False,
            "lookup_error",
            {"domain": domain, "source": result.source, "cached": result.cached},
            result.error[:1000],
        )
    days_left = None if expiration is None else (expiration.date() - datetime.now(UTC).date()).days
    level, warning_window = _expiry_alert(days_left)
    details: dict[str, object] = {
        "domain": domain,
        "source": result.source,
        "cached": result.cached,
        "registrar": result.registrar,
    }
    if expiration is not None:
        details["expires_at"] = expiration.isoformat()
        details["days_left"] = days_left
        details["warning_window"] = warning_window
    return ServiceCheckOutcome(
        expiration is not None,
        (
            "expiry_critical"
            if level == "critical"
            else "expiry_warning"
            if level
            else "ok"
            if expiration is not None
            else "expiry_unknown"
        ),
        details,
        None if expiration is not None else "registration response contained no parseable expiry",
        level,
    )


def run_service_check(
    kind: str,
    config: dict[str, object],
    target_host: str,
    *,
    settings: Settings | None = None,
) -> ServiceCheckOutcome:
    """Run a validated check synchronously; callers should execute this off the event loop."""
    current = settings if settings is not None else get_settings()
    started = time.perf_counter()
    try:
        if kind == "http":
            outcome = _http_check(config, target_host, current)
        elif kind == "dns":
            outcome = _dns_check(config, target_host, current)
        elif kind == "smtp":
            outcome = _smtp_check(config, target_host, current)
        elif kind == "tls":
            outcome = _tls_check(config, target_host, current)
        elif kind == "domain":
            outcome = _domain_check(config, target_host, current)
        else:
            raise ValueError("unsupported service check kind")
    except ssl.SSLCertVerificationError as error:
        expired = "expired" in str(error).lower()
        outcome = ServiceCheckOutcome(
            False,
            "certificate_expired" if expired else "certificate_validation_failed",
            {},
            "TLS certificate has expired"
            if expired
            else "TLS certificate chain or hostname validation failed",
            "critical" if expired else None,
        )
    except PermissionError as error:
        outcome = ServiceCheckOutcome(False, "error", {}, str(error)[:1000])
    except (ValueError, LookupToolError, DnsResponseError) as error:
        outcome = ServiceCheckOutcome(
            False,
            "error",
            {},
            str(error)[:1000] or error.__class__.__name__,
        )
    except (OSError, smtplib.SMTPException) as error:
        context = ""
        if kind == "smtp":
            port = config.get("port", 25)
            timeout = config.get("timeout_seconds", 10)
            if isinstance(error, SmtpTimeoutError):
                context = (
                    f" for SMTP {error.host}:{error.port} during {error.phase} "
                    f"after {error.timeout}s"
                )
            else:
                context = f" for SMTP {target_host}:{port} after {timeout}s"
        elif kind == "http":
            context = f" for HTTP {config.get('url') or _default_http_url(target_host)}"
        elif kind == "tls":
            context = f" for TLS {target_host}:{config.get('port', 443)}"
        outcome = ServiceCheckOutcome(
            False,
            "error",
            {},
            f"network check failed ({type(error).__name__}){context}",
        )
    duration_ms = max(0, round((time.perf_counter() - started) * 1000))
    details = {**outcome.details, "duration_ms": duration_ms}
    return ServiceCheckOutcome(
        outcome.ok,
        outcome.status,
        details,
        outcome.error,
        outcome.severity,
    )


__all__ = ["ServiceCheckOutcome", "run_service_check"]
