"""One-shot SNTPv4 client (RFC 4330/5905) for the time-check tool.

It sends a single 48-byte UDP request and reports clock offset and round-trip delay. It is strictly
read-only: no system clock-setting API is ever called. Blocking socket work goes through the bounded
UDP client in `network/lookup/client.py`; `aquery_sntp` runs it in a worker thread.
"""

from __future__ import annotations

import asyncio
import struct
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from app.network.lookup.client import udp_query
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import InvalidLookupInputError

NTP_PORT = 123
NTP_EPOCH_DELTA = 2208988800.0
TWO_32 = 4294967296.0
CLIENT_MODE = 0x23  # LI=0, VN=4, mode=3 (client)
REPLY_LENGTH = 48
MAX_REPLY_BYTES = 64
MIN_STRATUM = 1
MAX_STRATUM = 15


class SntpResponseError(Exception):
    """A reply that is not a usable answer to our request."""


@dataclass(frozen=True, slots=True)
class SntpLookup:
    server: str
    stratum: int | None = None
    reference: str | None = None
    offset_ms: float | None = None
    delay_ms: float | None = None
    jitter_ms: float | None = None
    server_time: str | None = None
    duration_ms: float = 0.0
    error: str | None = None


def to_ntp_seconds(unix_seconds: float) -> int:
    """Convert Unix time to the 64-bit NTP fixed-point timestamp."""
    return int((unix_seconds + NTP_EPOCH_DELTA) * TWO_32) & 0xFFFFFFFFFFFFFFFF


def from_ntp_seconds(value: int) -> float:
    """Convert an NTP timestamp back to Unix seconds."""
    return value / TWO_32 - NTP_EPOCH_DELTA


def build_request(when: float) -> tuple[bytes, int]:
    """Build a client request with the departure time in its transmit field."""
    transmit = to_ntp_seconds(when)
    packet = bytearray(REPLY_LENGTH)
    packet[0] = CLIENT_MODE
    packet[1] = 0  # stratum (client)
    packet[2] = 4  # poll interval
    packet[3] = 0  # precision
    struct.pack_into("!Q", packet, 40, transmit)
    return bytes(packet), transmit


def parse_reply(data: bytes, expected_transmit: int, arrived: float) -> SntpLookup:
    """Validate a reply and compute offset/delay from the four NTP timestamps."""
    if len(data) != REPLY_LENGTH:
        raise SntpResponseError("the time server sent a short reply")
    first = data[0]
    mode = first & 0x07
    version = (first >> 3) & 0x07
    leap = (first >> 6) & 0x03
    if mode != 4:
        raise SntpResponseError("the reply was not from a time server")
    if version not in {3, 4}:
        raise SntpResponseError("the reply used an unsupported NTP version")
    if leap == 3:
        raise SntpResponseError("the time server is not synchronised")
    stratum = data[1]
    if not MIN_STRATUM <= stratum <= MAX_STRATUM:
        raise SntpResponseError("the time server reported an unusable stratum")

    originate, receive, transmit = struct.unpack_from("!QQQ", data, 24)
    if originate != expected_transmit:
        raise SntpResponseError("the reply did not echo our request")
    if receive == 0 or transmit == 0 or transmit < receive:
        raise SntpResponseError("the time server sent invalid timestamps")

    t0 = from_ntp_seconds(originate)
    t1 = from_ntp_seconds(receive)
    t2 = from_ntp_seconds(transmit)
    t3 = arrived
    offset = ((t1 - t0) + (t2 - t3)) / 2
    delay = (t3 - t0) - (t2 - t1)

    reference_bytes = data[12:16]
    reference = (
        reference_bytes.decode("ascii", "replace").strip("\x00")
        if reference_bytes.isascii()
        else reference_bytes.hex()
    )
    return SntpLookup(
        server="",
        stratum=stratum,
        reference=reference or None,
        offset_ms=round(offset * 1000, 3),
        delay_ms=round(max(delay, 0) * 1000, 3),
        jitter_ms=None,
        server_time=datetime.fromtimestamp(t2, UTC).isoformat(),
    )


def query_sntp(server: str, *, timeout: float = 3.0) -> SntpLookup:
    """Ask one time server for its clock. Blocking; use `aquery_sntp` from async code."""
    candidate = server.strip()
    if not candidate or len(candidate) > 253 or any(character.isspace() for character in candidate):
        raise InvalidLookupInputError("Enter a valid time server")

    departed = time.time()
    payload, transmit = build_request(departed)
    started = time.monotonic()

    def matches(data: bytes) -> bool:
        return len(data) == REPLY_LENGTH and (data[0] & 0x07) == 4

    try:
        reply = udp_query(
            candidate,
            NTP_PORT,
            payload,
            timeout=timeout,
            max_bytes=MAX_REPLY_BYTES,
            matcher=matches,
        )
        arrived = time.time()
        lookup = parse_reply(reply.body, transmit, arrived)
    except SntpResponseError as error:
        return SntpLookup(server=candidate, duration_ms=_elapsed(started), error=str(error))
    except (LookupTransportError, LookupResponseError) as error:
        return SntpLookup(server=candidate, duration_ms=_elapsed(started), error=str(error))

    return SntpLookup(
        server=candidate,
        stratum=lookup.stratum,
        reference=lookup.reference,
        offset_ms=lookup.offset_ms,
        delay_ms=lookup.delay_ms,
        jitter_ms=None,
        server_time=lookup.server_time,
        duration_ms=_elapsed(started),
    )


def _elapsed(started: float) -> float:
    return round((time.monotonic() - started) * 1000, 2)


async def aquery_sntp(server: str, *, timeout_s: float = 3.0) -> SntpLookup:
    """Threaded wrapper for `query_sntp`."""
    return await asyncio.to_thread(query_sntp, server, timeout=timeout_s)


__all__ = [
    "NTP_PORT",
    "REPLY_LENGTH",
    "SntpLookup",
    "SntpResponseError",
    "aquery_sntp",
    "build_request",
    "from_ntp_seconds",
    "parse_reply",
    "query_sntp",
    "to_ntp_seconds",
]
