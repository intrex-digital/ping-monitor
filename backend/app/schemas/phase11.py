"""Users, roles, 2FA and directory authentication schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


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
    directory_subject: str | None
    failed_attempts: int
    locked_until: datetime | None
    site_ids: list[int] = Field(default_factory=list)
    created_at: datetime


class TotpSetupRead(BaseModel):
    secret: str
    provisioning_uri: str


class TotpVerifyWrite(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class DirectoryConfigWrite(BaseModel):
    enabled: bool = False
    kind: Literal["ldap", "ad"] = "ldap"
    server: str | None = Field(default=None, max_length=253)
    base_dn: str | None = Field(default=None, max_length=512)
    bind_user: str | None = Field(default=None, max_length=512)
    bind_password: str | None = Field(default=None, max_length=2000)
    allowed_group: str | None = Field(default=None, max_length=512)
    user_filter: str = "(sAMAccountName={username})"

    @model_validator(mode="after")
    def validate_directory(self) -> DirectoryConfigWrite:
        if self.enabled and (not self.server or not self.base_dn):
            raise ValueError("Directory server and base DN are required")
        return self


class DirectoryConfigRead(BaseModel):
    enabled: bool
    kind: str
    server: str | None
    base_dn: str | None
    bind_user: str | None
    allowed_group: str | None
    user_filter: str
