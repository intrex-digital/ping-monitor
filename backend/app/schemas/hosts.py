"""Request and response types for the host API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


class HostCreate(BaseModel):
    """A host being added."""

    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=253)
    group_name: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    enabled: bool = True


class HostUpdate(BaseModel):
    """A change to a host. Every field is optional, so `enabled` alone pauses a host."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, min_length=1, max_length=253)
    group_name: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    enabled: bool | None = None
