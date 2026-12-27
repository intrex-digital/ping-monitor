"""Dispatch one probe to ICMP, TCP or UDP, and measure name lookup separately.

The executor is the network layer's protocol switch. It resolves a hostname once, records the lookup
time, then calls the protocol implementation with the resolved IPv4 address and that protocol's
timeout. Callers receive a single `PingResult` with `dns_lookup_us` filled in for names.
"""

from __future__ import annotations

import ipaddress
import time
from dataclasses import replace
from typing import Protocol

from app.network.base import DEFAULT_TIMEOUT_MS, Pinger
from app.network.dns import DnsCache, Resolution
from app.network.icmp import IcmpPinger
from app.network.results import PingResult
from app.network.tcp import TcpProbe
from app.network.udp import UdpProbe

SUPPORTED_PROTOCOLS = frozenset({"icmp", "tcp", "udp"})


class HostProbe(Protocol):
    """What the worker needs from the executor."""

    def probe(
        self,
        host: str,
        *,
        protocol: str,
        port: int | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        payload_bytes: int = 56,
    ) -> PingResult:
        """Probe `host` with one protocol, returning a result rather than raising."""
        ...


class Resolver(Protocol):
    """The resolver surface used by `ProbeExecutor`."""

    def resolve(self, host: str) -> Resolution: ...


class TransportProbe(Protocol):
    """The TCP or UDP probe surface used by `ProbeExecutor`."""

    def probe(
        self,
        host: str,
        *,
        port: int,
        timeout_ms: int,
        payload_bytes: int = 56,
    ) -> PingResult: ...


def _is_literal(host: str) -> bool:
    try:
        ipaddress.IPv4Address(host.strip())
    except ValueError:
        return False
    return True


class ProbeExecutor:
    """The single protocol switch used by the local worker."""

    def __init__(
        self,
        *,
        resolver: Resolver | None = None,
        icmp: Pinger | None = None,
        tcp: TransportProbe | None = None,
        udp: TransportProbe | None = None,
    ) -> None:
        self._resolver = resolver if resolver is not None else DnsCache()
        self._icmp = icmp if icmp is not None else IcmpPinger()
        self._tcp = tcp if tcp is not None else TcpProbe()
        self._udp = udp if udp is not None else UdpProbe()

    def probe(
        self,
        host: str,
        *,
        protocol: str,
        port: int | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        payload_bytes: int = 56,
    ) -> PingResult:
        protocol = protocol.lower()
        if protocol not in SUPPORTED_PROTOCOLS:
            return PingResult.failed(f"unsupported protocol: {protocol}")
        if timeout_ms < 1:
            return PingResult.failed("the timeout must be at least 1 millisecond")
        if protocol in {"tcp", "udp"} and port is None:
            return PingResult.failed(f"{protocol} needs a port")

        literal = _is_literal(host)
        if literal:
            address = str(ipaddress.IPv4Address(host.strip()))
            dns_us = None
        else:
            lookup_started = time.perf_counter()
            resolution = self._resolver.resolve(host)
            dns_us = round((time.perf_counter() - lookup_started) * 1_000_000)
            if not resolution.ok or resolution.address is None:
                return replace(
                    PingResult.failed(resolution.error or f"could not resolve {host}"),
                    dns_lookup_us=dns_us,
                )
            address = resolution.address
        if protocol == "icmp":
            result = self._icmp.ping(address, timeout_ms=timeout_ms)
        elif protocol == "tcp":
            assert port is not None
            result = self._tcp.probe(address, port=port, timeout_ms=timeout_ms)
        else:
            assert port is not None
            result = self._udp.probe(
                address,
                port=port,
                timeout_ms=timeout_ms,
                payload_bytes=payload_bytes,
            )

        return replace(result, dns_lookup_us=dns_us)


__all__ = ["SUPPORTED_PROTOCOLS", "HostProbe", "ProbeExecutor"]
