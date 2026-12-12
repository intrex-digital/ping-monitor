"""The protocol executor: routing, DNS timing and timeout forwarding."""

from __future__ import annotations

import time

from app.network.dns import Resolution
from app.network.probes import ProbeExecutor
from app.network.results import PingResult


class FakeResolver:
    def __init__(self, address: str | None = "10.0.0.7", error: str | None = None) -> None:
        self.address = address
        self.error = error
        self.calls = 0

    def resolve(self, host: str) -> Resolution:
        self.calls += 1
        time.sleep(0.005)
        return Resolution(address=self.address, error=self.error)


class FakeIcmp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def ping(self, address: str, *, timeout_ms: int = 1000, ttl: int | None = None) -> PingResult:
        self.calls.append((address, timeout_ms))
        return PingResult.reply(2.0, address=address)


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int, int]] = []

    def probe(
        self,
        address: str,
        *,
        port: int,
        timeout_ms: int,
        payload_bytes: int = 56,
    ) -> PingResult:
        self.calls.append((address, port, timeout_ms, payload_bytes))
        return PingResult.reply(3.0, address=address)


def test_a_hostname_records_dns_time_and_uses_the_timeout() -> None:
    resolver = FakeResolver()
    icmp = FakeIcmp()
    executor = ProbeExecutor(resolver=resolver, icmp=icmp)

    result = executor.probe("example.test", protocol="icmp", timeout_ms=432)

    assert result.is_reply
    assert result.dns_lookup_us is not None
    assert result.dns_lookup_us >= 1000
    assert icmp.calls == [("10.0.0.7", 432)]


def test_an_ipv4_literal_has_no_dns_time_and_skips_name_work() -> None:
    resolver = FakeResolver()
    icmp = FakeIcmp()
    executor = ProbeExecutor(resolver=resolver, icmp=icmp)

    result = executor.probe("10.1.2.3", protocol="icmp", timeout_ms=100)

    assert result.is_reply
    assert result.dns_lookup_us is None
    assert resolver.calls == 0


def test_tcp_and_udp_receive_port_and_timeout() -> None:
    tcp = FakeTransport()
    udp = FakeTransport()
    executor = ProbeExecutor(resolver=FakeResolver(), tcp=tcp, udp=udp)

    tcp_result = executor.probe("example.test", protocol="tcp", port=443, timeout_ms=123)
    udp_result = executor.probe(
        "example.test", protocol="udp", port=53, timeout_ms=456, payload_bytes=12
    )

    assert tcp_result.is_reply
    assert tcp.calls == [("10.0.0.7", 443, 123, 56)]
    assert udp_result.is_reply
    assert udp.calls == [("10.0.0.7", 53, 456, 12)]


def test_a_protocol_without_a_port_is_refused() -> None:
    executor = ProbeExecutor(resolver=FakeResolver(), tcp=FakeTransport())

    result = executor.probe("example.test", protocol="tcp", timeout_ms=100)

    assert not result.is_reply
    assert result.error is not None


def test_an_unknown_protocol_is_refused() -> None:
    executor = ProbeExecutor(resolver=FakeResolver())

    result = executor.probe("example.test", protocol="icmp6", timeout_ms=100)

    assert not result.is_reply
    assert result.error is not None


def test_a_dns_failure_keeps_the_timing_and_does_not_probe() -> None:
    resolver = FakeResolver(address=None, error="could not resolve example.test")
    icmp = FakeIcmp()
    executor = ProbeExecutor(resolver=resolver, icmp=icmp)

    result = executor.probe("example.test", protocol="icmp", timeout_ms=100)

    assert not result.is_reply
    assert result.dns_lookup_us is not None
    assert icmp.calls == []
    assert "could not resolve" in (result.error or "")
