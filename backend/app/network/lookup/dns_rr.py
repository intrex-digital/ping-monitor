"""Minimal DNS resource-record client for the MX lookup tool.

The system resolver helper only returns A records, and running `nslookup.exe` would break the
no-shell rule. This module builds a DNS query itself, validates the reply's ID and question,
follows name compression safely, and falls back to TCP when a UDP reply is truncated. All socket
work is bounded;
`aquery_mx` runs it in a worker thread.
"""

from __future__ import annotations

import asyncio
import ipaddress
import random
import socket
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.network.lookup.client import udp_query
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import InvalidLookupInputError, validate_domain

DNS_PORT = 53
QTYPE_MX = 15
QCLASS_IN = 1
MAX_RECORDS = 20
MAX_QUESTIONS = 10
MAX_UDP_REPLY = 4096
MAX_TCP_REPLY = 65535
MAX_NAME_LENGTH = 253
MAX_COMPRESSION_JUMPS = 16
RD = 0x0100
TC = 0x0200
RCODE_TEXT = {
    1: "the resolver refused the query",
    2: "the resolver failed",
    3: "the domain does not exist",
    4: "the resolver does not support this query",
    5: "the resolver refused to answer",
}


class DnsResponseError(Exception):
    """A DNS reply that cannot be trusted or parsed."""


@dataclass(frozen=True, slots=True)
class MxRecord:
    preference: int
    exchange: str
    ttl: int


@dataclass(frozen=True, slots=True)
class MxLookup:
    query: str
    resolver: str
    records: tuple[MxRecord, ...]
    duration_ms: float = 0.0
    error: str | None = None


def encode_name(name: str) -> bytes:
    """Encode a validated domain as DNS wire-format labels."""
    wire = bytearray()
    for label in name.rstrip(".").split("."):
        encoded = label.encode("idna")
        if not 1 <= len(encoded) <= 63:
            raise InvalidLookupInputError("Enter a valid domain name")
        wire.append(len(encoded))
        wire.extend(encoded)
    wire.append(0)
    return bytes(wire)


def parse_name(data: bytes, offset: int) -> tuple[str, int]:
    """Return a name and the offset just after it, following compression pointers safely."""
    labels: list[str] = []
    position = offset
    end: int | None = None
    jumps = 0
    while True:
        if position >= len(data):
            raise DnsResponseError("DNS reply ended inside a name")
        length = data[position]
        if length & 0xC0 == 0xC0:
            if position + 1 >= len(data):
                raise DnsResponseError("DNS reply has a broken compression pointer")
            pointer = ((length & 0x3F) << 8) | data[position + 1]
            if pointer >= len(data) or jumps >= MAX_COMPRESSION_JUMPS:
                raise DnsResponseError("DNS reply has a looping compression pointer")
            if end is None:
                end = position + 2
            position = pointer
            jumps += 1
            continue
        position += 1
        if length == 0:
            if end is None:
                end = position
            break
        if length > 63 or position + length > len(data):
            raise DnsResponseError("DNS reply has an invalid label")
        labels.append(data[position : position + length].decode("ascii", "replace"))
        position += length
    name = ".".join(labels)
    if len(name) > MAX_NAME_LENGTH:
        raise DnsResponseError("DNS reply has an over-long name")
    return name, end


def build_query(domain: str, query_id: int) -> bytes:
    """Build a standard-recursion MX query for one domain."""
    header = struct.pack("!HHHHHH", query_id, RD, 1, 0, 0, 0)
    question = struct.pack("!HH", QTYPE_MX, QCLASS_IN)
    return header + encode_name(domain) + question


def parse_mx_response(
    data: bytes, query_id: int, domain: str
) -> tuple[tuple[MxRecord, ...], str | None, bool]:
    """Validate a reply and extract at most `MAX_RECORDS` MX records.

    Returns `(records, error, truncated)`. An error is a readable reason, never a raw packet.
    """
    if len(data) < 12:
        raise DnsResponseError("DNS reply is too short")
    reply_id, flags, questions, answers, _authority, _extra = struct.unpack_from("!HHHHHH", data)
    if reply_id != query_id:
        raise DnsResponseError("DNS reply had a different ID")
    if not flags & 0x8000:
        raise DnsResponseError("DNS reply was not a response")
    truncated = bool(flags & TC)
    rcode = flags & 0x000F
    if questions > MAX_QUESTIONS:
        raise DnsResponseError("DNS reply has too many questions")

    position = 12
    for _ in range(questions):
        name, position = parse_name(data, position)
        if position + 4 > len(data):
            raise DnsResponseError("DNS reply ended inside a question")
        qtype, qclass = struct.unpack_from("!HH", data, position)
        position += 4
        if questions == 1 and (
            name.lower() != domain.lower() or qtype != QTYPE_MX or qclass != QCLASS_IN
        ):
            raise DnsResponseError("DNS reply answered a different question")

    if rcode:
        return (), RCODE_TEXT.get(rcode, "the resolver returned an error"), truncated

    records: list[MxRecord] = []
    for _ in range(min(answers, MAX_RECORDS)):
        if position >= len(data):
            raise DnsResponseError("DNS reply ended inside the answer section")
        _name, position = parse_name(data, position)
        if position + 10 > len(data):
            raise DnsResponseError("DNS reply ended inside a record header")
        record_type, record_class, ttl, rdlength = struct.unpack_from("!HHIH", data, position)
        position += 10
        if position + rdlength > len(data):
            raise DnsResponseError("DNS reply ended inside a record")
        rdata = data[position : position + rdlength]
        position += rdlength
        if record_type != QTYPE_MX or record_class != QCLASS_IN or len(rdata) < 3:
            continue
        preference = struct.unpack_from("!H", rdata)[0]
        exchange, _end = parse_name(rdata, 2)
        if exchange:
            records.append(MxRecord(preference, exchange.rstrip("."), ttl))
    return tuple(records), None, truncated


