"""Tests for ICMP MTR and PMTUD path diagnostics."""

import asyncio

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


def run(coroutine):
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


def test_udp_path_mode_reports_capability_instead_of_hanging() -> None:
    engine = PathEngine(ScriptedPathProbe({}), enrich=False)
    with pytest.raises(PathCapabilityError, match="raw-socket"):
        run(engine.trace("10.0.0.1", mode="udp"))


def test_pmtud_distinguishes_fragmentation_needed_and_blackhole() -> None:
    probe = ScriptedPathProbe(
        {},
        pmtud={
            576: PingResult.reply(1.0, address="10.0.0.1"),
            1200: PingResult.reply(2.0, address="10.0.0.1"),
            1400: PingResult.reply(3.0, address="10.0.0.1"),
            1472: PingResult.failed("IP_PACKET_TOO_BIG", status=11009),
            1500: PingResult.timeout(),
        },
    )
    engine = PathEngine(probe, enrich=False)
    result = run(engine.pmtud("10.0.0.1"))

    assert result.path_mtu == 1400
    assert result.blackhole is True
    assert [point.result for point in result.points] == [
        "ok",
        "ok",
        "ok",
        "fragmentation-needed",
        "timeout",
    ]
