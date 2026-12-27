"""Configuration backup and server-agent API shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ConfigBackupProfileWrite(BaseModel):
    target_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    protocol: Literal["ssh", "telnet"] = "ssh"
    vendor: Literal["cisco_ios", "cisco_nxos", "juniper_junos", "generic"] = "generic"
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=2000)
    host_key: str | None = Field(default=None, max_length=4096)
    interval_seconds: int = Field(default=86400, ge=300, le=604800)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_backup(self) -> ConfigBackupProfileWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a backup profile name")
        if self.protocol == "telnet":
            raise ValueError("Telnet backup is disabled; use SSH")
        if not self.username or not self.password:
            raise ValueError("Enter SSH username and password")
        if not self.host_key or not self.host_key.strip():
            raise ValueError("Enter and verify a host key before enabling SSH backup")
        return self


class ConfigBackupProfileRead(BaseModel):
    id: int
    target_id: int
    name: str
    protocol: str
    vendor: str
    port: int
    host_key: str | None
    interval_seconds: int
    enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None
    last_error: str | None
    configured: bool = True


class ConfigSnapshotRead(BaseModel):
    id: int
    profile_id: int
    target_id: int
    status: str
    sha256: str
    content_hash: str
    content: str | None
    diff_from_previous: str | None
    error_detail: str | None
    captured_at: datetime


class ServerAgentEnrollWrite(BaseModel):
    target_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    platform: Literal["windows", "linux"]
    agent_version: str = Field(default="1.0.0", min_length=1, max_length=32)


class ServerAgentEnrollRead(BaseModel):
    id: int
    target_id: int
    name: str
    platform: str
    agent_version: str
    status: str
    enrollment_token: str


class ServerAgentRead(BaseModel):
    id: int
    target_id: int
    name: str
    platform: str
    agent_version: str
    status: str
    last_heartbeat_at: datetime | None
    last_error: str | None
    enrolled: bool = True


class AgentHeartbeatWrite(BaseModel):
    agent_version: str = Field(min_length=1, max_length=32)
    token: str = Field(min_length=32, max_length=256)
    cpu_pct: float | None = Field(default=None, ge=0, le=100)
    memory_pct: float | None = Field(default=None, ge=0, le=100)
    disk_pct: float | None = Field(default=None, ge=0, le=100)
    os_name: str | None = Field(default=None, max_length=200)
    process_json: dict[str, object] = Field(default_factory=dict)
    service_json: dict[str, object] = Field(default_factory=dict)


class AgentSampleRead(BaseModel):
    id: int
    agent_id: int
    target_id: int
    sampled_at: datetime
    cpu_pct: float | None
    memory_pct: float | None
    disk_pct: float | None
    os_name: str | None
    process_json: dict[str, object]
    service_json: dict[str, object]
