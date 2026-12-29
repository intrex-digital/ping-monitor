"""The on-demand ping and traceroute.

Both run the same ICMP module the monitor uses, from a thread, and stream one line at a time so the
browser sees progress instead of waiting for the end. Neither runs a shell command.
"""

import asyncio
import contextlib
import ipaddress
import logging
import os
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import pairwise
from threading import RLock
from typing import Any, Literal, Protocol

from app.core.config import IPINFO_TOKEN_ENV, get_settings
from app.core.config import Settings as AppSettings
from app.core.credentials import CredentialError, read_ipinfo_token
from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.dns import DnsCache
from app.network.dns_lookup import NameLookup, lookup_name
from app.network.ip_status import (
    IP_REQ_TIMED_OUT,
    IP_SUCCESS,
    IP_TTL_EXPIRED_TRANSIT,
    describe_status,
)
from app.network.lookup.bgp import validate_bgp_view
from app.network.lookup.cache import TtlCache
from app.network.lookup.dns_rr import DNS_RECORD_TYPES, validate_dns_record_type
from app.network.lookup.geolocation import GEOIP_ATTRIBUTION, GeoIpRegistry
from app.network.lookup.ipinfo import IPINFO_ATTRIBUTION
from app.network.lookup.oui import OuiRegistry
from app.network.lookup.sntp import list_ntp_pool_organizations, validate_ntp_organization
from app.network.lookup.validation import (
    PORT_PRESETS,
    classify_address,
    is_local_scope,
    validate_asn,
    validate_domain,
    validate_ip_address,
    validate_ip_or_domain,
    validate_mac,
    validate_scan_target,
)
from app.network.results import PingOutcome, PingResult
from app.services.lookup_tools import (
    BgpInfoRunner,
    DnsLookupRunner,
    DomainWhoisRunner,
    IpBlacklistRunner,
    IpLookupRunner,
    MacLookupRunner,
    MxLookupRunner,
    PortScanRunner,
    SntpLookupRunner,
    WhatIsMyIpRunner,
)
from app.services.lookups import LookupPolicy, LookupRateLimiter

logger = logging.getLogger(__name__)

#: Limits: PRD.md says "a limited packet count", and a traceroute stops after thirty hops.
MIN_PING_COUNT = 1
MAX_PING_COUNT = 20
MAX_HOPS = 30
MAX_ADDRESS_LENGTH = 253
#: A pathping sends this many probes per hop to estimate loss and latency.
PATHING_PROBES = 4
#: SECURITY.md: limit how many tools run at once. Four is enough for a person and small enough that
#: a handful of requests cannot exhaust the thread pool the monitor shares.
MAX_CONCURRENT_RUNS = 4
MAX_RETAINED_TOOL_RUNS = 250
MAX_RETAINED_RUN_EVENTS = 256
TOOL_RUN_RETENTION_SECONDS = 3600

EmitEvent = Callable[[dict[str, Any]], None]
ToolRunStatus = Literal["running", "finished", "failed"]


class Hub(Protocol):
    """What the tool service needs from the live channel."""

    def publish_tool(self, event: dict[str, Any]) -> None:
        """Send one tool event."""
        ...


class ToolError(Exception):
    """A tool request that cannot be run."""


class InvalidTargetError(ToolError):
    """The address is not usable."""


class ToolBusyError(ToolError):
    """Too many tools are already running."""


@dataclass(frozen=True, slots=True)
class ToolRunSnapshot:
    """A bounded copy of a tool run's events for reconnect and page-reload recovery."""

    run_id: str
    tool: str
    status: ToolRunStatus
    events: tuple[dict[str, Any], ...]


@dataclass(slots=True)
class _ToolRunRecord:
    tool: str
    status: ToolRunStatus
    events: list[dict[str, Any]]
    touched_at: float
    owner_id: int | None


