"""Tests for ICMP MTR and PMTUD path diagnostics."""

import asyncio
from collections.abc import Coroutine
from typing import Any

import pytest

from app.monitor.path_engine import PathCapabilityError, PathEngine
from app.network.ip_status import IP_SUCCESS, IP_TTL_EXPIRED_TRANSIT
from app.network.results import PingResult


class ScriptedPathProbe:
    def __init__(
        self, by_ttl: dict[int, list[PingResult]], pmtud: dict[int, PingResult] | None = None
    ):
        self.by_ttl = by_ttl
        self.pmtud = pmtud or {}
        self.calls: list[tuple[int, int, bool]] = []
        self._index: dict[int, int] = {}

    def ping(
        self,
        address: str,
        *,
        timeout_ms: int,
        ttl: int | None,
        payload_bytes: int,
        df: bool,
    ) -> PingResult:
        self.calls.append((ttl or 0, payload_bytes, df))
        if df:
            return self.pmtud.get(payload_bytes, PingResult.timeout())
        index = self._index.get(ttl or 0, 0)
        answers = self.by_ttl.get(ttl or 0, [PingResult.timeout()])
        self._index[ttl or 0] = index + 1
        return answers[index % len(answers)]


def run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coroutine)


def test_mtr_builds_hops_and_flags_probable_rate_limit() -> None:
    probe = ScriptedPathProbe(
        {
            1: [
                PingResult.failed(
                    "IP_TTL_EXPIRED_TRANSIT",
                    address="10.0.0.1",
                    status=IP_TTL_EXPIRED_TRANSIT,
                ),
                PingResult.timeout(),
            ],
            2: [PingResult.reply(8.0, address="10.0.0.2", status=IP_SUCCESS)],
        }
    )
    engine = PathEngine(probe, probes_per_hop=2, interval_seconds=0, enrich=False)
    result = run(engine.trace("10.0.0.2"))

    assert result.reached is True
    assert [hop.hop_num for hop in result.hops] == [1, 2]
    first = result.hops[0]
    assert first.sent_count == 2
    assert first.recv_count == 1
    assert first.loss_pct == 50
    assert first.hop_ips == ("10.0.0.1",)
    assert first.probable_rate_limit is True
    assert result.hops[1].loss_pct == 0
    assert len(result.path_hash) == 64


def test_a_silent_hop_is_retained_and_the_trace_continues() -> None:
    probe = ScriptedPathProbe(
        {
            1: [PingResult.timeout()],
            2: [PingResult.reply(8.0, address="10.0.0.2", status=IP_SUCCESS)],
        }
    )
    result = run(
        PathEngine(probe, probes_per_hop=1, interval_seconds=0, enrich=False).trace("10.0.0.2")
    )

    assert [hop.hop_num for hop in result.hops] == [1, 2]
    assert result.hops[0].recv_count == 0
    assert result.hops[0].hop_ips == ()
    assert result.reached is True


def test_udp_path_mode_reports_capability_instead_of_hanging() -> None:
    engine = PathEngine(ScriptedPathProbe({}), enrich=False)
    with pytest.raises(PathCapabilityError, match="raw-socket"):
        run(engine.trace("10.0.0.1", mode="udp"))


class MtuProbe:
    def __init__(self, ceiling: int, *, timeout_above: bool = False) -> None:
        self.ceiling = ceiling
        self.timeout_above = timeout_above
        self.calls: list[int] = []

    def ping(
        self,
        address: str,
        *,
        timeout_ms: int,
        ttl: int | None,
        payload_bytes: int,
        df: bool,
    ) -> PingResult:
        self.calls.append(payload_bytes)
        if payload_bytes <= self.ceiling:
            return PingResult.reply(1.0, address=address)
        if self.timeout_above:
            return PingResult.timeout()
        return PingResult.failed("IP_PACKET_TOO_BIG", status=11009)


def test_pmtud_clear_max_endpoint() -> None:
    probe = MtuProbe(2000)
    result = run(PathEngine(probe, enrich=False).pmtud("10.0.0.1"))

    assert result.classification == "clear"
    assert result.path_mtu == 1500
    assert result.probes == 1
    assert result.points[0].wire_mtu == 1500


def test_pmtud_binary_search_finds_path_mtu_in_budget() -> None:
    probe = MtuProbe(1400)
    result = run(PathEngine(probe, enrich=False).pmtud("10.0.0.1"))

    assert result.classification == "path-mtu-found"
    assert result.path_mtu in (1427, 1428)
    assert result.probes <= 10
    assert any(point.result == "fragmentation-needed" for point in result.points)


def test_pmtud_flags_timeout_blackhole() -> None:
    probe = MtuProbe(548, timeout_above=True)
    result = run(PathEngine(probe, enrich=False).pmtud("10.0.0.1"))

    assert result.classification == "mtu-blackhole"
    assert result.path_mtu == 576
    assert result.blackhole is True
    assert result.probes <= 10


def test_pmtud_reports_unreachable_when_minimum_fails() -> None:
    probe = MtuProbe(0, timeout_above=True)
    result = run(PathEngine(probe, enrich=False).pmtud("10.0.0.1"))

    assert result.classification == "unreachable"
    assert result.path_mtu is None


class FilteredMtuProbe:
    def ping(
        self,
        address: str,
        *,
        timeout_ms: int,
        ttl: int | None,
        payload_bytes: int,
        df: bool,
    ) -> PingResult:
        return PingResult.timeout() if df else PingResult.reply(1.0, address=address)


def test_pmtud_marks_icmp_filtered_when_df_fails_but_non_df_passes() -> None:
    result = run(PathEngine(FilteredMtuProbe(), enrich=False).pmtud("10.0.0.1"))

    assert result.classification == "icmp-filtered"
    assert result.path_mtu is None
    assert any(point.df is False and point.result == "ok" for point in result.points)


def test_pmtud_rejects_ipv6_instead_of_using_ipv4_overhead() -> None:
    with pytest.raises(PathCapabilityError, match="IPv6"):
        run(PathEngine(MtuProbe(2000), enrich=False).pmtud("2001:db8::1"))
