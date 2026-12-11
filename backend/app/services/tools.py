"""The on-demand ping and traceroute.

Both run the same ICMP module the monitor uses, from a thread, and stream one line at a time so the
browser sees progress instead of waiting for the end. Neither runs a shell command.
"""

import asyncio
import contextlib
import ipaddress
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.dns import DnsCache
from app.network.ip_status import IP_SUCCESS, IP_TTL_EXPIRED_TRANSIT
from app.network.results import PingOutcome, PingResult

logger = logging.getLogger(__name__)

#: Limits: PRD.md says "a limited packet count", and a traceroute stops after thirty hops.
MIN_PING_COUNT = 1
MAX_PING_COUNT = 20
MAX_HOPS = 30
MAX_ADDRESS_LENGTH = 253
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

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "line",
            "sequence": self.sequence,
            "outcome": self.outcome,
            "rtt_ms": self.rtt_ms,
            "address": self.address,
            "error": self.error,
        }


@dataclass(frozen=True, slots=True)
class HopLine:
    """One hop of a traceroute."""

    hop: int
    outcome: str
    address: str | None = None
    rtt_ms: float | None = None
    error: str | None = None

    def as_event(self) -> dict[str, Any]:
        return {
            "event": "hop",
            "hop": self.hop,
            "outcome": self.outcome,
            "address": self.address,
            "rtt_ms": self.rtt_ms,
            "error": self.error,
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
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        interval_seconds: float = 1.0,
        max_concurrent: int = MAX_CONCURRENT_RUNS,
    ) -> None:
        if max_concurrent < 1:
            raise ValueError("at least one tool run must be allowed")
        self._pinger = pinger
        self._hub = hub
        self._resolver = resolver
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

    async def _resolve(self, target: str) -> str:
        """Turn a hostname into an address, or raise `InvalidTargetError`."""
        if self._resolver is None:
            return target

        resolution = await asyncio.to_thread(self._resolver.resolve, target)
        if not resolution.ok:
            raise InvalidTargetError(resolution.error or f"could not resolve {target}")
        return resolution.address or target

    async def run_ping(self, run_id: str, address: str, count: int, emit: EmitEvent) -> None:
        """Send `count` echo requests, one line each."""
        emit({"run_id": run_id, "tool": "ping", "event": "started", "address": address})

        for sequence in range(1, count + 1):
            result = await asyncio.to_thread(
                self._pinger.ping, address, timeout_ms=self._timeout_ms
            )
            line = PingLine(
                sequence=sequence,
                outcome=result.outcome.value,
                rtt_ms=result.rtt_ms,
                address=result.address,
                error=result.error,
            )
            emit({"run_id": run_id, "tool": "ping", **line.as_event()})

            if sequence < count:
                await asyncio.sleep(self._interval_seconds)

        emit({"run_id": run_id, "tool": "ping", "event": "finished"})

    async def run_traceroute(self, run_id: str, address: str, emit: EmitEvent) -> None:
        """Send echo requests with a rising hop limit until the destination answers."""
        emit({"run_id": run_id, "tool": "traceroute", "event": "started", "address": address})

        reached = False
        for hop in range(1, MAX_HOPS + 1):
            result = await asyncio.to_thread(
                self._pinger.ping, address, timeout_ms=self._timeout_ms, ttl=hop
            )
            line = _hop_from(hop, result)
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


def _hop_from(hop: int, result: PingResult) -> HopLine:
    """Turn one echo request into a hop line.

    A reply means the destination answered. A status of `IP_TTL_EXPIRED_TRANSIT` means a router on
    the way answered because the hop limit ran out, which is what makes a hop visible.
    """
    if result.outcome is PingOutcome.REPLY:
        return HopLine(hop, "reply", result.address, result.rtt_ms)

    if result.status == IP_TTL_EXPIRED_TRANSIT or (
        result.status is not None and result.status not in (IP_SUCCESS,) and result.address
    ):
        return HopLine(hop, "hop", result.address, result.rtt_ms)

    if result.outcome is PingOutcome.TIMEOUT:
        return HopLine(hop, "timeout")

    return HopLine(hop, "error", result.address, result.rtt_ms, result.error)


__all__ = [
    "MAX_CONCURRENT_RUNS",
    "MAX_HOPS",
    "MAX_PING_COUNT",
    "MIN_PING_COUNT",
    "HopLine",
    "InvalidTargetError",
    "PingLine",
    "ToolBusyError",
    "ToolError",
    "ToolService",
    "validate_count",
    "validate_target",
]