class ToolRunHistory:
    """Keep recent tool events in process memory so clients can recover after a socket gap."""

    def __init__(
        self,
        *,
        max_runs: int = MAX_RETAINED_TOOL_RUNS,
        max_events_per_run: int = MAX_RETAINED_RUN_EVENTS,
        retention_seconds: float = TOOL_RUN_RETENTION_SECONDS,
    ) -> None:
        if max_runs < 1 or max_events_per_run < 1 or retention_seconds <= 0:
            raise ValueError("tool run history limits must be positive")
        self._max_runs = max_runs
        self._max_events_per_run = max_events_per_run
        self._retention_seconds = retention_seconds
        self._runs: OrderedDict[str, _ToolRunRecord] = OrderedDict()
        self._lock = RLock()

    def begin(self, run_id: str, tool: str, owner_id: int | None = None) -> None:
        now = time.monotonic()
        with self._lock:
            self._expire(now)
            self._runs[run_id] = _ToolRunRecord(tool, "running", [], now, owner_id)
            self._runs.move_to_end(run_id)
            while len(self._runs) > self._max_runs:
                self._runs.popitem(last=False)

    def record(self, event: dict[str, Any]) -> None:
        run_id = event.get("run_id")
        if not isinstance(run_id, str):
            return

        now = time.monotonic()
        with self._lock:
            self._expire(now)
            record = self._runs.get(run_id)
            if record is None:
                return

            record.events.append(deepcopy({"type": "tool", **event}))
            if len(record.events) > self._max_events_per_run:
                del record.events[: len(record.events) - self._max_events_per_run]
            if event.get("event") == "finished":
                record.status = "finished"
            elif event.get("event") == "failed":
                record.status = "failed"
            record.touched_at = now
            self._runs.move_to_end(run_id)

    def get(self, run_id: str, owner_id: int | None = None) -> ToolRunSnapshot | None:
        now = time.monotonic()
        with self._lock:
            self._expire(now)
            record = self._runs.get(run_id)
            if record is None or (owner_id is not None and record.owner_id != owner_id):
                return None
            record.touched_at = now
            self._runs.move_to_end(run_id)
            return ToolRunSnapshot(
                run_id=run_id,
                tool=record.tool,
                status=record.status,
                events=tuple(deepcopy(record.events)),
            )

    def owns(self, run_id: str, owner_id: int) -> bool:
        with self._lock:
            self._expire(time.monotonic())
            record = self._runs.get(run_id)
            return record is not None and record.owner_id == owner_id

    def _expire(self, now: float) -> None:
        expired = [
            run_id
            for run_id, record in self._runs.items()
            if now - record.touched_at >= self._retention_seconds
        ]
        for run_id in expired:
            del self._runs[run_id]


@dataclass(frozen=True, slots=True)
class PingLine:
    """One echo request of an on-demand ping."""

    sequence: int
    outcome: str
    rtt_ms: float | None = None
    address: str | None = None
    error: str | None = None
    status: int | None = None
    timeout_ms: int | None = None
    at: str | None = None

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "line",
            "sequence": self.sequence,
            "outcome": self.outcome,
            "rtt_ms": self.rtt_ms,
            "address": self.address,
            "error": self.error,
            "status": self.status,
            "status_text": None if self.status is None else describe_status(self.status),
            "timeout_ms": self.timeout_ms,
            "at": self.at,
        }


@dataclass(frozen=True, slots=True)
class HopLine:
    """One hop of a traceroute or pathping."""

    hop: int
    outcome: str
    address: str | None = None
    rtt_ms: float | None = None
    error: str | None = None
    status: int | None = None
    timeout_ms: int | None = None
    at: str | None = None

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "hop",
            "hop": self.hop,
            "outcome": self.outcome,
            "address": self.address,
            "rtt_ms": self.rtt_ms,
            "error": self.error,
            "status": self.status,
            "status_text": None if self.status is None else describe_status(self.status),
            "timeout_ms": self.timeout_ms,
            "at": self.at,
        }


@dataclass(frozen=True, slots=True)
class PathpingLine:
    """One hop with packet-loss and latency statistics."""

    hop: int
    outcome: str
    address: str | None
    sent: int
    received: int
    loss_pct: float
    min_rtt_ms: float | None
    avg_rtt_ms: float | None
    max_rtt_ms: float | None
    statuses: tuple[str, ...]
    detail: str
    at: str

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "hop",
            "hop": self.hop,
            "outcome": self.outcome,
            "address": self.address,
            "sent": self.sent,
            "received": self.received,
            "loss_pct": self.loss_pct,
            "min_rtt_ms": self.min_rtt_ms,
            "avg_rtt_ms": self.avg_rtt_ms,
            "max_rtt_ms": self.max_rtt_ms,
            "statuses": list(self.statuses),
            "detail": self.detail,
            "at": self.at,
        }


def validate_target(address: str) -> str:
    """Return the address to use, or raise `InvalidTargetError`."""
    candidate = address.strip()

    if not candidate:
        raise InvalidTargetError("Enter an address to reach")
    if len(candidate) > MAX_ADDRESS_LENGTH:
        raise InvalidTargetError("That address is too long")

    try:
        return str(ipaddress.IPv4Address(candidate))
    except ValueError:
        pass

    # A hostname is accepted; the pinger resolves it through the DNS cache.
    if any(character.isspace() for character in candidate):
        raise InvalidTargetError("Enter a valid IPv4 address or hostname")

    return candidate


def validate_count(count: int) -> int:
    """Keep an on-demand ping to a handful of packets."""
    if count < MIN_PING_COUNT or count > MAX_PING_COUNT:
        raise InvalidTargetError(f"Choose between {MIN_PING_COUNT} and {MAX_PING_COUNT} packets")
    return count


