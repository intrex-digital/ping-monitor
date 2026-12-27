"""API-token, metrics and export request/response shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ApiScope = Literal["read", "targets:write", "alerts:write", "metrics:read", "export"]


class ApiTokenWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[ApiScope] = Field(min_length=1, max_length=5)
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_token(self) -> ApiTokenWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a token name")
        if len(set(self.scopes)) != len(self.scopes):
            raise ValueError("Scopes must be unique")
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("Token expiry must include a timezone")
        return self


class ApiTokenRead(BaseModel):
    id: int
    name: str
    prefix: str
    scopes: list[str]
    enabled: bool
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiTokenCreated(ApiTokenRead):
    token: str


class ExportQuery(BaseModel):
    scope: Literal["targets", "incidents", "telemetry", "topology"] = "targets"
