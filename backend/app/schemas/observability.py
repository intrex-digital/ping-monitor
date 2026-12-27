"""Validated SNMP, trap/syslog and pattern-rule API shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SnmpProfileWrite(BaseModel):
    target_id: int = Field(gt=0)
    version: Literal["v2c", "v3"]
    port: int = Field(default=161, ge=1, le=65535)
    interval_seconds: int = Field(default=300, ge=30, le=86400)
    enabled: bool = True
    community: str | None = Field(default=None, min_length=1, max_length=256)
    username: str | None = Field(default=None, min_length=1, max_length=256)
    auth_key: str | None = Field(default=None, min_length=1, max_length=256)
    privacy_key: str | None = Field(default=None, min_length=1, max_length=256)
    auth_protocol: Literal["none", "sha", "sha224", "sha256", "sha384", "sha512"] = "none"
    privacy_protocol: Literal["none", "des", "aes128", "aes192", "aes256"] = "none"

    @model_validator(mode="after")
    def validate_credentials(self) -> SnmpProfileWrite:
        if self.version == "v2c":
            if not self.community:
                raise ValueError("Enter the SNMPv2c community")
        elif not self.username:
            raise ValueError("Enter the SNMPv3 username")
        if self.auth_protocol != "none" and not self.auth_key:
            raise ValueError("Enter the SNMPv3 authentication key")
        if self.privacy_protocol != "none" and not self.privacy_key:
            raise ValueError("Enter the SNMPv3 privacy key")
        return self


class SnmpProfileRead(BaseModel):
    id: int
    target_id: int
    version: str
    port: int
    interval_seconds: int
    enabled: bool
    next_poll_at: datetime | None
    last_poll_at: datetime | None
    last_error: str | None
    configured: bool = True


class SnmpSampleRead(BaseModel):
    id: int
    target_id: int
    sampled_at: datetime
    uptime_ticks: int | None
    cpu_pct: float | None
    memory_pct: float | None
    temperature_c: float | None
    ups_status: str | None
    battery_pct: float | None
    interfaces_json: list[dict[str, object]]
    unknown_oids_json: list[str]


class TrapRead(BaseModel):
    id: int
    target_id: int | None
    source_ip: str
    normalized_oid: str
    values_json: dict[str, object]
    recognized: bool
    received_at: datetime


class SyslogEventRead(BaseModel):
    id: int
    target_id: int | None
    source_ip: str
    hostname: str | None
    facility: int
    severity: int
    program: str | None
    message: str
    raw_hash: str
    received_at: datetime


class PatternRuleWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_kind: Literal["trap", "syslog"]
    pattern: str = Field(min_length=1, max_length=512)
    severity: Literal["warning", "critical"] = "warning"
    target_id: int | None = Field(default=None, gt=0)
    enabled: bool = True

    @model_validator(mode="after")
    def clean(self) -> PatternRuleWrite:
        self.name = self.name.strip()
        self.pattern = self.pattern.strip()
        if not self.name or not self.pattern:
            raise ValueError("Enter a rule name and pattern")
        return self


class PatternRuleRead(BaseModel):
    id: int
    name: str
    source_kind: str
    pattern: str
    severity: str
    target_id: int | None
    enabled: bool
