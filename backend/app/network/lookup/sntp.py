"""One-shot SNTPv4 client (RFC 4330/5905) for the time-check tool.

It sends a single 48-byte UDP request and reports clock offset, round-trip delay, endpoint IP,
network time, and local start/end timestamps. It is strictly read-only: no system clock-setting
API is ever called. Blocking socket work goes through the bounded UDP client in
`network/lookup/client.py`; `aquery_sntp` runs it in a worker thread.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import struct
import time
from concurrent.futures import ThreadPoolExecutor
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


@dataclass(frozen=True, slots=True)
class NtpPoolOrganization:
    id: str
    label: str
    description: str
    servers: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "servers": list(self.servers),
        }


NTP_POOL_ORGANIZATIONS: tuple[NtpPoolOrganization, ...] = (
    NtpPoolOrganization(
        id="pool.ntp.org",
        label="pool.ntp.org",
        description="NTP Pool Project global cluster",
        servers=("0.pool.ntp.org", "1.pool.ntp.org", "2.pool.ntp.org", "3.pool.ntp.org"),
    ),
    NtpPoolOrganization(
        id="google",
        label="Google Public NTP",
        description="Google smear-aware public time servers",
        servers=("time1.google.com", "time2.google.com", "time3.google.com", "time4.google.com"),
    ),
    NtpPoolOrganization(
        id="cloudflare",
        label="Cloudflare Time",
        description="Cloudflare anycast NTP service",
        servers=("time.cloudflare.com",),
    ),
    NtpPoolOrganization(
        id="apple",
        label="Apple NTP",
        description="Apple regional time servers",
        servers=("time.apple.com", "time.euro.apple.com", "time.asia.apple.com"),
    ),
    NtpPoolOrganization(
        id="microsoft",
        label="Microsoft Windows Time",
        description="Microsoft public NTP endpoint",
        servers=("time.windows.com",),
    ),
    NtpPoolOrganization(
        id="nist",
        label="NIST Internet Time",
        description="US National Institute of Standards and Technology",
        servers=(
            "time-a-g.nist.gov",
            "time-b-g.nist.gov",
            "time-c-g.nist.gov",
            "time-a-b.nist.gov",
        ),
    ),
    NtpPoolOrganization(
        id="meta",
        label="Meta / Facebook Time",
        description="Meta public NTP servers",
        servers=(
            "time1.facebook.com",
            "time2.facebook.com",
            "time3.facebook.com",
            "time4.facebook.com",
        ),
    ),
    NtpPoolOrganization(
        id="ubuntu",
        label="Ubuntu NTP Pool",
        description="Ubuntu vendor pool.ntp.org cluster",
        servers=(
            "0.ubuntu.pool.ntp.org",
            "1.ubuntu.pool.ntp.org",
            "2.ubuntu.pool.ntp.org",
            "3.ubuntu.pool.ntp.org",
        ),
    ),
    NtpPoolOrganization(
        id="debian",
        label="Debian NTP Pool",
        description="Debian vendor pool.ntp.org cluster",
        servers=(
            "0.debian.pool.ntp.org",
            "1.debian.pool.ntp.org",
            "2.debian.pool.ntp.org",
            "3.debian.pool.ntp.org",
        ),
    ),
    NtpPoolOrganization(
        id="aws",
        label="Amazon Time Sync",
        description="AWS public NTP endpoint",
        servers=("time.aws.com",),
    ),
)

NTP_POOL_BY_ID: dict[str, NtpPoolOrganization] = {org.id: org for org in NTP_POOL_ORGANIZATIONS}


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
    endpoint_ip: str | None = None
    local_start_time: str | None = None
    local_end_time: str | None = None

    def as_row(self) -> dict[str, object]:
        return {
            "server": self.server,
            "endpoint_ip": self.endpoint_ip,
            "network_time": self.server_time,
            "local_start_time": self.local_start_time,
            "local_end_time": self.local_end_time,
            "delay_ms": self.delay_ms,
            "offset_ms": self.offset_ms,
            "stratum": self.stratum,
            "reference": self.reference,
            "duration_ms": self.duration_ms,
            "error": self.error,
        }


def list_ntp_pool_organizations() -> list[dict[str, object]]:
    """Return serialisable metadata for the curated NTP pool dropdown."""
    return [org.as_dict() for org in NTP_POOL_ORGANIZATIONS]


def validate_ntp_organization(org_id: str) -> NtpPoolOrganization:
    """Resolve a curated NTP pool organisation id, raising on unknown values."""
    normalised = org_id.strip().lower()
    org = NTP_POOL_BY_ID.get(normalised)
    if org is None:
        choices = ", ".join(org.id for org in NTP_POOL_ORGANIZATIONS)
        raise InvalidLookupInputError(f"Choose one of the NTP organizations: {choices}")
    return org


def to_ntp_seconds(unix_seconds: float) -> int:
    """Convert Unix time to the 64-bit NTP fixed-point timestamp."""
    return int((unix_seconds + NTP_EPOCH_DELTA) * TWO_32) & 0xFFFFFFFFFFFFFFFF


def from_ntp_seconds(value: int) -> float:
    """Convert an NTP timestamp back to Unix seconds."""
    return value / TWO_32 - NTP_EPOCH_DELTA


def _iso_utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat()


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
        server_time=_iso_utc(t2),
        local_start_time=_iso_utc(t0),
        local_end_time=_iso_utc(t3),
    )


def _resolve_endpoint_ip(host: str) -> str:
    """Return an IP literal unchanged, or resolve a hostname to its first UDP address."""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, NTP_PORT, type=socket.SOCK_DGRAM)
    except OSError as error:
        raise LookupTransportError("Server name did not resolve") from error
    if not infos:
        raise LookupTransportError("Server name did not resolve")
    return str(infos[0][4][0])


def query_sntp(server: str, *, timeout: float = 3.0) -> SntpLookup:
    """Ask one time server for its clock. Blocking; use `aquery_sntp` from async code."""
    candidate = server.strip()
    if not candidate or len(candidate) > 253 or any(character.isspace() for character in candidate):
        raise InvalidLookupInputError("Enter a valid time server")

    started = time.monotonic()
    endpoint_ip: str | None = None
    try:
        endpoint_ip = _resolve_endpoint_ip(candidate)
    except LookupTransportError as error:
        return SntpLookup(
            server=candidate,
            endpoint_ip=None,
            duration_ms=_elapsed(started),
            error=str(error),
        )

    departed = time.time()
    payload, transmit = build_request(departed)
    local_start = _iso_utc(departed)

    def matches(data: bytes) -> bool:
        return len(data) == REPLY_LENGTH and (data[0] & 0x07) == 4

    try:
        reply = udp_query(
            endpoint_ip,
            NTP_PORT,
            payload,
            timeout=timeout,
            max_bytes=MAX_REPLY_BYTES,
            matcher=matches,
        )
        arrived = time.time()
        local_end = _iso_utc(arrived)
        lookup = parse_reply(reply.body, transmit, arrived)
    except SntpResponseError as error:
        return SntpLookup(
            server=candidate,
            endpoint_ip=endpoint_ip,
            local_start_time=local_start,
            local_end_time=_iso_utc(time.time()),
            duration_ms=_elapsed(started),
            error=str(error),
        )
    except (LookupTransportError, LookupResponseError) as error:
        return SntpLookup(
            server=candidate,
            endpoint_ip=endpoint_ip,
            local_start_time=local_start,
            local_end_time=_iso_utc(time.time()),
            duration_ms=_elapsed(started),
            error=str(error),
        )

    return SntpLookup(
        server=candidate,
        stratum=lookup.stratum,
        reference=lookup.reference,
        offset_ms=lookup.offset_ms,
        delay_ms=lookup.delay_ms,
        jitter_ms=None,
        server_time=lookup.server_time,
        duration_ms=_elapsed(started),
        endpoint_ip=endpoint_ip,
        local_start_time=local_start,
        local_end_time=local_end,
    )


def query_sntp_pool(org_id: str, *, timeout: float = 3.0) -> list[SntpLookup]:
    """Query every server in one curated NTP pool organization in parallel."""
    org = validate_ntp_organization(org_id)
    workers = min(len(org.servers), 4)
    if workers <= 1:
        return [query_sntp(srv, timeout=timeout) for srv in org.servers]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda srv: query_sntp(srv, timeout=timeout), org.servers))


def _elapsed(started: float) -> float:
    return round((time.monotonic() - started) * 1000, 2)


async def aquery_sntp(server: str, *, timeout_s: float = 3.0) -> SntpLookup:
    """Threaded wrapper for `query_sntp`."""
    return await asyncio.to_thread(query_sntp, server, timeout=timeout_s)


__all__ = [
    "NTP_POOL_BY_ID",
    "NTP_POOL_ORGANIZATIONS",
    "NTP_PORT",
    "REPLY_LENGTH",
    "NtpPoolOrganization",
    "SntpLookup",
    "SntpResponseError",
    "aquery_sntp",
    "build_request",
    "from_ntp_seconds",
    "list_ntp_pool_organizations",
    "parse_reply",
    "query_sntp",
    "query_sntp_pool",
    "to_ntp_seconds",
    "validate_ntp_organization",
]
