"""MTR-style path tracing and PMTUD on top of the ICMP probe.

ICMP is fully supported through the existing Windows ICMP API. UDP/TCP path modes need a raw socket
capable of receiving TTL-expired errors and matching them to a probe; when that capability is not
available the engine returns an explicit `PathCapabilityError` rather than pretending to have hops.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import pairwise
from typing import Protocol

from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.icmp import IcmpPinger
from app.network.ip_status import IP_TTL_EXPIRED_TRANSIT, describe_status
from app.network.path_enrich import HopEnricher, HopIdentity
from app.network.results import PingOutcome, PingResult
from app.network.tcp import TcpProbe


class PathCapabilityError(RuntimeError):
    """The platform/worker cannot run the selected trace mode."""


class PathProbe(Protocol):
    def ping(
        self,
        address: str,
        *,
        timeout_ms: int,
        ttl: int | None,
        payload_bytes: int,
        df: bool,
    ) -> PingResult: ...


class IcmpPathProbe:
    """Adapter that lets `PathEngine` use the ICMP pinger's path options."""

    def __init__(self, pinger: IcmpPinger | None = None) -> None:
        self._pinger = pinger if pinger is not None else IcmpPinger()

    def ping(
        self,
        address: str,
        *,
        timeout_ms: int,
        ttl: int | None,
        payload_bytes: int,
        df: bool,
    ) -> PingResult:
        return self._pinger.ping(
            address,
            timeout_ms=timeout_ms,
            ttl=ttl,
            payload_bytes=payload_bytes,
            df=df,
        )


@dataclass(frozen=True, slots=True)
class PathHop:
    hop_num: int
    hop_ips: tuple[str, ...]
    hostname: str | None
    asn: int | None
    as_org: str | None
    sent_count: int
    recv_count: int
    loss_pct: float
    rtt_min_us: int | None
    rtt_avg_us: int | None
    rtt_max_us: int | None
    jitter_us: int | None
    last_rtt_us: int | None
    statuses: tuple[str, ...]
    probable_rate_limit: bool = False


@dataclass(frozen=True, slots=True)
class PathRun:
    address: str
    mode: str
    probes_per_hop: int
    max_hops: int
    packet_size: int
    df: bool
    hops: tuple[PathHop, ...]
    path_hash: str
    reached: bool
    started_at: datetime
    finished_at: datetime
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PmtudPoint:
    size: int
    result: str
    status: int | None = None
    error: str | None = None
    rtt_ms: float | None = None
    wire_mtu: int | None = None
    df: bool = True


@dataclass(frozen=True, slots=True)
class PmtudResult:
    address: str
    points: tuple[PmtudPoint, ...]
    path_mtu: int | None
    blackhole: bool
    classification: str = "path-mtu-found"
    header_bytes: int = 28
    probes: int = 0


@dataclass(frozen=True, slots=True)
class TcpTiming:
    address: str
    port: int
    result: PingResult
    dns_lookup_us: int | None = None