class ToolService:
    """Runs the two tools and streams their output to the live channel."""

    def __init__(
        self,
        pinger: Pinger,
        *,
        hub: Hub | None = None,
        resolver: DnsCache | None = None,
        lookup: Callable[[str], NameLookup] | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        interval_seconds: float = 1.0,
        max_concurrent: int = MAX_CONCURRENT_RUNS,
        lookup_policy: LookupPolicy | None = None,
        lookup_limiter: LookupRateLimiter | None = None,
        oui_registry: OuiRegistry | None = None,
        geo_registry: GeoIpRegistry | None = None,
        mac_lookup: MacLookupRunner | None = None,
        mx_lookup: MxLookupRunner | None = None,
        dns_lookup: DnsLookupRunner | None = None,
        sntp_lookup: SntpLookupRunner | None = None,
        port_scan: PortScanRunner | None = None,
        ip_lookup: IpLookupRunner | None = None,
        domain_whois: DomainWhoisRunner | None = None,
        bgp_info: BgpInfoRunner | None = None,
        whatismyip: WhatIsMyIpRunner | None = None,
        ip_blacklist: IpBlacklistRunner | None = None,
    ) -> None:
        if max_concurrent < 1:
            raise ValueError("at least one tool run must be allowed")
        self._pinger = pinger
        self._hub = hub
        self._resolver = resolver
        self._lookup = lookup if lookup is not None else lookup_name
        self._timeout_ms = timeout_ms
        self._interval_seconds = interval_seconds
        self._max_concurrent = max_concurrent
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._lookup_policy = lookup_policy
        self._explicit_policy = lookup_policy is not None
        self._runtime_settings: AppSettings | None = None
        self._lookup_limiter = lookup_limiter
        self._lookup_cache: TtlCache[object] = TtlCache[object]()
        self._run_history = ToolRunHistory()
        self._oui_registry = oui_registry
        self._geo_registry = geo_registry
        self._mac_lookup = mac_lookup
        self._mx_lookup = mx_lookup
        self._dns_lookup = dns_lookup
        self._sntp_lookup = sntp_lookup
        self._port_scan = port_scan
        self._ip_lookup = ip_lookup
        self._domain_whois = domain_whois
        self._bgp_info = bgp_info
        self._whatismyip = whatismyip
        self._ip_blacklist = ip_blacklist

    @property
    def running(self) -> int:
        """How many tool runs are in flight."""
        return len(self._tasks)

    def get_run(self, run_id: str, owner_id: int | None = None) -> ToolRunSnapshot | None:
        """Return a recent run snapshot, or `None` after it expires or is evicted."""
        return self._run_history.get(run_id, owner_id)

    def owns_run(self, run_id: str, owner_id: int) -> bool:
        """Whether a retained tool run belongs to the signed-in user."""
        return self._run_history.owns(run_id, owner_id)

    async def start_ping(self, address: str, count: int, *, owner_id: int | None = None) -> str:
        """Begin a ping and return the run id the browser watches for.

        A hostname is resolved before the run starts, in a worker thread, so the event loop keeps
        serving the dashboard while the lookup happens. A name that will not resolve is a refusal
        the person can read, not one red line inside the output.
        """
        target = validate_target(address)
        packets = validate_count(count)
        resolved = await self._resolve(target)
        return self._start("ping", self.run_ping, resolved, packets, owner_id=owner_id)

    async def start_traceroute(self, address: str, *, owner_id: int | None = None) -> str:
        """Begin a traceroute and return the run id."""
        target = validate_target(address)
        resolved = await self._resolve(target)
        return self._start("traceroute", self.run_traceroute, resolved, owner_id=owner_id)

    async def start_pathping(self, address: str, *, owner_id: int | None = None) -> str:
        """Begin a pathping and return the run id."""
        target = validate_target(address)
        resolved = await self._resolve(target)
        return self._start("pathping", self.run_pathping, resolved, owner_id=owner_id)

    async def start_nslookup(self, address: str, *, owner_id: int | None = None) -> str:
        """Begin a detailed DNS lookup and return the run id."""
        target = validate_target(address)
        return self._start("nslookup", self.run_nslookup, target, owner_id=owner_id)

    def _settings(self) -> AppSettings:
        return self._runtime_settings if self._runtime_settings is not None else get_settings()

    def _resolve_ipinfo_token(self) -> str | None:
        env_token = (os.environ.get(IPINFO_TOKEN_ENV) or "").strip()
        if env_token:
            return env_token
        try:
            stored = read_ipinfo_token()
            if stored:
                return stored
        except CredentialError:
            pass
        return get_settings().ipinfo_token

    def apply_lookup_settings(
        self,
        *,
        external_lookups: bool,
        rdap_lookups: bool,
        port_scan_remote: bool,
        sntp_server: str,
        dns_resolver: str,
        dns_resolver_secondary: str = "",
    ) -> None:
        """Apply operator lookup settings immediately without restarting the service."""
        base = get_settings()
        updated = replace(
            base,
            external_lookups=external_lookups,
            rdap_lookups=rdap_lookups,
            port_scan_remote=port_scan_remote,
            sntp_server=sntp_server.strip() or None,
            dns_resolver=dns_resolver.strip() or None,
            dns_resolver_secondary=dns_resolver_secondary.strip() or None,
            ipinfo_token=self._resolve_ipinfo_token(),
        )
        self._runtime_settings = updated
        if not self._explicit_policy:
            self._lookup_policy = LookupPolicy(updated)
        self._mac_lookup = None
        self._mx_lookup = None
        self._dns_lookup = None
        self._sntp_lookup = None
        self._port_scan = None
        self._ip_lookup = None
        self._domain_whois = None
        self._bgp_info = None
        self._whatismyip = None
        self._ip_blacklist = None

    def _lookup_runner(self) -> MacLookupRunner:
        """Build the lookup runner on first use, from the application settings."""
        if self._mac_lookup is None:
            settings = self._settings()
            self._mac_lookup = MacLookupRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                self._oui_registry or OuiRegistry(settings.oui_db),
            )
        return self._mac_lookup

    async def start_mac_lookup(
        self, address: str, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin a MAC vendor lookup and return the run id the browser watches."""
        normalised = validate_mac(address)
        runner = self._lookup_runner()
        runner._policy.allow("oui", scope="local")
        return self._start("mac_lookup", runner.run, normalised, client, owner_id=owner_id)

    def _mx_runner(self) -> MxLookupRunner:
        if self._mx_lookup is None:
            settings = self._settings()
            self._mx_lookup = MxLookupRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                resolver=settings.dns_resolver,
                fallback_resolver=settings.dns_resolver_secondary,
                max_ttl=settings.lookup_cache_ttl,
            )
        return self._mx_lookup

    async def start_mx_lookup(
        self, address: str, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin an MX lookup and return the run id the browser watches."""
        target = validate_domain(address)
        runner = self._mx_runner()
        runner._policy.allow("mx", scope=runner._scope())
        return self._start("mx_lookup", runner.run, target, client, owner_id=owner_id)

    def _dns_runner(self) -> DnsLookupRunner:
        if self._dns_lookup is None:
            settings = self._settings()
            self._dns_lookup = DnsLookupRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                resolver=settings.dns_resolver,
                fallback_resolver=settings.dns_resolver_secondary,
                max_ttl=settings.lookup_cache_ttl,
            )
        return self._dns_lookup

    async def start_dns_lookup(
        self,
        address: str,
        record_type: str = "ALL",
        *,
        resolver: str | None = None,
        client: str = "unknown",
        owner_id: int | None = None,
    ) -> str:
        """Begin a multi-record DNS lookup and return the run id the browser watches."""
        rtype = validate_dns_record_type(record_type)
        runner = self._dns_runner()
        target = runner._validate_target(address, rtype)
        runner.check_policy(resolver)
        return self._start(
            "dns_lookup", runner.run, target, rtype, resolver, client, owner_id=owner_id
        )

    def _sntp_runner(self) -> SntpLookupRunner:
        if self._sntp_lookup is None:
            settings = self._settings()
            self._sntp_lookup = SntpLookupRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                server=settings.sntp_server,
            )
        return self._sntp_lookup

    async def _run_sntp_dispatch(
        self,
        run_id: str,
        runner: SntpLookupRunner,
        client: str,
        organization: str | None,
        emit: EmitEvent,
    ) -> None:
        await runner.run(run_id, client, emit, organization=organization)

    async def start_sntp_lookup(
        self,
        *,
        organization: str | None = None,
        client: str = "unknown",
        owner_id: int | None = None,
    ) -> str:
        """Begin a read-only time check against the configured server or an NTP pool org."""
        runner = self._sntp_runner()
        if organization and organization.strip().lower() != "configured":
            validate_ntp_organization(organization)
        runner.check_policy(organization)
        return self._start(
            "sntp_lookup",
            self._run_sntp_dispatch,
            runner,
            client,
            organization,
            owner_id=owner_id,
        )

    def _ip_lookup_runner(self) -> IpLookupRunner:
        if self._ip_lookup is None:
            settings = self._settings()
            self._ip_lookup = IpLookupRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                geo_registry=self._geo_registry or GeoIpRegistry(settings.geoip_db),
                resolver=self._resolver,
                ipinfo_token=settings.ipinfo_token,
                cache=self._lookup_cache,
                max_ttl=settings.lookup_cache_ttl,
            )
        return self._ip_lookup

    async def start_ip_lookup(
        self, address: str, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin an IP lookup and return the run id the browser watches."""
        normalised, _is_ip = validate_ip_or_domain(address)
        runner = self._ip_lookup_runner()
        runner.check_policy(normalised)
        return self._start("ip_lookup", runner.run, normalised, client, owner_id=owner_id)

    def _whatismyip_runner(self) -> WhatIsMyIpRunner:
        if self._whatismyip is None:
            self._whatismyip = WhatIsMyIpRunner(
                self._lookup_policy or LookupPolicy(self._settings()),
                self._lookup_limiter or LookupRateLimiter(),
            )
        return self._whatismyip

    async def start_whatismyip(
        self, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin a public IPv4/IPv6 egress lookup for the PulseMonitor server."""
        runner = self._whatismyip_runner()
        runner.check_policy()
        return self._start("whatismyip", runner.run, client, owner_id=owner_id)

    def _ip_blacklist_runner(self) -> IpBlacklistRunner:
        if self._ip_blacklist is None:
            settings = self._settings()
            self._ip_blacklist = IpBlacklistRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                resolver=settings.dns_resolver,
                fallback_resolver=settings.dns_resolver_secondary,
            )
        return self._ip_blacklist

    async def start_ip_blacklist(
        self, address: str, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin a DNSBL check for a public IPv4 or IPv6 address."""
        runner = self._ip_blacklist_runner()
        target = runner.check_policy(address)
        return self._start("ip_blacklist", runner.run, target, client, owner_id=owner_id)

    def _domain_whois_runner(self) -> DomainWhoisRunner:
        if self._domain_whois is None:
            settings = self._settings()
            self._domain_whois = DomainWhoisRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                cache=self._lookup_cache,
                max_ttl=settings.lookup_cache_ttl,
            )
        return self._domain_whois

    async def start_domain_whois(
        self, domain: str, *, client: str = "unknown", owner_id: int | None = None
    ) -> str:
        """Begin a domain WHOIS lookup and return the run id the browser watches."""
        target = validate_domain(domain)
        runner = self._domain_whois_runner()
        runner.check_policy()
        return self._start("domain_whois", runner.run, target, client, owner_id=owner_id)

    def _bgp_info_runner(self) -> BgpInfoRunner:
        if self._bgp_info is None:
            settings = self._settings()
            self._bgp_info = BgpInfoRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                cache=self._lookup_cache,
                max_ttl=settings.lookup_cache_ttl,
            )
        return self._bgp_info

    async def start_bgp_info(
        self,
        asn: str,
        view: str = "info",
        *,
        client: str = "unknown",
        owner_id: int | None = None,
    ) -> str:
        """Begin a BGP information lookup and return the run id the browser watches."""
        parsed_asn = validate_asn(asn)
        parsed_view = validate_bgp_view(view)
        runner = self._bgp_info_runner()
        runner.check_policy(parsed_view)
        return self._start(
            "bgp_info", runner.run, f"AS{parsed_asn}", parsed_view, client, owner_id=owner_id
        )

    def _port_scan_runner(self) -> PortScanRunner:
        if self._port_scan is None:
            settings = self._settings()
            self._port_scan = PortScanRunner(
                self._lookup_policy or LookupPolicy(settings),
                self._lookup_limiter or LookupRateLimiter(),
                resolver=self._resolver,
            )
        return self._port_scan

    async def start_port_scan(
        self,
        target: str,
        ports: tuple[int, ...] | None = None,
        *,
        client: str = "unknown",
        owner_id: int | None = None,
    ) -> str:
        """Begin a bounded TCP connect-scan and return the run id the browser watches."""
        normalised = validate_scan_target(target)
        chosen_ports = PORT_PRESETS["common"] if ports is None else ports
        runner = self._port_scan_runner()
        try:
            ip = validate_ip_address(normalised)
        except Exception:
            ip = None
        if ip is not None:
            scope = "local" if is_local_scope(classify_address(ip)) else "external"
            runner._policy.allow("port-scan", scope=scope)
        return self._start(
            "port_scan", runner.run, normalised, chosen_ports, client, owner_id=owner_id
        )

    def lookup_status(self) -> dict[str, object]:
        """Return explicit enabled/disabled status and attribution for every lookup tool."""
        settings = self._settings()
        policy = self._lookup_policy or LookupPolicy(settings)
        mx_scope = self._mx_runner()._scope()
        dns_scope = self._dns_runner()._scope()
        sntp_scope = self._sntp_runner()._scope()
        rdap_reason = policy.reason("rdap", scope="external")
        whois_reason = policy.reason("whois43", scope="external")
        ipinfo_reason = policy.reason("ipinfo", scope="external")
        geo_reason = policy.reason("geoip", scope="local")
        ip_reason: str | None
        if (
            geo_reason is None
            or ipinfo_reason is None
            or rdap_reason is None
            or whois_reason is None
        ):
            ip_reason = None
        else:
            ip_reason = ipinfo_reason or rdap_reason
        domain_reason = None if (rdap_reason is None or whois_reason is None) else rdap_reason
        bgp_reason = policy.reason("bgp", scope="external")
        public_ip_reason = policy.reason("public-ip", scope="external")
        ip_blacklist_reason = policy.reason("ip-blacklist", scope="external")
        return {
            "external_lookups": settings.external_lookups,
            "sources": {
                "mac_lookup": {
                    "enabled": policy.available("oui", scope="local"),
                    "reason": policy.reason("oui", scope="local"),
                },
                "mx_lookup": {
                    "enabled": policy.available("mx", scope=mx_scope),
                    "reason": policy.reason("mx", scope=mx_scope),
                },
                "dns_lookup": {
                    "enabled": policy.available("dns", scope=dns_scope),
                    "reason": policy.reason("dns", scope=dns_scope),
                },
                "sntp_lookup": {
                    "enabled": policy.available("sntp", scope=sntp_scope),
                    "reason": policy.reason("sntp", scope=sntp_scope),
                },
                "sntp_pool": {
                    "enabled": policy.available("sntp_pool", scope="external"),
                    "reason": policy.reason("sntp_pool", scope="external"),
                },
                "port_scan_local": {
                    "enabled": policy.available("port-scan", scope="local"),
                    "reason": policy.reason("port-scan", scope="local"),
                },
                "port_scan_remote": {
                    "enabled": policy.available("port-scan", scope="external"),
                    "reason": policy.reason("port-scan", scope="external"),
                },
                "ip_lookup": {
                    "enabled": ip_reason is None,
                    "reason": ip_reason,
                },
                "ipinfo": {
                    "enabled": ipinfo_reason is None,
                    "reason": ipinfo_reason,
                    "token_configured": bool(settings.ipinfo_token),
                },
                "geoip": {
                    "enabled": geo_reason is None,
                    "reason": geo_reason,
                },
                "domain_whois": {
                    "enabled": domain_reason is None,
                    "reason": domain_reason,
                },
                "bgp_info": {
                    "enabled": bgp_reason is None,
                    "reason": bgp_reason,
                },
                "whatismyip": {
                    "enabled": public_ip_reason is None,
                    "reason": public_ip_reason,
                },
                "ip_blacklist": {
                    "enabled": ip_blacklist_reason is None,
                    "reason": ip_blacklist_reason,
                },
                "rdap": {
                    "enabled": rdap_reason is None,
                    "reason": rdap_reason,
                },
            },
            "attribution": {
                "oui": "IEEE OUI / MA-M / MA-S Registries",
                "geoip": GEOIP_ATTRIBUTION,
                "ipinfo": IPINFO_ATTRIBUTION,
            },
            "sntp_pools": list_ntp_pool_organizations(),
            "dns_record_types": list(DNS_RECORD_TYPES),
            "dns_resolvers": {
                "primary": settings.dns_resolver or "",
                "secondary": settings.dns_resolver_secondary or "",
            },
        }

    async def _resolve(self, target: str) -> str:
        """Turn a hostname into an address, or raise `InvalidTargetError`."""
        if self._resolver is None:
            return target

        resolution = await asyncio.to_thread(self._resolver.resolve, target)
        if not resolution.ok:
            raise InvalidTargetError(resolution.error or f"could not resolve {target}")
        return resolution.address or target

    async def run_ping(self, run_id: str, address: str, count: int, emit: EmitEvent) -> None:
        """Send `count` echo requests, one detailed line each."""
        started = time.monotonic()
        started_at = datetime.now(UTC).isoformat()
        received = 0
        rtts: list[float] = []
        emit(
            {
                "run_id": run_id,
                "tool": "ping",
                "event": "started",
                "address": address,
                "count": count,
                "timeout_ms": self._timeout_ms,
                "interval_seconds": self._interval_seconds,
            }
        )

        for sequence in range(1, count + 1):
            result = await asyncio.to_thread(
                self._pinger.ping, address, timeout_ms=self._timeout_ms
            )
            if result.outcome is PingOutcome.REPLY:
                received += 1
                if result.rtt_ms is not None:
                    rtts.append(result.rtt_ms)
            line = PingLine(
                sequence=sequence,
                outcome=result.outcome.value,
                rtt_ms=result.rtt_ms,
                address=result.address,
                error=result.error,
                status=result.status,
                timeout_ms=self._timeout_ms,
                at=datetime.now(UTC).isoformat(),
            )
            emit({"run_id": run_id, "tool": "ping", **line.as_event()})

            if sequence < count:
                await asyncio.sleep(self._interval_seconds)

        emit(
            {
                "run_id": run_id,
                "tool": "ping",
                "event": "finished",
                "sent": count,
                "received": received,
                "loss_pct": round((count - received) / count * 100, 3),
                "min_rtt_ms": min(rtts) if rtts else None,
                "avg_rtt_ms": round(sum(rtts) / len(rtts), 2) if rtts else None,
                "max_rtt_ms": max(rtts) if rtts else None,
                "jitter_ms": _rtt_jitter(rtts),
                "started_at": started_at,
                "finished_at": datetime.now(UTC).isoformat(),
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )

    async def run_traceroute(self, run_id: str, address: str, emit: EmitEvent) -> None:
        """Send echo requests with a rising hop limit until the destination answers."""
        started = time.monotonic()
        started_at = datetime.now(UTC).isoformat()
        emit(
            {
                "run_id": run_id,
                "tool": "traceroute",
                "event": "started",
                "address": address,
                "timeout_ms": self._timeout_ms,
                "max_hops": MAX_HOPS,
            }
        )

        reached = False
        received = 0
        hops = 0
        rtts: list[float] = []
        for hop in range(1, MAX_HOPS + 1):
            hops = hop
            result = await asyncio.to_thread(
                self._pinger.ping, address, timeout_ms=self._timeout_ms, ttl=hop
            )
            line = _hop_from(hop, result, timeout_ms=self._timeout_ms)
            if line.outcome in {"reply", "hop"}:
                received += 1
                if line.rtt_ms is not None:
                    rtts.append(line.rtt_ms)
            emit({"run_id": run_id, "tool": "traceroute", **line.as_event()})

            if line.outcome == "reply":
                reached = True
                break
            if line.outcome == "error" and line.address is None:
                # A failure that names no responder means the trace cannot continue.
                break

        emit(
            {
                "run_id": run_id,
                "tool": "traceroute",
                "event": "finished",
                "reached": reached,
                "hops": hops,
                "sent": hops,
                "received": received,
                "loss_pct": round((hops - received) / hops * 100, 3) if hops else 0.0,
                "min_rtt_ms": min(rtts) if rtts else None,
                "avg_rtt_ms": round(sum(rtts) / len(rtts), 2) if rtts else None,
                "max_rtt_ms": max(rtts) if rtts else None,
                "started_at": started_at,
                "finished_at": datetime.now(UTC).isoformat(),
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )

    async def run_pathping(self, run_id: str, address: str, emit: EmitEvent) -> None:
        """Probe each hop several times and report loss and latency statistics."""
        started = time.monotonic()
        started_at = datetime.now(UTC).isoformat()
        emit(
            {
                "run_id": run_id,
                "tool": "pathping",
                "event": "started",
                "address": address,
                "probes": PATHING_PROBES,
                "timeout_ms": self._timeout_ms,
                "max_hops": MAX_HOPS,
            }
        )

        reached = False
        hops = 0
        total_sent = 0
        total_received = 0
        all_rtts: list[float] = []
        for hop in range(1, MAX_HOPS + 1):
            hops = hop
            results: list[PingResult] = []
            for probe in range(PATHING_PROBES):
                results.append(
                    await asyncio.to_thread(
                        self._pinger.ping,
                        address,
                        timeout_ms=self._timeout_ms,
                        ttl=hop,
                    )
                )
                if probe < PATHING_PROBES - 1:
                    await asyncio.sleep(self._interval_seconds / PATHING_PROBES)

            line = _pathping_from(hop, results, timeout_ms=self._timeout_ms)
            total_sent += line.sent
            total_received += line.received
            if line.avg_rtt_ms is not None:
                all_rtts.append(line.avg_rtt_ms)
            emit({"run_id": run_id, "tool": "pathping", **line.as_event()})
            if line.outcome == "reply":
                reached = True
                break
            if line.outcome == "error" and line.address is None:
                break

        emit(
            {
                "run_id": run_id,
                "tool": "pathping",
                "event": "finished",
                "reached": reached,
                "hops": hops,
                "probes": PATHING_PROBES,
                "sent": total_sent,
                "received": total_received,
                "loss_pct": round((total_sent - total_received) / total_sent * 100, 3)
                if total_sent
                else 0.0,
                "min_rtt_ms": min(all_rtts) if all_rtts else None,
                "avg_rtt_ms": round(sum(all_rtts) / len(all_rtts), 2) if all_rtts else None,
                "max_rtt_ms": max(all_rtts) if all_rtts else None,
                "started_at": started_at,
                "finished_at": datetime.now(UTC).isoformat(),
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )

    async def run_nslookup(self, run_id: str, address: str, emit: EmitEvent) -> None:
        """Look up a name through the system resolver and report every IPv4 address."""
        started = time.monotonic()
        emit(
            {
                "run_id": run_id,
                "tool": "nslookup",
                "event": "started",
                "address": address,
                "resolver": "system DNS",
            }
        )
        result = await asyncio.to_thread(self._lookup, address)
        emit(
            {
                "run_id": run_id,
                "tool": "nslookup",
                "event": "result",
                "query": result.query,
                "addresses": list(result.addresses),
                "error": result.error,
                "lookup_ms": result.duration_ms,
                "at": datetime.now(UTC).isoformat(),
                "detail": (
                    f"resolved {len(result.addresses)} address(es)"
                    if result.ok
                    else (result.error or "no address returned")
                ),
            }
        )
        emit(
            {
                "run_id": run_id,
                "tool": "nslookup",
                "event": "finished",
                "ok": result.ok,
                "found": len(result.addresses),
                "query": result.query,
                "addresses": list(result.addresses),
                "error": result.error,
                "lookup_ms": result.duration_ms,
                "at": datetime.now(UTC).isoformat(),
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )

    def _start(
        self,
        tool: str,
        runner: Callable[..., Awaitable[None]],
        *args: object,
        owner_id: int | None = None,
    ) -> str:
        if len(self._tasks) >= self._max_concurrent:
            raise ToolBusyError(
                f"{self._max_concurrent} tools are already running; wait for one to finish"
            )

        run_id = uuid.uuid4().hex
        self._run_history.begin(run_id, tool, owner_id)

        async def run() -> None:
            try:
                await runner(run_id, *args, self._emit)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("the %s run %s failed", tool, run_id)
                self._emit(
                    {
                        "run_id": run_id,
                        "tool": tool,
                        "event": "failed",
                        "error": "The tool stopped unexpectedly",
                    }
                )
            finally:
                self._tasks.pop(run_id, None)

        self._tasks[run_id] = asyncio.create_task(run(), name=f"{tool}-{run_id}")
        return run_id

    def _emit(self, event: dict[str, Any]) -> None:
        self._run_history.record(event)
        if self._hub is not None:
            self._hub.publish_tool(event)

    async def stop(self) -> None:
        """Cancel every run, for shutdown."""
        for task in list(self._tasks.values()):
            task.cancel()
        for task in list(self._tasks.values()):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._tasks.clear()


def _hop_from(hop: int, result: PingResult, *, timeout_ms: int | None = None) -> HopLine:
    """Turn one echo request into a hop line.

    A reply means the destination answered. A status of `IP_TTL_EXPIRED_TRANSIT` means a router on
    the way answered because the hop limit ran out, which is what makes a hop visible.
    """
    at = datetime.now(UTC).isoformat()
    if result.outcome is PingOutcome.REPLY:
        return HopLine(
            hop,
            "reply",
            result.address,
            result.rtt_ms,
            status=result.status,
            timeout_ms=timeout_ms,
            at=at,
        )

    if result.status == IP_TTL_EXPIRED_TRANSIT or (
        result.status is not None and result.status not in (IP_SUCCESS,) and result.address
    ):
        return HopLine(
            hop,
            "hop",
            result.address,
            result.rtt_ms,
            status=result.status,
            timeout_ms=timeout_ms,
            at=at,
        )

    if result.outcome is PingOutcome.TIMEOUT:
        return HopLine(hop, "timeout", timeout_ms=timeout_ms, at=at)

    return HopLine(
        hop,
        "error",
        result.address,
        result.rtt_ms,
        result.error,
        status=result.status,
        timeout_ms=timeout_ms,
        at=at,
    )


def _responded(result: PingResult) -> bool:
    return result.outcome is PingOutcome.REPLY or (
        result.address is not None
        and result.status is not None
        and result.status != IP_REQ_TIMED_OUT
    )


def _rtt_jitter(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    differences = [abs(right - left) for left, right in pairwise(values)]
    return round(sum(differences) / len(differences), 2)


def _pathping_from(hop: int, results: list[PingResult], *, timeout_ms: int) -> PathpingLine:
    responders = [result for result in results if _responded(result)]
    addresses = [result.address for result in responders if result.address]
    rtts = [result.rtt_ms for result in responders if result.rtt_ms is not None]
    replies = [result for result in results if result.outcome is PingOutcome.REPLY]
    timeouts = [result for result in results if result.outcome is PingOutcome.TIMEOUT]
    statuses = tuple(
        dict.fromkeys(
            describe_status(result.status) for result in results if result.status is not None
        )
    )

    if replies:
        outcome = "reply"
    elif responders:
        outcome = "hop"
    elif len(timeouts) == len(results):
        outcome = "timeout"
    else:
        outcome = "error"

    received = len(responders)
    sent = len(results)
    loss = (sent - received) / sent * 100 if sent else 0.0
    detail = f"{received}/{sent} responses"
    if loss:
        detail += f", {loss:.1f}% loss"
    if statuses:
        detail += "; " + ", ".join(statuses)

    return PathpingLine(
        hop=hop,
        outcome=outcome,
        address=addresses[0] if addresses else None,
        sent=sent,
        received=received,
        loss_pct=round(loss, 3),
        min_rtt_ms=min(rtts) if rtts else None,
        avg_rtt_ms=round(sum(rtts) / len(rtts), 2) if rtts else None,
        max_rtt_ms=max(rtts) if rtts else None,
        statuses=statuses,
        detail=detail,
        at=datetime.now(UTC).isoformat(),
    )


__all__ = [
    "MAX_CONCURRENT_RUNS",
    "MAX_HOPS",
    "MAX_PING_COUNT",
    "MIN_PING_COUNT",
    "PATHING_PROBES",
    "HopLine",
    "InvalidTargetError",
    "PathpingLine",
    "PingLine",
    "ToolBusyError",
    "ToolError",
    "ToolService",
    "validate_count",
    "validate_target",
]
