"""Public access, backup and hardening schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HardeningStatus(BaseModel):
    public_status_enabled: bool
    public_profile_firewall_explicit: bool
    backup_enabled: bool
    backup_interval_hours: int
    backup_retention_count: int
    log_max_bytes: int
    log_backup_count: int


class HardeningUpdate(BaseModel):
    public_status_enabled: bool
    public_profile_firewall_explicit: bool
    backup_enabled: bool
    backup_interval_hours: int = Field(ge=1, le=720)
    backup_retention_count: int = Field(ge=1, le=365)
    log_max_bytes: int = Field(ge=1024, le=104857600)
    log_backup_count: int = Field(ge=1, le=100)


class BackupRead(BaseModel):
    id: int
    kind: str
    status: str
    sha256: str
    size_bytes: int
    encrypted: bool
    verified: bool
    file_name: str
    error_detail: str | None
    created_at: datetime


class RestoreWrite(BaseModel):
    backup_id: int = Field(gt=0)
    confirmation: Literal["RESTORE"] = "RESTORE"
