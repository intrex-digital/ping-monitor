"""Validated request and response schemas for application-layer service checks."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

ServiceCheckKind = Literal["http", "dns", "smtp", "tls", "domain"]
DnsRecordType = Literal["A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "PTR", "SRV", "CAA"]
HttpMethod = Literal["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


class HttpCheckConfig(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    method: HttpMethod = "GET"
    headers: dict[str, str] = Field(default_factory=dict)
    body: str | None = Field(default=None, max_length=16384)
    expected_status_min: int = Field(default=200, ge=100, le=599)
    expected_status_max: int = Field(default=399, ge=100, le=599)
    keyword_present: str | None = Field(default=None, max_length=512)
    keyword_absent: str | None = Field(default=None, max_length=512)
    verify_tls: bool = True
    max_redirects: int = Field(default=3, ge=0, le=5)
    max_response_bytes: int = Field(default=1048576, ge=1, le=1048576)
    timeout_seconds: int = Field(default=10, ge=1, le=30)

    @field_validator("headers")
    @classmethod
    def _bounded_headers(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 30:
            raise ValueError("at most 30 request headers are allowed")
        forbidden = {"host", "content-length", "transfer-encoding", "connection"}
        for name, content in value.items():
            if (
                not name
                or len(name) > 128
                or "\r" in name
                or "\n" in name
                or name.lower() in forbidden
                or len(content) > 4096
                or "\r" in content
                or "\n" in content
            ):
                raise ValueError("request headers contain an invalid or forbidden value")
            if (
                name.lower() in {"authorization", "proxy-authorization", "cookie"}
                and re.fullmatch(r"\$\{[A-Z][A-Z0-9_]{0,127}\}", content) is None
            ):
                raise ValueError(
                    f"{name} must reference a secret environment variable, not store a secret"
                )
        return value

    @field_validator("url")
    @classmethod
    def _valid_http_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username:
            raise ValueError("URL must be an absolute HTTP or HTTPS URL without user information")
        if parts.password or parts.fragment:
            raise ValueError("URL must not contain a password or fragment")
        return value

    @model_validator(mode="after")
    def _consistent_expectations(self) -> HttpCheckConfig:
        if self.expected_status_min > self.expected_status_max:
            raise ValueError("expected_status_min must not exceed expected_status_max")
        if self.keyword_present is not None and self.keyword_present == self.keyword_absent:
            raise ValueError("present and absent keywords must be different")
        if self.body is not None and self.method in {"GET", "HEAD"} and self.body:
            raise ValueError("GET and HEAD checks cannot have a request body")
        return self


class DnsCheckConfig(BaseModel):
    query_name: str | None = Field(default=None, max_length=253)
    record_type: DnsRecordType = "A"
    expected_answers: list[str] = Field(default_factory=list, max_length=20)
    resolver: str | None = Field(default=None, max_length=64)
    timeout_seconds: int = Field(default=3, ge=1, le=10)


class SmtpCheckConfig(BaseModel):
    port: int = Field(default=25, ge=1, le=65535)
    starttls: bool = True
    implicit_tls: bool = False
    ehlo_name: str = Field(default="pingmonitor.local", min_length=1, max_length=253)
    auth_username: str | None = Field(default=None, max_length=256)
    auth_password_env: str | None = Field(default=None, max_length=128)
    timeout_seconds: int = Field(default=10, ge=1, le=30)

    @field_validator("auth_password_env")
    @classmethod
    def _valid_secret_reference(cls, value: str | None) -> str | None:
        if value is not None and re.fullmatch(r"[A-Z][A-Z0-9_]{0,127}", value) is None:
            raise ValueError("auth_password_env must be an uppercase environment variable name")
        return value

    @model_validator(mode="after")
    def _auth_pair(self) -> SmtpCheckConfig:
        if (self.auth_username is None) != (self.auth_password_env is None):
            raise ValueError("SMTP auth_username and auth_password_env must be set together")
        return self

    @model_validator(mode="after")
    def _tls_modes(self) -> SmtpCheckConfig:
        if self.starttls and self.implicit_tls:
            raise ValueError("SMTP starttls and implicit_tls cannot both be enabled")
        return self


class TlsCheckConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    port: int = Field(default=443, ge=1, le=65535)
    timeout_seconds: int = Field(default=10, ge=1, le=30)


class DomainCheckConfig(BaseModel):
    domain: str | None = Field(default=None, max_length=253)

    @field_validator("domain")
    @classmethod
    def _valid_domain(cls, value: str | None) -> str | None:
        if value is None:
            return value
        candidate = value.strip().rstrip(".")
        labels = candidate.split(".")
        if (
            not candidate
            or len(candidate) > 253
            or len(labels) < 2
            or any(
                not label
                or len(label) > 63
                or re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label) is None
                for label in labels
            )
        ):
            raise ValueError("enter a valid fully qualified domain name")
        return candidate.lower()


_CONFIG_MODELS: dict[str, type[BaseModel]] = {
    "http": HttpCheckConfig,
    "dns": DnsCheckConfig,
    "smtp": SmtpCheckConfig,
    "tls": TlsCheckConfig,
    "domain": DomainCheckConfig,
}


def validate_check_config(kind: str, config: dict[str, object]) -> dict[str, object]:
    """Validate a kind-specific configuration and return its JSON-safe representation."""
    config_model = _CONFIG_MODELS.get(kind)
    if config_model is None:
        raise ValueError(f"unsupported service check kind: {kind}")
    model = config_model.model_validate(config)
    return model.model_dump(mode="json")


class ServiceCheckCreate(BaseModel):
    target_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    kind: ServiceCheckKind
    config: dict[str, object] = Field(default_factory=dict)
    interval_seconds: int = Field(default=300, ge=30, le=86400)
    enabled: bool = True

    @field_validator("config")
    @classmethod
    def _validate_config(cls, value: dict[str, object], info: ValidationInfo) -> dict[str, object]:
        kind = info.data.get("kind")
        if kind is None:
            return value
        return validate_check_config(kind, value)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("enter a name for the service check")
        return cleaned


class ServiceCheckUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    config: dict[str, object] | None = None
    interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("enter a name for the service check")
        return cleaned


class ServiceCheckRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    name: str
    kind: ServiceCheckKind
    config_json: dict[str, object]
    interval_seconds: int
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ServiceCheckResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    check_id: int
    target_id: int
    checked_at: datetime
    ok: bool
    duration_ms: int
    status: str
    details_json: dict[str, object]
    error_detail: str | None


class ServiceCheckRollupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    check_id: int
    target_id: int
    bucket_start: datetime
    sent_count: int
    ok_count: int
    total_duration_ms: int
    max_duration_ms: int


__all__ = [
    "DnsCheckConfig",
    "DomainCheckConfig",
    "HttpCheckConfig",
    "ServiceCheckCreate",
    "ServiceCheckKind",
    "ServiceCheckRead",
    "ServiceCheckResultRead",
    "ServiceCheckRollupRead",
    "ServiceCheckUpdate",
    "SmtpCheckConfig",
    "TlsCheckConfig",
    "validate_check_config",
]
