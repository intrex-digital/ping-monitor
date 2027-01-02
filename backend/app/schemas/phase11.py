"""Users, roles and 2FA schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class UserWrite(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=1024)
    role: Literal["admin", "operator", "viewer"] = "viewer"
    enabled: bool = True
    site_ids: list[int] = Field(default_factory=list, max_length=500)


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=12, max_length=1024)
    role: Literal["admin", "operator", "viewer"] | None = None
    enabled: bool | None = None
    site_ids: list[int] | None = Field(default=None, max_length=500)


class UserRead(BaseModel):
    id: int
    username: str
    role: str
    enabled: bool
    totp_enabled: bool
    failed_attempts: int
    locked_until: datetime | None
    site_ids: list[int] = Field(default_factory=list)
    created_at: datetime


class TotpSetupRead(BaseModel):
    secret: str
    provisioning_uri: str


class TotpVerifyWrite(BaseModel):
    code: str = Field(min_length=6, max_length=8)
