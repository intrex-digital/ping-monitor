"""The one-shot SNTP client: packet format, offset math, validation and read-only behaviour."""

import struct
from pathlib import Path

import pytest

from app.network.lookup import sntp
from app.network.lookup.client import TextResponse
from app.network.lookup.errors import LookupTransportError
from app.network.lookup.sntp import (
    CLIENT_MODE,
    NTP_EPOCH_DELTA,
    SntpResponseError,
    build_request,
    from_ntp_seconds,
    parse_reply,
    query_sntp,
    to_ntp_seconds,
)


def make_reply(
    echo: int,
    *,
    mode: int = 4,
    version: int = 4,
    leap: int = 0,
    stratum: int = 2,
    receive: int | None = None,
    transmit: int | None = None,
) -> bytes:
    packet = bytearray(48)
    packet[0] = (leap << 6) | (version << 3) | mode
    packet[1] = stratum
    packet[2] = 4
    packet[3] = 0xE9
    packet[12:16] = b"GPS\x00"
    struct.pack_into("!Q", packet, 24, echo)
    struct.pack_into("!Q", packet, 32, receive if receive is not None else echo + 2**32)
    struct.pack_into("!Q", packet, 40, transmit if transmit is not None else echo + 2 * 2**32)
    return bytes(packet)


def test_ntp_timestamps_round_trip() -> None:
    moment = from_ntp_seconds(to_ntp_seconds(1000.0))
    assert abs(moment - 1000.0) < 0.000001
    assert to_ntp_seconds(0) == int(NTP_EPOCH_DELTA * 2**32)


def test_a_request_is_a_48_byte_client_packet() -> None:
    payload, transmit = build_request(1000.0)
    assert len(payload) == 48
    assert payload[0] == CLIENT_MODE
    assert struct.unpack_from("!Q", payload, 40)[0] == transmit


def test_offset_and_delay_follow_the_ntp_formula() -> None:
    transmit = to_ntp_seconds(1000.0)
    lookup = parse_reply(make_reply(transmit), transmit, 1004.0)
    assert lookup.offset_ms == pytest.approx(-500.0, abs=0.01)
    assert lookup.delay_ms == pytest.approx(3000.0, abs=0.01)
    assert lookup.stratum == 2
    assert lookup.reference == "GPS"
    assert lookup.server_time is not None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mode": 3},
        {"version": 2},
        {"leap": 3},
        {"stratum": 16},
        {"stratum": 0},
    ],
)
def test_unusable_replies_are_refused(kwargs: dict[str, int]) -> None:
    echo = to_ntp_seconds(1000.0)
    with pytest.raises(SntpResponseError):
        parse_reply(make_reply(echo, **kwargs), echo, 1001.0)


def test_a_reply_that_does_not_echo_the_request_is_refused() -> None:
    echo = to_ntp_seconds(1000.0)
    with pytest.raises(SntpResponseError, match="echo"):
        parse_reply(make_reply(echo + 1), echo, 1001.0)


def test_invalid_timestamps_are_refused() -> None:
    echo = to_ntp_seconds(1000.0)
    with pytest.raises(SntpResponseError, match="timestamps"):
        parse_reply(make_reply(echo, receive=0, transmit=echo + 2**32), echo, 1001.0)


class FakeTime:
    def __init__(self, wall: list[float], monotonic: list[float]) -> None:
        self.wall = iter(wall)
        self.ticks = iter(monotonic)

    def time(self) -> float:
        return next(self.wall)

    def monotonic(self) -> float:
        return next(self.ticks)


def test_query_sntp_returns_offset_and_delay_from_a_mocked_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    echo = to_ntp_seconds(1000.0)
    reply = make_reply(echo)
    monkeypatch.setattr(sntp, "time", FakeTime([1000.0, 1004.0], [10.0, 10.1]))

    def fake_udp(*args: object, **kwargs: object) -> TextResponse:
        assert args[1] == 123
        assert kwargs["max_bytes"] == sntp.MAX_REPLY_BYTES
        return TextResponse(source="udp", endpoint="10.0.0.1", body=reply)

    monkeypatch.setattr(sntp, "udp_query", fake_udp)

    lookup = query_sntp("10.0.0.1")

    assert lookup.error is None
    assert lookup.offset_ms == pytest.approx(-500.0, abs=0.01)
    assert lookup.delay_ms == pytest.approx(3000.0, abs=0.01)
    assert lookup.duration_ms == 100.0


def test_query_sntp_reports_a_server_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise LookupTransportError("No reply before the timeout")

    monkeypatch.setattr(sntp, "udp_query", fail)
    lookup = query_sntp("10.0.0.1")
    assert lookup.error == "No reply before the timeout"
    assert lookup.offset_ms is None


@pytest.mark.parametrize("server", ["", "bad server", "a" * 254])
def test_an_invalid_server_is_refused(server: str) -> None:
    with pytest.raises(ValueError, match="valid time server"):
        query_sntp(server)


def test_the_client_never_sets_the_system_clock() -> None:
    source = Path(str(sntp.__file__)).read_text(encoding="utf-8")
    for forbidden in ("SetSystemTime", "settimeofday", "adjtime", "clock_settime"):
        assert forbidden not in source


def test_ntp_pool_organizations_include_pool_ntp_org_and_query_all_servers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    orgs = sntp.list_ntp_pool_organizations()
    org_ids = {org["id"] for org in orgs}
    assert "pool.ntp.org" in org_ids
    assert "google" in org_ids
    assert "cloudflare" in org_ids

    queried: list[str] = []

    def fake_single(server: str, *, timeout: float = 3.0) -> sntp.SntpLookup:
        queried.append(server)
        return sntp.SntpLookup(
            server=server,
            endpoint_ip="203.0.113.10",
            stratum=2,
            reference="GPS",
            offset_ms=-2.5,
            delay_ms=14.2,
            server_time="2026-12-19T10:00:00+00:00",
            local_start_time="2026-12-19T09:59:59.990000+00:00",
            local_end_time="2026-12-19T10:00:00.005000+00:00",
            duration_ms=15.0,
        )

    monkeypatch.setattr(sntp, "query_sntp", fake_single)
    results = sntp.query_sntp_pool("pool.ntp.org")
    assert len(results) == 4
    assert set(queried) == {
        "0.pool.ntp.org",
        "1.pool.ntp.org",
        "2.pool.ntp.org",
        "3.pool.ntp.org",
    }
    row = results[0].as_row()
    assert row["endpoint_ip"] == "203.0.113.10"
    assert row["network_time"] == "2026-12-19T10:00:00+00:00"
    assert row["local_start_time"] is not None
    assert row["local_end_time"] is not None
    assert row["delay_ms"] == 14.2
    assert row["offset_ms"] == -2.5
