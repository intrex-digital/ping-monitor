"""Shared policy, limits and audit for the lookup tools.

The rules come from ADR-039: external egress is off by default, every source is bounded, and a
disabled source fails with a readable reason before any socket is opened. Individual tool runners
are added in TASK-083…089; this module is only the infrastructure they share.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.audit import audit
from app.core.config import Settings, get_settings
from app.network.lookup.cache import TtlCache
from app.network.lookup.errors import LookupDisabledError, LookupRateLimitError
from app.network.lookup.validation import clean_text

DEFAULT_RATE_LIMIT = 10
DEFAULT_RATE_WINDOW_S = 60.0
MAX_TRACKED_KEYS = 256

#: Bundled-data lookups do not leave the machine and stay available when egress is disabled.
_OFFLINE_SOURCES = frozenset({"oui", "geoip"})
_LOOKUP_SOURCES = frozenset(
    {
        "rdap",
        "whois43",
        "geoip",
        "ipinfo",
        "oui",
        "sntp",
        "sntp_pool",
        "bgp",
        "mx",
        "dns",
        "port-scan",
        "public-ip",
        "ip-blacklist",
    }
)


class LookupPolicy:
    """Decide whether a source may be used, and explain why not."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings if settings is not None else get_settings()

    def available(self, source: str, *, scope: str = "external") -> bool:
        return self.reason(source, scope=scope) is None

    def reason(self, source: str, *, scope: str = "external") -> str | None:
        """Return a readable refusal reason, or `None` when the source is allowed.

        `scope="local"` means traffic stays on this machine or a private network; `scope="external"`
        means it leaves the machine and needs the master switch.
        """
        if scope not in {"local", "external"}:
            raise ValueError("scope must be local or external")
        settings = self._settings
        if scope == "external" and source not in _OFFLINE_SOURCES and not settings.external_lookups:
            return "external lookups are disabled; set PINGMONITOR_EXTERNAL_LOOKUPS=1"
        if source in {"rdap", "whois43"} and not settings.rdap_lookups:
            return "registration lookups are disabled; set PINGMONITOR_RDAP_LOOKUPS=1"
        if source == "geoip" and settings.geoip_db is None:
            return "no geolocation database is configured"
        if source == "oui" and settings.oui_db is None:
            return "no OUI registry is configured"
        if source == "sntp" and not settings.sntp_server:
            return "no SNTP server is configured; set PINGMONITOR_SNTP_SERVER"
        if source == "bgp" and settings.bgp_source == "off":
            return "BGP lookups are disabled; set PINGMONITOR_BGP_SOURCE=routeviews"
        if source == "port-scan" and scope == "external" and not settings.port_scan_remote:
            return "public scans are disabled; set PINGMONITOR_PORT_SCAN_REMOTE=1"
        if source not in _LOOKUP_SOURCES:
            return "unknown lookup source"
        return None

    def allow(self, source: str, *, scope: str = "external") -> None:
        reason = self.reason(source, scope=scope)
        if reason is not None:
            raise LookupDisabledError(reason)


class LookupRateLimiter:
    """Sliding-window limiter keyed by tool and client address."""

    def __init__(
        self,
        *,
        max_calls: int = DEFAULT_RATE_LIMIT,
        window_seconds: float = DEFAULT_RATE_WINDOW_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_calls < 1 or window_seconds <= 0:
            raise ValueError("a rate limit needs a positive window and count")
        self._max_calls = max_calls
        self._window = window_seconds
        self._clock = clock
        self._calls: dict[str, tuple[float, ...]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            recent = tuple(
                moment for moment in self._calls.get(key, ()) if now - moment < self._window
            )
            if len(recent) >= self._max_calls:
                raise LookupRateLimitError("too many lookups; wait a moment and try again")
            self._calls[key] = (*recent, now)
            if len(self._calls) > MAX_TRACKED_KEYS:
                stale = [
                    name
                    for name, moments in self._calls.items()
                    if not moments or now - moments[-1] >= self._window
                ]
                for name in stale:
                    self._calls.pop(name, None)

    def reset(self) -> None:
        with self._lock:
            self._calls.clear()


def audit_lookup(
    tool: str,
    *,
    client: str | None,
    target: str,
    outcome: str,
    **fields: object,
) -> None:
    """Write one tool audit record. Only pass fields that are safe to log."""
    safe = {
        name: value for name, value in fields.items() if name not in {"client", "target", "outcome"}
    }
    audit(
        f"tool.{tool}",
        client=client,
        target=clean_text(target, 200),
        outcome=outcome,
        **safe,
    )


@dataclass(slots=True)
class LookupRuntime:
    """The shared objects a built application can attach to its state for the lookup tools."""

    policy: LookupPolicy = field(default_factory=LookupPolicy)
    limiter: LookupRateLimiter = field(default_factory=LookupRateLimiter)
    cache: TtlCache[object] = field(default_factory=lambda: TtlCache[object]())


__all__ = [
    "DEFAULT_RATE_LIMIT",
    "LookupPolicy",
    "LookupRateLimiter",
    "LookupRuntime",
    "audit_lookup",
]