def _resolver_from_key(root: Any, subkey_name: str) -> str | None:
    import winreg

    try:
        subkey = winreg.OpenKey(root, subkey_name)
    except OSError:
        return None
    raw = ""
    try:
        for value in ("NameServer", "DhcpNameServer"):
            try:
                raw, _kind = winreg.QueryValueEx(subkey, value)
                break
            except OSError:
                continue
    finally:
        winreg.CloseKey(subkey)
    for candidate in raw.replace(",", " ").split():
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if address.version == 4:
            return str(address)
    return None


def default_resolver() -> str:
    """Find a resolver from Windows configuration, with a resolv.conf fallback."""
    if sys.platform == "win32":
        import winreg

        try:
            root = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces",
            )
        except OSError:
            root = None
        if root is not None:
            try:
                index = 0
                while True:
                    try:
                        subkey_name = winreg.EnumKey(root, index)
                    except OSError:
                        break
                    index += 1
                    found = _resolver_from_key(root, subkey_name)
                    if found is not None:
                        return found
            finally:
                winreg.CloseKey(root)

    try:
        with Path("/etc/resolv.conf").open(encoding="utf-8") as config:
            for line in config:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "nameserver":
                    address = ipaddress.ip_address(parts[1])
                    if address.version == 4:
                        return str(address)
    except (OSError, ValueError):
        pass
    raise LookupTransportError("no DNS resolver is configured; set PINGMONITOR_DNS_RESOLVER")


def _recv_exact(sock: socket.socket, length: int) -> bytes:
    chunks: list[bytes] = []
    received = 0
    try:
        while received < length:
            chunk = sock.recv(length - received)
            if not chunk:
                break
            chunks.append(chunk)
            received += len(chunk)
    except OSError as error:
        raise LookupTransportError("DNS server did not reply") from error
    body = b"".join(chunks)
    if len(body) != length:
        raise LookupTransportError("DNS server closed the connection early")
    return body


def _tcp_query(server: str, payload: bytes, timeout: float) -> bytes:
    """Repeat a query over TCP after a truncated UDP reply."""
    try:
        with socket.create_connection((server, DNS_PORT), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(len(payload).to_bytes(2, "big") + payload)
            length = int.from_bytes(_recv_exact(sock, 2), "big")
            if length > MAX_TCP_REPLY:
                raise LookupResponseError("DNS reply is too large")
            return _recv_exact(sock, length)
    except LookupTransportError:
        raise
    except OSError as error:
        raise LookupTransportError("DNS server refused a TCP connection") from error


def query_mx(domain: str, resolver: str | None = None, *, timeout: float = 3.0) -> MxLookup:
    """Query one MX record set. Blocking; call through `aquery_mx` from async code."""
    target = validate_domain(domain)
    server = resolver.strip() if resolver and resolver.strip() else default_resolver()
    started = time.monotonic()
    query_id = random.randrange(0, 65536)
    payload = build_query(target, query_id)

    def matches(data: bytes) -> bool:
        return len(data) >= 2 and int.from_bytes(data[:2], "big") == query_id

    records: tuple[MxRecord, ...] = ()
    error_text: str | None = None
    try:
        reply = udp_query(
            server,
            DNS_PORT,
            payload,
            timeout=timeout,
            max_bytes=MAX_UDP_REPLY,
            matcher=matches,
        )
        body = reply.body
        records, error, truncated = parse_mx_response(body, query_id, target)
        if truncated:
            body = _tcp_query(server, payload, timeout)
            records, error, _truncated = parse_mx_response(body, query_id, target)
    except DnsResponseError as parse_error:
        records, error_text = (), f"the DNS reply was unusable: {parse_error}"
    except (LookupTransportError, LookupResponseError) as transport_error:
        records, error_text = (), str(transport_error)
    else:
        error_text = error

    return MxLookup(
        query=target,
        resolver=server,
        records=records,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=error_text,
    )


async def aquery_mx(
    domain: str, resolver: str | None = None, *, timeout_s: float = 3.0
) -> MxLookup:
    """Threaded wrapper for `query_mx`."""
    return await asyncio.to_thread(query_mx, domain, resolver, timeout=timeout_s)


__all__ = [
    "DNS_PORT",
    "MAX_RECORDS",
    "DnsResponseError",
    "MxLookup",
    "MxRecord",
    "aquery_mx",
    "build_query",
    "default_resolver",
    "encode_name",
    "parse_mx_response",
    "parse_name",
    "query_mx",
]