class PathEngine:
    """Run bounded MTR and PMTUD probes with reverse DNS/ASN enrichment."""

    def __init__(
        self,
        probe: PathProbe | None = None,
        *,
        enricher: HopEnricher | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        probes_per_hop: int = 3,
        max_hops: int = 30,
        interval_seconds: float = 0.2,
        enrich: bool = True,
    ) -> None:
        self._probe = probe if probe is not None else IcmpPathProbe()
        self._enricher = enricher if enricher is not None else HopEnricher()
        self._timeout_ms = timeout_ms
        self._probes_per_hop = min(max(probes_per_hop, 1), 10)
        self._max_hops = min(max(max_hops, 1), 30)
        self._interval_seconds = max(interval_seconds, 0.0)
        self._enrich = enrich

    async def trace(
        self,
        address: str,
        *,
        mode: str = "icmp",
        port: int | None = None,
        packet_size: int = 32,
        df: bool = False,
        probes_per_hop: int | None = None,
        max_hops: int | None = None,
    ) -> PathRun:
        if mode not in {"icmp", "udp", "tcp"}:
            raise ValueError("path mode must be icmp, udp or tcp")
        if mode != "icmp":
            raise PathCapabilityError(
                f"{mode.upper()} path tracing needs a raw-socket TTL/error capability "
                "that this local worker does not expose; use ICMP or the TCP timing probe"
            )

        probes = min(max(probes_per_hop or self._probes_per_hop, 1), 10)
        hop_limit = min(max(max_hops or self._max_hops, 1), 30)
        started = datetime.now(UTC)
        hops: list[PathHop] = []
        reached = False
        for hop_num in range(1, hop_limit + 1):
            results = list(
                await asyncio.gather(
                    *(
                        asyncio.to_thread(
                            self._probe.ping,
                            address,
                            timeout_ms=self._timeout_ms,
                            ttl=hop_num,
                            payload_bytes=packet_size,
                            df=df,
                        )
                        for _ in range(probes)
                    )
                )
            )
            # Space repeated probes only between rounds, not after the final attempt.
            if self._interval_seconds:
                await asyncio.sleep(self._interval_seconds)

            hop = _hop_from(hop_num, results)
            hops.append(hop)
            if any(result.outcome is PingOutcome.REPLY for result in results):
                reached = True
                break

        hops = _mark_probable_rate_limits(hops, reached)
        if self._enrich:
            hops = await self._enrich_hops(hops)

        finished = datetime.now(UTC)
        return PathRun(
            address=address,
            mode=mode,
            probes_per_hop=probes,
            max_hops=hop_limit,
            packet_size=packet_size,
            df=df,
            hops=tuple(hops),
            path_hash=_path_hash(hops),
            reached=reached,
            started_at=started,
            finished_at=finished,
        )

    async def pmtud(
        self,
        address: str,
        *,
        min_payload: int = 548,
        max_payload: int = 1472,
        step_tolerance: int = 1,
        max_probes: int = 10,
    ) -> PmtudResult:
        """Bounded IPv4 DF search from the max endpoint, then binary/step verification.

        Payload is the ICMP payload; IPv4 wire MTU adds 28 bytes (20 IP + 8 ICMP). IPv6 is rejected
        explicitly until an IPv6 probe exists instead of reporting an MTU with the wrong overhead.
        """
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            parsed = None
        if isinstance(parsed, ipaddress.IPv6Address):
            raise PathCapabilityError("IPv6 PMTUD is not enabled; the current probe is IPv4-only")

        low_payload = max(min_payload, 1)
        high_payload = max(max_payload, low_payload + 1)
        tolerance = min(max(step_tolerance, 1), 16)
        budget = min(max(max_probes, 2), 10)
        header_bytes = 28
        points: list[PmtudPoint] = []
        timeout_seen = False

        async def probe(payload: int, *, df: bool = True) -> PmtudPoint | None:
            nonlocal timeout_seen
            if len(points) >= budget:
                return None
            result = await asyncio.to_thread(
                self._probe.ping,
                address,
                timeout_ms=self._timeout_ms,
                ttl=128,
                payload_bytes=payload,
                df=df,
            )
            if result.outcome is PingOutcome.REPLY:
                outcome = "ok"
            elif result.status == 11009 or "PACKET_TOO_BIG" in (result.error or ""):
                outcome = "fragmentation-needed"
            elif result.outcome is PingOutcome.TIMEOUT:
                outcome = "timeout"
                timeout_seen = True
            else:
                outcome = "error"
            point = PmtudPoint(
                size=payload,
                result=outcome,
                status=result.status,
                error=result.error,
                rtt_ms=result.rtt_ms,
                wire_mtu=payload + header_bytes,
                df=df,
            )
            points.append(point)
            return point

        max_point = await probe(high_payload)
        if max_point is not None and max_point.result == "ok":
            return PmtudResult(
                address=address,
                points=tuple(points),
                path_mtu=high_payload + header_bytes,
                blackhole=False,
                classification="clear",
                header_bytes=header_bytes,
                probes=len(points),
            )

        min_point = await probe(low_payload)
        if min_point is None or min_point.result != "ok":
            non_df = await probe(low_payload, df=False)
            if non_df is not None and non_df.result == "ok":
                return PmtudResult(
                    address=address,
                    points=tuple(points),
                    path_mtu=None,
                    blackhole=False,
                    classification="icmp-filtered",
                    header_bytes=header_bytes,
                    probes=len(points),
                )
            return PmtudResult(
                address=address,
                points=tuple(points),
                path_mtu=None,
                blackhole=False,
                classification="unreachable",
                header_bytes=header_bytes,
                probes=len(points),
            )

        low = low_payload
        high = high_payload
        while high - low > tolerance and len(points) < budget:
            middle = low + (high - low) // 2
            point = await probe(middle)
            if point is None:
                break
            if point.result == "ok":
                low = middle
            else:
                high = middle

        verification = await probe(low)
        if verification is not None and verification.result != "ok":
            return PmtudResult(
                address=address,
                points=tuple(points),
                path_mtu=None,
                blackhole=False,
                classification="unreachable",
                header_bytes=header_bytes,
                probes=len(points),
            )

        path_mtu = low + header_bytes
        blackhole = timeout_seen
        return PmtudResult(
            address=address,
            points=tuple(points),
            path_mtu=path_mtu,
            blackhole=blackhole,
            classification="mtu-blackhole" if blackhole else "path-mtu-found",
            header_bytes=header_bytes,
            probes=len(points),
        )

    async def tcp_timing(
        self, address: str, *, port: int, timeout_ms: int | None = None
    ) -> TcpTiming:
        result = await asyncio.to_thread(
            TcpProbe().probe,
            address,
            port=port,
            timeout_ms=self._timeout_ms if timeout_ms is None else timeout_ms,
        )
        return TcpTiming(address=address, port=port, result=result)

    async def _enrich_hops(self, hops: list[PathHop]) -> list[PathHop]:
        enriched: list[PathHop] = []
        for hop in hops:
            identity = HopIdentity()
            for responder in hop.hop_ips:
                try:
                    identity = await asyncio.wait_for(
                        asyncio.to_thread(self._enricher.resolve, responder), timeout=2.0
                    )
                except (TimeoutError, Exception):
                    identity = HopIdentity()
                if identity.hostname or identity.asn:
                    break
            enriched.append(
                replace(
                    hop,
                    hostname=identity.hostname,
                    asn=identity.asn,
                    as_org=identity.as_org,
                )
            )
        return enriched


