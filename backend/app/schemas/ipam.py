"""API shapes for managed IPAM data and IANA special-purpose references."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IpamPrefixWrite(BaseModel):
    cidr: str = Field(min_length=3, max_length=43)
    name: str = Field(min_length=1, max_length=200)
    status: Literal["active", "reserved", "quarantine"] = "active"
    kind: Literal[
        "registry", "pool", "sub-allocation", "assignment", "infrastructure", "reserved"
    ] = "pool"
    source: Literal["rir", "isp", "internal", "other"] = "internal"
    source_reference: str | None = Field(default=None, max_length=512)
    allocation_date: date | None = None
    expiry_date: date | None = None
    quarantine_until: date | None = None
    customer_name: str | None = Field(default=None, max_length=200)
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
        if self.status == "quarantine" and self.quarantine_until is None:
            raise ValueError("Quarantined prefixes require a quarantine end date")
        self.source_reference = (
            self.source_reference.strip() or None if self.source_reference is not None else None
        )
        self.description = (
            self.description.strip() or None if self.description is not None else None
        )
        self.vlan = self.vlan.strip() or None if self.vlan is not None else None
        self.customer_name = (
            self.customer_name.strip() or None if self.customer_name is not None else None
        )
        self.tags = list(dict.fromkeys(tag.strip() for tag in self.tags if tag.strip()))
        return self


class IpamSubnetWrite(BaseModel):
    new_prefix: int = Field(ge=0, le=128)
    name: str = Field(min_length=1, max_length=200)
    source: Literal["rir", "isp", "internal", "other"] = "internal"
    source_reference: str | None = Field(default=None, max_length=512)
    allocation_date: date | None = None
    expiry_date: date | None = None
    customer_name: str | None = Field(default=None, max_length=200)
    kind: Literal[
        "registry", "pool", "sub-allocation", "assignment", "infrastructure", "reserved"
    ] = "pool"
    site_id: int | None = Field(default=None, gt=0)
    vlan: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def clean(self) -> IpamSubnetWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Prefix name is required")
        if self.expiry_date and self.allocation_date and self.expiry_date < self.allocation_date:
            raise ValueError("Expiry date cannot be earlier than allocation date")
        self.customer_name = (
            self.customer_name.strip() or None if self.customer_name is not None else None
        )
        return self


class IpamPrefixRead(BaseModel):
    id: int
    cidr: str
    name: str
    family: Literal[4, 6]
    address_count: str
    status: Literal["active", "reserved", "quarantine", "released"]
    kind: Literal["registry", "pool", "sub-allocation", "assignment", "infrastructure", "reserved"]
    source: str
    source_reference: str | None
    allocation_date: date | None
    expiry_date: date | None
    customer_name: str | None
    released_at: datetime | None
    quarantine_until: date | None
    parent_id: int | None
    site_id: int | None
    vrf: str
    vlan: str | None
    description: str | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class IpamCustomerWrite(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    primary_contact: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    abuse_email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=4000)
    active: bool = True

    @model_validator(mode="after")
    def clean(self) -> IpamCustomerWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Customer name is required")
        for field in ("code", "primary_contact", "email", "abuse_email", "phone", "notes"):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.strip() or None)
        return self


class IpamCustomerRead(IpamCustomerWrite):
    id: int
    created_at: datetime
    updated_at: datetime


class IpamRegistryBlockWrite(BaseModel):
    source_type: Literal["apnic", "upstream", "other"]
    provider: str | None = Field(default=None, max_length=200)
    contract_reference: str | None = Field(default=None, max_length=200)
    netname: str | None = Field(default=None, max_length=200)
    date_received: date | None = None
    return_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def valid_dates(self) -> IpamRegistryBlockWrite:
        if self.date_received and self.return_date and self.return_date < self.date_received:
            raise ValueError("Return date cannot be earlier than date received")
        for field in ("provider", "contract_reference", "netname", "notes"):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.strip() or None)
        return self


class IpamRegistryBlockRead(IpamRegistryBlockWrite):
    id: int
    prefix_id: int
    cidr: str
    prefix_name: str
    created_at: datetime
    updated_at: datetime


class IpamAssignmentWrite(BaseModel):
    customer_id: int = Field(gt=0)
    target_id: int | None = Field(default=None, gt=0)
    assignment_kind: Literal["assignment", "sub-allocation"] = "assignment"
    order_reference: str | None = Field(default=None, max_length=200)
    start_date: date = Field(default_factory=date.today)
    notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def clean(self) -> IpamAssignmentWrite:
        for field in ("order_reference", "notes"):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.strip() or None)
        return self


class IpamReleaseWrite(BaseModel):
    end_date: date = Field(default_factory=date.today)


class IpamAssignmentRead(IpamAssignmentWrite):
    id: int
    prefix_id: int
    customer_name: str
    customer_code: str | None
    status: Literal["active", "released", "cancelled"]
    end_date: date | None
    cancelled_at: datetime | None
    created_by: str
    created_at: datetime


class IpamOperationPreview(BaseModel):
    operation: str
    preview: bool
    parent_prefix_id: int | None = None
    prefix_ids: list[int] = Field(default_factory=list)
    cidrs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IpamSplitWrite(BaseModel):
    new_prefix: int = Field(ge=0, le=128)
    count: int = Field(ge=1, le=1000)
    name_prefix: str = Field(default="Subnet", min_length=1, max_length=160)


class IpamMergeWrite(BaseModel):
    prefix_ids: list[int] = Field(min_length=2, max_length=100)
    name: str = Field(min_length=1, max_length=200)


class IpamResizeWrite(BaseModel):
    new_prefix: int = Field(ge=0, le=128)


class IpamRouteSummaryWrite(BaseModel):
    prefix_ids: list[int] = Field(min_length=1, max_length=10000)


class IpamRouteSummaryRead(BaseModel):
    selected_prefixes: int
    routes: list[str]


class IpamImportMapping(BaseModel):
    sheet_name: str | None = Field(default=None, max_length=200)
    columns: dict[str, str] = Field(max_length=32)


class IpamImportCommitWrite(BaseModel):
    skip_rows: list[int] = Field(default_factory=list, max_length=100000)


class IpamImportRowRead(BaseModel):
    row_number: int
    cidr: str | None = None
    name: str | None = None
    valid: bool
    errors: list[str] = Field(default_factory=list)


class IpamImportPreviewRead(BaseModel):
    batch_id: int
    file_name: str
    row_count: int
    error_count: int
    rows: list[IpamImportRowRead]
    errors: list[str] = Field(default_factory=list)


class IpamImportBatchRead(BaseModel):
    id: int
    file_name: str
    status: Literal["previewed", "committed", "undone", "failed"]
    row_count: int
    error_count: int
    created_by: str
    created_at: datetime
    committed_at: datetime | None
    undone_at: datetime | None


class IpamSearchRead(BaseModel):
    address: str
    prefix: IpamPrefixRead
    current_assignment: IpamAssignmentRead | None
    assignment_history: list[IpamAssignmentRead]


class IpamBlockReportRead(BaseModel):
    prefix_id: int
    cidr: str
    name: str
    source_type: str | None
    provider: str | None
    total_addresses: str
    used_addresses: str
    reserved_addresses: str
    free_addresses: str
    largest_free_prefix: str | None
    child_counts_by_prefix: dict[str, int]
    recipients: list[IpamAssignmentRead]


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
    customer_name: str | None = Field(default=None, max_length=200)
    allocation_date: date | None = None
    expiry_date: date | None = None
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
            "customer_name",
            "notes",
        ):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.strip() or None)
        if self.expiry_date and self.allocation_date and self.expiry_date < self.allocation_date:
            raise ValueError("Expiry date cannot be earlier than allocation date")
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
    customer_name: str | None = None
    allocation_date: date | None = None
    expiry_date: date | None = None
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


class IpamMonitoringSettings(BaseModel):
    expiry_warning_days: int = Field(default=30, ge=1, le=365)
    expiry_critical_days: int = Field(default=7, ge=1, le=365)
    subnet_utilization_warning_percent: int = Field(default=80, ge=1, le=100)
    address_utilization_warning_percent: int = Field(default=80, ge=1, le=100)
    quarantine_days: int = Field(default=90, ge=1, le=365)

    @model_validator(mode="after")
    def critical_expiry_before_warning(self) -> IpamMonitoringSettings:
        if self.expiry_critical_days > self.expiry_warning_days:
            raise ValueError("Critical expiry days cannot exceed warning expiry days")
        return self


class IpamUtilizationRead(BaseModel):
    prefix_id: int
    cidr: str
    name: str
    customer_name: str | None
    child_prefix_count: int
    allocated_prefix_addresses: str
    total_addresses: str
    usable_addresses: str
    recorded_addresses: int
    subnet_utilization_percent: float
    address_utilization_percent: float


class IpamMonitoringAlertRead(BaseModel):
    kind: str
    severity: str
    prefix_id: int
    object_type: str
    object_id: int | None
    cidr: str
    address: str | None
    customer_name: str | None
    title: str
    detail: str
    days_remaining: int | None
    utilization_percent: float | None


class IpamMonitoringRead(BaseModel):
    settings: IpamMonitoringSettings
    checked_at: datetime
    alerts: list[IpamMonitoringAlertRead]
    utilization: list[IpamUtilizationRead]


class IpamAuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    object_type: str
    object_id: int | None
    prefix_id: int | None
    cidr: str | None
    address: str | None
    actor: str
    before_json: dict[str, object] | None
    after_json: dict[str, object] | None
    detail_json: dict[str, object]
    created_at: datetime


__all__ = [
    "IanaSpecialPrefixRead",
    "IanaSyncRead",
    "IpamAddressPageRead",
    "IpamAddressRead",
    "IpamAssignmentRead",
    "IpamAssignmentWrite",
    "IpamAuditEventRead",
    "IpamBlockReportRead",
    "IpamCustomerRead",
    "IpamCustomerWrite",
    "IpamImportBatchRead",
    "IpamImportCommitWrite",
    "IpamImportMapping",
    "IpamImportPreviewRead",
    "IpamImportRowRead",
    "IpamMergeWrite",
    "IpamMonitoringAlertRead",
    "IpamMonitoringRead",
    "IpamMonitoringSettings",
    "IpamOperationPreview",
    "IpamPrefixRead",
    "IpamPrefixWrite",
    "IpamRegistryBlockRead",
    "IpamRegistryBlockWrite",
    "IpamReleaseWrite",
    "IpamReservationWrite",
    "IpamResizeWrite",
    "IpamRouteSummaryRead",
    "IpamRouteSummaryWrite",
    "IpamSearchRead",
    "IpamSplitWrite",
    "IpamSubnetWrite",
    "IpamUtilizationRead",
]
