"""Request and response shapes for SLA reports and schedules."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator

ReportScope = Literal["all", "target", "group", "site"]
ReportPeriod = Literal["24h", "7d", "30d", "90d", "365d", "calendar_month"]
ReportCadence = Literal["daily", "weekly", "monthly"]
ReportChannel = Literal["email", "chat", "page"]
ReportFormat = Literal["csv", "pdf", "xlsx"]


class SlaReportQuery(BaseModel):
    scope_type: ReportScope = "all"
    scope_id: int | None = Field(default=None, gt=0)
    start_at: datetime
    end_at: datetime
    sla_target_pct: float = Field(default=99.9, gt=0, le=100)

    @model_validator(mode="after")
    def _validate_range(self) -> SlaReportQuery:
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise ValueError("Report timestamps must include a timezone")
        if self.end_at <= self.start_at:
            raise ValueError("Report end must be after its start")
        if self.end_at - self.start_at > timedelta(days=730):
            raise ValueError("Reports are limited to 730 days")
        _validate_scope(self.scope_type, self.scope_id)
        return self


class SlaTargetRow(BaseModel):
    target_id: int
    target_name: str
    host_or_ip: str
    site: str | None
    groups: list[str]
    sent_count: float
    ok_count: float
    failed_count: float
    excluded_count: float
    availability_pct: float | None
    sla_target_pct: float
    meets_sla: bool | None
    estimated_downtime_seconds: float
    incident_count: int
    critical_incident_count: int


class SlaReportRead(BaseModel):
    scope_type: ReportScope
    scope_id: int | None
    scope_name: str
    start_at: datetime
    end_at: datetime
    sla_target_pct: float
    availability_pct: float | None
    meets_sla: bool | None
    sent_count: float
    ok_count: float
    failed_count: float
    excluded_count: float
    excluded_seconds: float
    estimated_downtime_seconds: float
    incident_count: int
    critical_incident_count: int
    targets: list[SlaTargetRow]


class ReportScheduleWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    cadence: ReportCadence
    period: ReportPeriod
    scope_type: ReportScope = "all"
    scope_id: int | None = Field(default=None, gt=0)
    sla_target_pct: float = Field(default=99.9, gt=0, le=100)
    channels: list[ReportChannel] = Field(min_length=1, max_length=3)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    delivery_time: time = time(hour=8)
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=28)
    enabled: bool = True

    @model_validator(mode="after")
    def _validate_schedule(self) -> ReportScheduleWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a schedule name")
        if len(set(self.channels)) != len(self.channels):
            raise ValueError("Report channels must be unique")
        if self.cadence == "weekly" and self.weekday is None:
            raise ValueError("Choose a weekday for weekly reports")
        if self.cadence == "monthly" and self.day_of_month is None:
            raise ValueError("Choose a day of the month for monthly reports")
        _validate_scope(self.scope_type, self.scope_id)
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("Unknown time zone") from error
        return self


class ReportScheduleUpdate(BaseModel):
    enabled: bool


class ReportScheduleRead(BaseModel):
    id: int
    name: str
    cadence: ReportCadence
    period: ReportPeriod
    scope_type: ReportScope
    scope_id: int | None
    sla_target_pct: float
    channels: list[ReportChannel]
    timezone: str
    delivery_time: time
    weekday: int | None
    day_of_month: int | None
    enabled: bool
    next_run_at: datetime | None


def _validate_scope(scope_type: ReportScope, scope_id: int | None) -> None:
    if (scope_type == "all") != (scope_id is None):
        raise ValueError("Choose a scope ID unless the report covers all targets")


__all__ = [
    "ReportScheduleRead",
    "ReportScheduleUpdate",
    "ReportScheduleWrite",
    "SlaReportQuery",
    "SlaReportRead",
    "SlaTargetRow",
]
