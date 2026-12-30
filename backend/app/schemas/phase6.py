"""Validated request and response shapes for inventory discovery, IPAM and mail tools."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IpamCalculateRequest(BaseModel):
    cidr: str = Field(min_length=7, max_length=43)


class IpamRangeRead(BaseModel):
    cidr: str
    network: str
    broadcast: str
    first_usable: str | None
    last_usable: str | None
    usable_count: int
    total_count: int


class IpReservationWrite(BaseModel):
    subnet: str = Field(min_length=7, max_length=43)
    address: str = Field(min_length=7, max_length=45)
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["reserved", "allocated", "dhcp"] = "reserved"
    mac: str | None = Field(default=None, max_length=17)
    owner: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    target_id: int | None = Field(default=None, gt=0)
    site_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def clean(self) -> IpReservationWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a reservation name")
        self.owner = self.owner.strip() or None if self.owner is not None else None
        self.notes = self.notes.strip() or None if self.notes is not None else None
        return self


class IpReservationRead(IpReservationWrite):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class IpamAllocationRead(BaseModel):
    reserved_addresses: list[IpReservationRead]
    free_addresses: list[str]
    conflicts: list[str]
    reservation_conflicts: list[str]


class DiscoveryRequest(BaseModel):
    cidr: str = Field(min_length=7, max_length=43)
    method: Literal["icmp", "tcp"] = "icmp"
    port: int | None = Field(default=None, ge=1, le=65535)

    @model_validator(mode="after")
    def validate_method(self) -> DiscoveryRequest:
        if self.method == "tcp" and self.port is None:
            raise ValueError("Choose a TCP port for a TCP subnet sweep")
        if self.method == "icmp" and self.port is not None:
            raise ValueError("ICMP discovery must not include a port")
        return self


class DiscoveryResultRead(BaseModel):
    address: str
    hostname: str | None
    mac: str | None
    vendor: str | None
    responsive: bool
    latency_ms: float | None
    change_type: Literal["new", "changed", "unchanged", "missing"]
    details_json: dict[str, object] | None


class DiscoveryRunRead(BaseModel):
    id: int
    subnet: str
    method: str
    port: int | None
    status: str
    started_at: datetime
    finished_at: datetime | None
    total_addresses: int
    responsive_addresses: int
    error_detail: str | None
    results: list[DiscoveryResultRead] = Field(default_factory=list)


class WolRequest(BaseModel):
    mac: str = Field(min_length=12, max_length=17)
    subnet: str = Field(min_length=7, max_length=43)


class MailHealthRequest(BaseModel):
    domain: str = Field(min_length=3, max_length=253)
    dkim_selector: str | None = Field(default=None, max_length=63)
    blocklist_ip: str | None = Field(default=None, max_length=45)
    include_blocklists: bool = True


class MailHealthRead(BaseModel):
    domain: str
    spf: dict[str, object]
    dkim: dict[str, object] | None
    dmarc: dict[str, object]
    blocklists: list[dict[str, object]]
    sources: list[str]
    partial: bool
