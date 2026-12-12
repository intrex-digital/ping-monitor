"""The on-demand ping and traceroute.

Both run the same ICMP module the monitor uses, from a thread, and stream one line at a time so the
browser sees progress instead of waiting for the end. Neither runs a shell command.
"""

import asyncio
import contextlib
import ipaddress
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any, Protocol

from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.dns import DnsCache
from app.network.dns_lookup import NameLookup, lookup_name
from app.network.ip_status import (
    IP_REQ_TIMED_OUT,
    IP_SUCCESS,
    IP_TTL_EXPIRED_TRANSIT,
    describe_status,
)
from app.network.results import PingOutcome, PingResult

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

EmitEvent = Callable[[dict[str, Any]], None]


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

    @property
    def running(self) -> int:
        """How many tool runs are in flight."""
        return len(self._tasks)

    async def start_ping(self, address: str, count: int) -> str:
        """Begin a ping and return the run id the browser watches for.

        A hostname is resolved before the run starts, in a worker thread, so the event loop keeps
        serving the dashboard while the lookup happens. A name that will not resolve is a refusal
        the person can read, not one red line inside the output.
        """
        target = validate_target(address)
        packets = validate_count(count)
        resolved = await self._resolve(target)
        return self._start("ping", self.run_ping, resolved, packets)

    async def start_traceroute(self, address: str) -> str:
        """Begin a traceroute and return the run id."""
        target = validate_target(address)
        resolved = await self._resolve(target)
        return self._start("traceroute", self.run_traceroute, resolved)

    async def start_pathping(self, address: str) -> str:
        """Begin a pathping and return the run id."""
        target = validate_target(address)
        resolved = await self._resolve(target)
        return self._start("pathping", self.run_pathping, resolved)

    async def start_nslookup(self, address: str) -> str:
        """Begin a detailed DNS lookup and return the run id."""
        target = validate_target(address)
        return self._start("nslookup", self.run_nslookup, target)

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

    def _start(self, tool: str, runner: Callable[..., Awaitable[None]], *args: object) -> str:
        if len(self._tasks) >= self._max_concurrent:
            raise ToolBusyError(
                f"{self._max_concurrent} tools are already running; wait for one to finish"
            )

        run_id = uuid.uuid4().hex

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
