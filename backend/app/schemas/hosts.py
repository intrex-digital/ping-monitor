"""Request and response types for the host API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.targets import TargetStateRead


class HostRead(BaseModel):
    """A host as the interface sees it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    group_name: str | None = None
    notes: str | None = None
    enabled: bool
    created_at: datetime
    updated_at: datetime
    target_id: int | None = None
    subnet: str | None = None
    tags_json: dict[str, object] = Field(default_factory=dict)
    protocol: Literal["icmp", "tcp", "udp"] = "icmp"
    port: int | None = None
    interval_ms: int = 5000
    timeout_ms: int = 1000
    payload_bytes: int = 56
    df_flag: bool = False
    dscp: int = 0
    dns_check_enabled: bool = False
    auto_trace_profile: Literal["default", "clean", "noisy"] = "default"
    alert_overrides_json: dict[str, object] = Field(default_factory=dict)
    state: TargetStateRead | None = None
    loss_10m: float | None = None


class HostCreate(BaseModel):
    """A host being added."""

    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=253)
    group_name: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    enabled: bool = True
    protocol: Literal["icmp", "tcp", "udp"] = "icmp"
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_ms: int = Field(default=5000, ge=1000, le=3600000)
    timeout_ms: int = Field(default=1000, ge=50, le=60000)
    payload_bytes: int = Field(default=56, ge=0, le=65507)
    df_flag: bool = False
    dscp: int = Field(default=0, ge=0, le=63)
    dns_check_enabled: bool = False
    subnet: str | None = Field(default=None, max_length=64)
    tags_json: dict[str, object] = Field(default_factory=dict)
    auto_trace_profile: Literal["default", "clean", "noisy"] = "default"
    alert_overrides_json: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _port_matches_protocol(self) -> HostCreate:
        _validate_port(self.protocol, self.port)
        return self


class HostUpdate(BaseModel):
    """A change to a host. Every field is optional, so `enabled` alone pauses a host."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, min_length=1, max_length=253)
    group_name: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    enabled: bool | None = None
    protocol: Literal["icmp", "tcp", "udp"] | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_ms: int | None = Field(default=None, ge=1000, le=3600000)
    timeout_ms: int | None = Field(default=None, ge=50, le=60000)
    payload_bytes: int | None = Field(default=None, ge=0, le=65507)
    df_flag: bool | None = None
    dscp: int | None = Field(default=None, ge=0, le=63)
    dns_check_enabled: bool | None = None
    subnet: str | None = Field(default=None, max_length=64)
    tags_json: dict[str, object] | None = None
    auto_trace_profile: Literal["default", "clean", "noisy"] | None = None
    alert_overrides_json: dict[str, object] | None = None


def _validate_port(protocol: str, port: int | None) -> None:
    if protocol == "icmp" and port is not None:
        raise ValueError("icmp targets must not have a port")
    if protocol in {"tcp", "udp"} and port is None:
        raise ValueError("tcp and udp targets need a port")
