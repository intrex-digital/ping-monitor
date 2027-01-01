"""The adjustable settings, and applying them to the running engine and lookup tools.

The values live in the settings table so they survive a restart, and a change is pushed into the
engine and lookup service immediately, which is what the Settings screen promises.
"""

import os
from dataclasses import dataclass, replace
from typing import Any, Final, Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import (
    DNS_RESOLVER_ENV,
    DNS_RESOLVER_SECONDARY_ENV,
    EXTERNAL_LOOKUPS_ENV,
    IPINFO_TOKEN_ENV,
    PORT_SCAN_REMOTE_ENV,
    RDAP_LOOKUPS_ENV,
    SNTP_SERVER_ENV,
    get_settings,
)
from app.core.credentials import (
    CredentialError,
    clear_ipinfo_token,
    read_ipinfo_token,
    write_ipinfo_token,
)
from app.core.database import session_scope
from app.repositories import SettingRepository

#: The values the Settings screen edits, with the defaults from ARCHITECTURE.md and DESIGN.md.
DEFAULTS: Final[dict[str, Any]] = {
    "interval_seconds": 5.0,
    "retry_seconds": 2.0,
    "timeout_ms": 1000,
    "failure_threshold": 3,
    "warning_latency_ms": 150,
    "warning_loss_percent": 2.0,
    "external_lookups": False,
    "external_http_checks": False,
    "rdap_lookups": False,
    "port_scan_remote": False,
    "sntp_server": "",
    "dns_resolver": "",
    "dns_resolver_secondary": "",
    "public_status_enabled": True,
    "public_profile_firewall_explicit": False,
    "backup_enabled": False,
    "backup_interval_hours": 24,
    "backup_retention_count": 30,
    "log_max_bytes": 10 * 1024 * 1024,
    "log_backup_count": 5,
}


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the Settings screen can change."""

    interval_seconds: float
    retry_seconds: float
    timeout_ms: int
    failure_threshold: int
    warning_latency_ms: int
    warning_loss_percent: float
    external_lookups: bool = False
    external_http_checks: bool = False
    rdap_lookups: bool = False
    port_scan_remote: bool = False
    sntp_server: str = ""
    dns_resolver: str = ""
    dns_resolver_secondary: str = ""
    ipinfo_configured: bool = False
    public_status_enabled: bool = True
    public_profile_firewall_explicit: bool = False
    backup_enabled: bool = False
    backup_interval_hours: int = 24
    backup_retention_count: int = 30
    log_max_bytes: int = 10 * 1024 * 1024
    log_backup_count: int = 5

    def as_dict(self) -> dict[str, Any]:
        return {
            "interval_seconds": self.interval_seconds,
            "retry_seconds": self.retry_seconds,
            "timeout_ms": self.timeout_ms,
            "failure_threshold": self.failure_threshold,
            "warning_latency_ms": self.warning_latency_ms,
            "warning_loss_percent": self.warning_loss_percent,
            "external_lookups": self.external_lookups,
            "external_http_checks": self.external_http_checks,
            "rdap_lookups": self.rdap_lookups,
            "port_scan_remote": self.port_scan_remote,
            "sntp_server": self.sntp_server,
            "dns_resolver": self.dns_resolver,
            "dns_resolver_secondary": self.dns_resolver_secondary,
            "public_status_enabled": self.public_status_enabled,
            "public_profile_firewall_explicit": self.public_profile_firewall_explicit,
            "backup_enabled": self.backup_enabled,
            "backup_interval_hours": self.backup_interval_hours,
            "backup_retention_count": self.backup_retention_count,
            "log_max_bytes": self.log_max_bytes,
            "log_backup_count": self.log_backup_count,
        }


class SettingsApplier(Protocol):
    """What the settings service needs from the running engine."""

    def apply_settings(
        self,
        *,
        interval_seconds: float,
        retry_seconds: float,
        timeout_ms: int,
        failure_threshold: int,
    ) -> None:
        """Take effect without a restart."""
        ...


class LookupSettingsApplier(Protocol):
    """What the settings service needs from the lookup tool service."""

    def apply_lookup_settings(
        self,
        *,
        external_lookups: bool,
        rdap_lookups: bool,
        port_scan_remote: bool,
        sntp_server: str,
        dns_resolver: str,
        dns_resolver_secondary: str = "",
    ) -> None:
        """Take effect immediately without restarting the service."""
        ...


class ServiceCheckSettingsApplier(Protocol):
    """What the settings service needs from the service-check service."""

    def apply_service_check_settings(
        self,
        *,
        external_http_checks: bool,
        external_lookups: bool,
        dns_resolver: str,
        dns_resolver_secondary: str,
    ) -> None:
        """Take service-check policy and resolver settings effect without a restart."""
        ...


def _env_defaults() -> dict[str, Any]:
    env = get_settings()
    values: dict[str, Any] = {}
    if EXTERNAL_LOOKUPS_ENV in os.environ:
        values["external_lookups"] = env.external_lookups
    if RDAP_LOOKUPS_ENV in os.environ:
        values["rdap_lookups"] = env.rdap_lookups
    if PORT_SCAN_REMOTE_ENV in os.environ:
        values["port_scan_remote"] = env.port_scan_remote
    if SNTP_SERVER_ENV in os.environ:
        values["sntp_server"] = env.sntp_server or ""
    if DNS_RESOLVER_ENV in os.environ:
        values["dns_resolver"] = env.dns_resolver or ""
    if DNS_RESOLVER_SECONDARY_ENV in os.environ:
        values["dns_resolver_secondary"] = env.dns_resolver_secondary or ""
    return values


def _has_ipinfo_token() -> bool:
    if (os.environ.get(IPINFO_TOKEN_ENV) or "").strip():
        return True
    try:
        return bool(read_ipinfo_token())
    except CredentialError:
        return False


def _settings_from(values: dict[str, Any]) -> Settings:
    return Settings(
        interval_seconds=float(values["interval_seconds"]),
        retry_seconds=float(values["retry_seconds"]),
        timeout_ms=int(values["timeout_ms"]),
        failure_threshold=int(values["failure_threshold"]),
        warning_latency_ms=int(values["warning_latency_ms"]),
        warning_loss_percent=float(values["warning_loss_percent"]),
        external_lookups=bool(values.get("external_lookups", False)),
        external_http_checks=bool(values.get("external_http_checks", False)),
        rdap_lookups=bool(values.get("rdap_lookups", False)),
        port_scan_remote=bool(values.get("port_scan_remote", False)),
        sntp_server=str(values.get("sntp_server") or "").strip(),
        dns_resolver=str(values.get("dns_resolver") or "").strip(),
        dns_resolver_secondary=str(values.get("dns_resolver_secondary") or "").strip(),
        public_status_enabled=bool(values.get("public_status_enabled", True)),
        public_profile_firewall_explicit=bool(
            values.get("public_profile_firewall_explicit", False)
        ),
        backup_enabled=bool(values.get("backup_enabled", False)),
        backup_interval_hours=int(values.get("backup_interval_hours", 24)),
        backup_retention_count=int(values.get("backup_retention_count", 30)),
        log_max_bytes=int(values.get("log_max_bytes", 10 * 1024 * 1024)),
        log_backup_count=int(values.get("log_backup_count", 5)),
    )


class SettingsService:
    """Reads, writes and applies the settings."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        runner: SettingsApplier | None = None,
        tools: LookupSettingsApplier | None = None,
        service_checks: ServiceCheckSettingsApplier | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._runner = runner
        self._tools = tools
        self._service_checks = service_checks

    async def read(self) -> Settings:
        """The stored settings, with environment and product defaults filling any gap."""
        async with session_scope(self._session_factory) as session:
            stored = await SettingRepository(session).all()

        base = _settings_from({**DEFAULTS, **stored, **_env_defaults()})
        external_http_checks = base.external_http_checks
        if EXTERNAL_LOOKUPS_ENV in os.environ:
            external_http_checks = base.external_lookups
        return replace(
            base,
            external_http_checks=external_http_checks,
            ipinfo_configured=_has_ipinfo_token(),
        )

    async def update(
        self,
        changes: Settings,
        *,
        ipinfo_token: str | None = None,
    ) -> Settings:
        """Store the settings and apply them to the running engine and lookup tools."""
        if ipinfo_token is not None:
            if ipinfo_token.strip():
                write_ipinfo_token(ipinfo_token)
            else:
                clear_ipinfo_token()
            get_settings.cache_clear()

        async with session_scope(self._session_factory) as session:
            repository = SettingRepository(session)
            for key, value in changes.as_dict().items():
                await repository.set(key, value)

        if self._runner is not None:
            self._runner.apply_settings(
                interval_seconds=changes.interval_seconds,
                retry_seconds=changes.retry_seconds,
                timeout_ms=changes.timeout_ms,
                failure_threshold=changes.failure_threshold,
            )

        effective = replace(changes, **_env_defaults())
        external_http_checks = effective.external_http_checks
        if EXTERNAL_LOOKUPS_ENV in os.environ:
            external_http_checks = effective.external_lookups
        effective = replace(effective, external_http_checks=external_http_checks)

        if self._tools is not None:
            self._tools.apply_lookup_settings(
                external_lookups=effective.external_lookups,
                rdap_lookups=effective.rdap_lookups,
                port_scan_remote=effective.port_scan_remote,
                sntp_server=effective.sntp_server,
                dns_resolver=effective.dns_resolver,
                dns_resolver_secondary=effective.dns_resolver_secondary,
            )

        if self._service_checks is not None:
            self._service_checks.apply_service_check_settings(
                external_http_checks=external_http_checks,
                external_lookups=effective.external_lookups,
                dns_resolver=effective.dns_resolver,
                dns_resolver_secondary=effective.dns_resolver_secondary,
            )

        return replace(effective, ipinfo_configured=_has_ipinfo_token())


__all__ = [
    "DEFAULTS",
    "LookupSettingsApplier",
    "ServiceCheckSettingsApplier",
    "Settings",
    "SettingsApplier",
    "SettingsService",
]
