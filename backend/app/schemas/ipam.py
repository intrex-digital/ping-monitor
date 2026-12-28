"""API shapes for managed IPAM data and IANA special-purpose references."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class IpamPrefixWrite(BaseModel):
    cidr: str = Field(min_length=3, max_length=43)
    name: str = Field(min_length=1, max_length=200)
    status: Literal["active", "reserved", "quarantine"] = "active"
    source: Literal["iana", "rir", "isp", "internal", "other"] = "internal"
    source_reference: str | None = Field(default=None, max_length=512)
    allocation_date: date | None = None
    expiry_date: date | None = None
    parent_id: int | None = Field(default=None, gt=0)
    site_id: int | None = Field(default=None, gt=0)
    vrf: str = Field(default="default", min_length=1, max_length=100)
    vlan: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def clean(self) -> IpamPrefixWrite:
        self.name = self.name.strip()
        self.vrf = self.vrf.strip()
        if not self.name or not self.vrf:
            raise ValueError("Prefix name and VRF are required")
        if self.expiry_date and self.allocation_date and self.expiry_date < self.allocation_date:
            raise ValueError("Expiry date cannot be earlier than allocation date")
        self.source_reference = (
            self.source_reference.strip() or None if self.source_reference is not None else None
        )
        self.description = (
            self.description.strip() or None if self.description is not None else None
        )
        self.vlan = self.vlan.strip() or None if self.vlan is not None else None
        self.tags = list(dict.fromkeys(tag.strip() for tag in self.tags if tag.strip()))
        return self


class IpamSubnetWrite(BaseModel):
    new_prefix: int = Field(ge=0, le=128)
    name: str = Field(min_length=1, max_length=200)
    source: Literal["iana", "rir", "isp", "internal", "other"] = "internal"
    source_reference: str | None = Field(default=None, max_length=512)
    site_id: int | None = Field(default=None, gt=0)
    vlan: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def clean(self) -> IpamSubnetWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Prefix name is required")
        return self


class IpamPrefixRead(BaseModel):
    id: int
    cidr: str
    name: str
    family: Literal[4, 6]
    address_count: str
    status: str
    source: str
    source_reference: str | None
    allocation_date: date | None
    expiry_date: date | None
    parent_id: int | None
    site_id: int | None
    vrf: str
    vlan: str | None
    description: str | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class IpamReservationWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["reserved", "allocated", "dhcp"] = "allocated"
    dns_name: str | None = Field(default=None, max_length=253)
    usage: str | None = Field(default=None, max_length=200)
    device_type: str | None = Field(default=None, max_length=100)
    interface_name: str | None = Field(default=None, max_length=100)
    mac: str | None = Field(default=None, max_length=17)
    owner: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    vlan: str | None = Field(default=None, max_length=64)
    ticket_reference: str | None = Field(default=None, max_length=200)
    site_id: int | None = Field(default=None, gt=0)
    target_id: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=4000)
    custom_fields: dict[str, str] = Field(default_factory=dict, max_length=50)

    @model_validator(mode="after")
    def clean(self) -> IpamReservationWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Address record name is required")
        for field in (
            "dns_name",
            "usage",
            "device_type",
            "interface_name",
            "owner",
            "department",
            "location",
            "vlan",
            "ticket_reference",
            "notes",
        ):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.strip() or None)
        if any(not key.strip() for key in self.custom_fields):
            raise ValueError("Custom field names cannot be blank")
        self.custom_fields = {
            key.strip(): value.strip() for key, value in self.custom_fields.items()
        }
        return self


class IpamAddressRead(BaseModel):
    address: str
    state: Literal["network", "broadcast", "reserved", "allocated", "dhcp", "target", "free"]
    reservation_id: int | None = None
    name: str | None = None
    dns_name: str | None = None
    usage: str | None = None
    device_type: str | None = None
    interface_name: str | None = None
    mac: str | None = None
    owner: str | None = None
    department: str | None = None
    location: str | None = None
    vlan: str | None = None
    ticket_reference: str | None = None
    site_id: int | None = None
    target_id: int | None = None
    target_name: str | None = None
    notes: str | None = None
    custom_fields: dict[str, str]


class IpamAddressPageRead(BaseModel):
    prefix_id: int
    cidr: str
    total_count: str
    cursor: str
    next_cursor: str | None
    page_size: int
    results: list[IpamAddressRead]


class IanaSpecialPrefixRead(BaseModel):
    prefix: str
    family: Literal[4, 6]
    name: str
    rfc: str | None
    allocation_date: str | None
    termination_date: str | None
    source_allowed: bool | None
    destination_allowed: bool | None
    forwardable: bool | None
    globally_reachable: bool | None
    reserved_by_protocol: bool | None
    source_url: str
    synced_at: datetime


class IanaSyncRead(BaseModel):
    records: int
    ipv4_records: int
    ipv6_records: int
    synced_at: datetime


__all__ = [
    "IanaSpecialPrefixRead",
    "IanaSyncRead",
    "IpamAddressPageRead",
    "IpamAddressRead",
    "IpamPrefixRead",
    "IpamPrefixWrite",
    "IpamReservationWrite",
    "IpamSubnetWrite",
]