def _hop_from(hop_num: int, results: list[PingResult]) -> PathHop:
    responders = [
        result.address
        for result in results
        if result.address is not None
        and (
            result.outcome is PingOutcome.REPLY
            or result.status == IP_TTL_EXPIRED_TRANSIT
            or result.outcome is PingOutcome.ERROR
        )
    ]
    unique_ips = tuple(dict.fromkeys(responders))
    rtts = [result.rtt_ms for result in results if result.rtt_ms is not None]
    received = len([result for result in results if result.address is not None])
    sent = len(results)
    loss = (sent - received) / sent * 100 if sent else 0.0
    statuses = tuple(
        dict.fromkeys(
            describe_status(result.status) for result in results if result.status is not None
        )
    )
    return PathHop(
        hop_num=hop_num,
        hop_ips=unique_ips,
        hostname=None,
        asn=None,
        as_org=None,
        sent_count=sent,
        recv_count=received,
        loss_pct=round(loss, 3),
        rtt_min_us=_us(min(rtts)) if rtts else None,
        rtt_avg_us=_us(sum(rtts) / len(rtts)) if rtts else None,
        rtt_max_us=_us(max(rtts)) if rtts else None,
        jitter_us=_jitter(rtts),
        last_rtt_us=_us(rtts[-1]) if rtts else None,
        statuses=statuses,
    )


def _mark_probable_rate_limits(hops: list[PathHop], reached: bool) -> list[PathHop]:
    marked: list[PathHop] = []
    for index, hop in enumerate(hops):
        next_clean = False
        if hop.loss_pct > 0:
            if index + 1 < len(hops):
                next_clean = hops[index + 1].loss_pct == 0
            elif reached:
                next_clean = True
        marked.append(replace(hop, probable_rate_limit=next_clean))
    return marked


def _path_hash(hops: list[PathHop]) -> str:
    shape = [(hop.hop_num, sorted(hop.hop_ips)) for hop in hops if hop.hop_ips]
    return hashlib.sha256(json.dumps(shape, separators=(",", ":")).encode()).hexdigest()


def _us(value: float) -> int:
    return round(value * 1000)


def _jitter(values: list[float]) -> int | None:
    if len(values) < 2:
        return None
    differences = [abs(right - left) for left, right in pairwise(values)]
    return _us(sum(differences) / len(differences))


__all__ = [
    "HopIdentity",
    "IcmpPathProbe",
    "PathCapabilityError",
    "PathEngine",
    "PathHop",
    "PathRun",
    "PmtudPoint",
    "PmtudResult",
    "TcpTiming",
]
