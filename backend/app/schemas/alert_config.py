"""Validated request and response types for alert configuration."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AlertMetric = Literal[
    "consecutive_timeouts", "loss_pct", "rtt_p95_us", "jitter_us", "flap_count_1h"
]
AlertOperator = Literal["gt", "gte", "lt", "lte"]
AlertSeverity = Literal["warning", "critical"]


class AlertRuleWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    metric: AlertMetric
    operator: AlertOperator
    threshold_value: float = Field(ge=0, le=1_000_000_000)
    baseline_multiplier: float | None = Field(default=None, gt=0, le=1000)
    window_seconds: int = Field(ge=10, le=604800)
    min_samples: int = Field(ge=1, le=1_000_000)
    clear_window_seconds: int = Field(ge=10, le=604800)
    severity: AlertSeverity
    enabled: bool = True
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _strip_name(self) -> AlertRuleWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a name for the rule")
        if self.description is not None:
            self.description = self.description.strip() or None
        return self


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    metric: AlertMetric | None = None
    operator: AlertOperator | None = None
    threshold_value: float | None = Field(default=None, ge=0, le=1_000_000_000)
    baseline_multiplier: float | None = Field(default=None, gt=0, le=1000)
    window_seconds: int | None = Field(default=None, ge=10, le=604800)
    min_samples: int | None = Field(default=None, ge=1, le=1_000_000)
    clear_window_seconds: int | None = Field(default=None, ge=10, le=604800)
    severity: AlertSeverity | None = None
    enabled: bool | None = None
    description: str | None = Field(default=None, max_length=2000)


class RuleCopy(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)


class RuleTestRequest(BaseModel):
    target_id: int = Field(gt=0)


class RuleTestRead(BaseModel):
    target_id: int
    eligible: bool
    triggered: bool
    value: float | None
    threshold: float
    sample_count: int


class MaintenanceWindowWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    starts_at: datetime
    ends_at: datetime
    target_id: int | None = Field(default=None, gt=0)
    site: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _validate_window(self) -> MaintenanceWindowWrite:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Enter a name for the maintenance window")
        _validate_window_times(self.starts_at, self.ends_at)
        _validate_scope(self.target_id, self.site)
        return self


class MaintenanceWindowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    target_id: int | None = Field(default=None, gt=0)
    site: str | None = Field(default=None, max_length=100)


class MaintenanceWindowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    starts_at: datetime
    ends_at: datetime
    target_id: int | None
    site: str | None


class DependencyRead(BaseModel):
    target_id: int
    depends_on_target_id: int
    depends_on_name: str
    depends_on_host: str


def _validate_window_times(starts_at: datetime, ends_at: datetime) -> None:
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise ValueError("Maintenance times must include a timezone")
    if ends_at <= starts_at:
        raise ValueError("The maintenance end must be after its start")


def _validate_scope(target_id: int | None, site: str | None) -> None:
    if target_id is not None and site is not None:
        raise ValueError("Choose a target, a site, or all targets")
    if site is not None:
        site = site.strip()
        if not site:
            raise ValueError("The maintenance site cannot be blank")
