"""Request and response types for the version 2 target API."""

from __future__ import annotations

import contextlib
import ipaddress
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Protocol = Literal["icmp", "tcp", "udp"]
HealthState = Literal["up", "degraded", "down", "unknown"]


class TargetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    host_or_ip: str
    site: str | None = None
    site_id: int | None = None
    notes: str | None = None
    subnet: str | None = None
    tags_json: dict[str, object] = Field(default_factory=dict)
    protocol: Protocol
    port: int | None = None
    interval_ms: int
    timeout_ms: int
    payload_bytes: int
    df_flag: bool
    dscp: int
    dns_check_enabled: bool
    auto_trace_profile: Literal["default", "clean", "noisy"] = "default"
    alert_overrides_json: dict[str, object] = Field(default_factory=dict)
    enabled: bool
    show_in_target_list: bool = True
    created_at: datetime
    updated_at: datetime


class TargetWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    host_or_ip: str = Field(min_length=1, max_length=253)
    site: str | None = Field(default=None, max_length=100)
    site_id: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=2000)
    subnet: str | None = Field(default=None, max_length=64)
    tags_json: dict[str, object] = Field(default_factory=dict)
    protocol: Protocol = "icmp"
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_ms: int = Field(default=5000, ge=1000, le=3600000)
    timeout_ms: int = Field(default=1000, ge=50, le=60000)
    payload_bytes: int = Field(default=56, ge=0, le=65507)
    df_flag: bool = False
    dscp: int = Field(default=0, ge=0, le=63)
    dns_check_enabled: bool = False
    auto_trace_profile: Literal["default", "clean", "noisy"] = "default"
    alert_overrides_json: dict[str, object] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def _port_matches_protocol(self) -> TargetWrite:
        with contextlib.suppress(ValueError):
            self.host_or_ip = str(ipaddress.ip_address(self.host_or_ip.strip()))
        if self.protocol == "icmp" and self.port is not None:
            raise ValueError("icmp targets must not have a port")
        if self.protocol in {"tcp", "udp"} and self.port is None:
            raise ValueError("tcp and udp targets need a port")
        return self


class TargetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    host_or_ip: str | None = Field(default=None, min_length=1, max_length=253)
    site: str | None = Field(default=None, max_length=100)
    site_id: int | None = Field(default=None, gt=0)
    subnet: str | None = Field(default=None, max_length=64)
    tags_json: dict[str, object] | None = None
    protocol: Protocol | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    interval_ms: int | None = Field(default=None, ge=1000, le=3600000)
    timeout_ms: int | None = Field(default=None, ge=50, le=60000)
    payload_bytes: int | None = Field(default=None, ge=0, le=65507)
    df_flag: bool | None = None
    dscp: int | None = Field(default=None, ge=0, le=63)
    dns_check_enabled: bool | None = None
    auto_trace_profile: Literal["default", "clean", "noisy"] | None = None
    alert_overrides_json: dict[str, object] | None = None
    enabled: bool | None = None
    show_in_target_list: bool | None = None

    @model_validator(mode="after")
    def _normalize_host(self) -> TargetUpdate:
        if self.host_or_ip is not None:
            with contextlib.suppress(ValueError):
                self.host_or_ip = str(ipaddress.ip_address(self.host_or_ip.strip()))
        return self


class TargetStateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    health_state: HealthState
    state_since: datetime
    last_rtt_us: int | None = None
    current_loss_streak: int
    flap_count_1h: int
    last_sample_at: datetime | None = None
    updated_at: datetime


class TargetSummary(TargetRead):
    state: TargetStateRead | None = None
    loss_10m: float | None = None
    firing_incidents: int = 0
    highest_severity: Literal["warning", "critical"] | None = None


class TargetSampleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ts: datetime
    status: int
    rtt_us: int | None = None
    dns_lookup_us: int | None = None
    ttl: int | None = None
    icmp_type: int | None = None
    icmp_code: int | None = None
    error_detail: str | None = None


class SeriesPoint(BaseModel):
    bucket_start: datetime
    sent_count: int
    ok_count: int
    loss_pct: float
    rtt_avg_us: float | None = None
    rtt_p95_us: int | None = None
    rtt_p99_us: int | None = None
    jitter_us: int | None = None


class SeriesRead(BaseModel):
    target_id: int
    range: str
    step: str
    points: list[SeriesPoint]


class WorkerRead(BaseModel):
    id: int
    name: str
    region_or_site: str | None = None
    status: str
    last_heartbeat_at: datetime | None = None
