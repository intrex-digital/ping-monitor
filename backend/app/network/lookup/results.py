"""Result types shared by the lookup tool runners.

A lookup result is a set of named sections plus one status per source. A provider that is down is a
partial result, not a failed tool: the UI can show the sections that did arrive and name the gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.network.lookup.validation import clean_text


@dataclass(frozen=True, slots=True)
class SourceStatus:
    """How one data source answered."""

    source: str
    ok: bool = True
    status: str = "ok"
    error: str | None = None
    duration_ms: float = 0.0
    cached: bool = False

    def as_event(self) -> dict[str, Any]:
        return {
            "source": clean_text(self.source, 80),
            "ok": self.ok,
            "status": self.status,
            "error": None if self.error is None else clean_text(self.error, 200),
            "duration_ms": self.duration_ms,
            "cached": self.cached,
        }


@dataclass(frozen=True, slots=True)
class LookupResult:
    """A complete lookup result, ready to stream as the `finished` event."""

    tool: str
    target: str
    sections: dict[str, Any] = field(default_factory=dict)
    sources: tuple[SourceStatus, ...] = ()
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    duration_ms: float = 0.0

    @property
    def partial(self) -> bool:
        return any(not source.ok for source in self.sources)

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "finished",
            "tool": self.tool,
            "target": clean_text(self.target, 253),
            "sections": self.sections,
            "sources": [source.as_event() for source in self.sources],
            "partial": self.partial,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
        }


__all__ = ["LookupResult", "SourceStatus"]
