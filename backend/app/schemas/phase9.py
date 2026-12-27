"""Remote probe and topology API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RemoteProbeEnrollWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    region_or_site: str | None = Field(default=None, max_length=100)
    stale_after_seconds: int = Field(default=300, ge=60, le=86400)
    target_ids: list[int] = Field(default_factory=list, max_length=500)
    source_ip: str | None = Field(default=None, max_length=45)


class RemoteProbeEnrollRead(BaseModel):
    id: int
    name: str
    status: str
    transport: str
    stale_after_seconds: int
    assigned_target_ids: list[int]
    enrollment_token: str


class RemoteProbeRead(BaseModel):
    id: int
    name: str
    region_or_site: str | None
    source_ip: str | None
    status: str
    transport: str
    stale_after_seconds: int
    last_heartbeat_at: datetime | None
    assigned_target_ids: list[int]
    stale: bool


class RemoteProbeHeartbeatWrite(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    source_ip: str | None = Field(default=None, max_length=45)


class RemoteProbeSampleWrite(BaseModel):
    target_id: int = Field(gt=0)
    status: Literal["up", "down", "degraded", "unknown"]
    rtt_us: int | None = Field(default=None, ge=0, le=3600000000)
    ts: datetime


class RemoteProbeSamplesWrite(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    samples: list[RemoteProbeSampleWrite] = Field(min_length=1, max_length=1000)


class TopologyNodeWrite(BaseModel):
    target_id: int = Field(gt=0)
    label: str = Field(min_length=1, max_length=200)
    layout_x: float = Field(ge=-100000, le=100000)
    layout_y: float = Field(ge=-100000, le=100000)


class TopologyEdgeWrite(BaseModel):
    source_target_id: int = Field(gt=0)
    target_target_id: int = Field(gt=0)
    kind: str = Field(default="dependency", min_length=1, max_length=16)


class TopologyNodeRead(BaseModel):
    id: int
    target_id: int
    label: str
    layout_x: float
    layout_y: float
    health_state: str
    last_seen_at: datetime | None


class TopologyEdgeRead(BaseModel):
    id: int
    source_target_id: int
    target_target_id: int
    kind: str


class TopologyRead(BaseModel):
    nodes: list[TopologyNodeRead]
    edges: list[TopologyEdgeRead]
