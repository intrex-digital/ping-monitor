"""Minimal DNS resource-record client for the MX and DNS lookup tools.

The system resolver helper only returns A records, and running `nslookup.exe` would break the
no-shell rule. This module builds a DNS query itself, validates the reply's ID and question,
follows name compression safely, supports secondary resolver fallback, and falls back to TCP when
a UDP reply is truncated. All socket work is bounded; `aquery_mx` and `aquery_dns` run it in worker
threads.
"""

from __future__ import annotations

import asyncio
import ipaddress
import random
import socket
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.network.lookup.client import udp_query
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import InvalidLookupInputError, validate_domain

DNS_PORT = 53
QTYPE_A = 1
QTYPE_NS = 2
QTYPE_CNAME = 5
QTYPE_SOA = 6
QTYPE_PTR = 12
QTYPE_MX = 15
QTYPE_TXT = 16
QTYPE_AAAA = 28
QTYPE_SRV = 33
QTYPE_CAA = 257
QCLASS_IN = 1

QTYPE_BY_NAME: dict[str, int] = {
    "A": QTYPE_A,
    "AAAA": QTYPE_AAAA,
    "MX": QTYPE_MX,
    "NS": QTYPE_NS,
    "TXT": QTYPE_TXT,
    "CNAME": QTYPE_CNAME,
    "SOA": QTYPE_SOA,
    "PTR": QTYPE_PTR,
    "SRV": QTYPE_SRV,
    "CAA": QTYPE_CAA,
}
QNAME_BY_TYPE: dict[int, str] = {code: name for name, code in QTYPE_BY_NAME.items()}
DNS_RECORD_TYPES: tuple[str, ...] = (
    "ALL",
    "A",
    "AAAA",
    "MX",
    "NS",
    "TXT",
    "CNAME",
    "SOA",
    "PTR",
    "SRV",
    "CAA",
)
ALL_QUERY_TYPES: tuple[str, ...] = ("A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA")

MAX_RECORDS = 20
MAX_ALL_RECORDS = 100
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
    fallback_used: bool = False
    resolvers_tried: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DnsRecord:
    record_type: str
    name: str
    value: str
    ttl: int


@dataclass(frozen=True, slots=True)
class DnsLookup:
    query: str
    record_type: str
    resolver: str
    records: tuple[DnsRecord, ...]
    duration_ms: float = 0.0
    error: str | None = None
    fallback_used: bool = False
    resolvers_tried: tuple[str, ...] = ()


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
    visited: set[int] = set()
    while True:
        if position >= len(data):
            raise DnsResponseError("DNS reply ended inside a name")
        length = data[position]
        if length & 0xC0 == 0xC0:
            if position + 1 >= len(data):
                raise DnsResponseError("DNS reply has a broken compression pointer")
            pointer = ((length & 0x3F) << 8) | data[position + 1]
            if (
                pointer >= len(data)
                or pointer in visited
                or pointer == position
                or jumps >= MAX_COMPRESSION_JUMPS
            ):
                raise DnsResponseError("DNS reply has a looping compression pointer")
            visited.add(position)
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


def build_dns_query(domain: str, qtype: int, query_id: int) -> bytes:
    """Build a standard-recursion DNS query for one domain and record type."""
    header = struct.pack("!HHHHHH", query_id, RD, 1, 0, 0, 0)
    question = struct.pack("!HH", qtype, QCLASS_IN)
    return header + encode_name(domain) + question


def build_query(domain: str, query_id: int) -> bytes:
    """Build a standard-recursion MX query for one domain."""
    return build_dns_query(domain, QTYPE_MX, query_id)


def _format_txt_rdata(rdata: bytes) -> str:
    parts: list[str] = []
    pos = 0
    while pos < len(rdata):
        length = rdata[pos]
        pos += 1
        if pos + length > len(rdata):
            break
        parts.append(rdata[pos : pos + length].decode("utf-8", "replace"))
        pos += length
    return "".join(parts)


def _decode_rdata(data: bytes, rdata_offset: int, rdlength: int, record_type: int) -> str | None:
    """Decode one resource record's RDATA using the full DNS packet offset for compression."""
    rdata = data[rdata_offset : rdata_offset + rdlength]
    if record_type == QTYPE_A and rdlength == 4:
        return str(ipaddress.IPv4Address(rdata))
    if record_type == QTYPE_AAAA and rdlength == 16:
        return str(ipaddress.IPv6Address(rdata))
    if record_type in (QTYPE_NS, QTYPE_CNAME, QTYPE_PTR):
        name, _end = parse_name(data, rdata_offset)
        return name.rstrip(".") or None
    if record_type == QTYPE_MX and rdlength >= 3:
        preference = struct.unpack_from("!H", data, rdata_offset)[0]
        exchange, _end = parse_name(data, rdata_offset + 2)
        return f"{preference} {exchange.rstrip('.')}" if exchange else None
    if record_type == QTYPE_TXT:
        text = _format_txt_rdata(rdata)
        return text if text != "" else None
    if record_type == QTYPE_SOA and rdlength >= 22:
        mname, pos = parse_name(data, rdata_offset)
        rname, pos = parse_name(data, pos)
        if pos + 20 > rdata_offset + rdlength:
            return None
        serial, refresh, retry, expire, minimum = struct.unpack_from("!IIIII", data, pos)
        return (
            f"{mname.rstrip('.')} {rname.rstrip('.')} {serial} {refresh} {retry} {expire} {minimum}"
        )
    if record_type == QTYPE_SRV and rdlength >= 7:
        priority, weight, port = struct.unpack_from("!HHH", data, rdata_offset)
        target, _end = parse_name(data, rdata_offset + 6)
        return f"{priority} {weight} {port} {target.rstrip('.')}" if target else None
    if record_type == QTYPE_CAA and rdlength >= 3:
        flags = rdata[0]
        tag_len = rdata[1]
        if 2 + tag_len > rdlength:
            return None
        tag = rdata[2 : 2 + tag_len].decode("ascii", "replace")
        val = rdata[2 + tag_len :].decode("utf-8", "replace")
        return f'{flags} {tag} "{val}"'
    return None


def _parse_header_and_question(
    data: bytes, query_id: int, domain: str, expected_qtype: int
) -> tuple[int, int, int, bool]:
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
            name.lower().rstrip(".") != domain.lower().rstrip(".")
            or qtype != expected_qtype
            or qclass != QCLASS_IN
        ):
            raise DnsResponseError("DNS reply answered a different question")

    return position, answers, rcode, truncated


def parse_mx_response(
    data: bytes, query_id: int, domain: str
) -> tuple[tuple[MxRecord, ...], str | None, bool]:
    """Validate a reply and extract at most `MAX_RECORDS` MX records.

    Returns `(records, error, truncated)`. An error is a readable reason, never a raw packet.
    """
    position, answers, rcode, truncated = _parse_header_and_question(
        data, query_id, domain, QTYPE_MX
    )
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
        rdata_offset = position
        if rdata_offset + rdlength > len(data):
            raise DnsResponseError("DNS reply ended inside a record")
        position += rdlength
        if record_type != QTYPE_MX or record_class != QCLASS_IN or rdlength < 3:
            continue
        preference = struct.unpack_from("!H", data, rdata_offset)[0]
        # Pass the full packet buffer so compression pointers inside RDATA resolve properly.
        exchange, _end = parse_name(data, rdata_offset + 2)
        if exchange:
            records.append(MxRecord(preference, exchange.rstrip("."), ttl))
    return tuple(records), None, truncated


def parse_dns_response(
    data: bytes, query_id: int, domain: str, qtype: int
) -> tuple[tuple[DnsRecord, ...], str | None, bool]:
    """Validate a DNS reply and extract up to `MAX_RECORDS` decoded resource records."""
    position, answers, rcode, truncated = _parse_header_and_question(data, query_id, domain, qtype)
    if rcode:
        return (), RCODE_TEXT.get(rcode, "the resolver returned an error"), truncated

    records: list[DnsRecord] = []
    for _ in range(min(answers, MAX_RECORDS)):
        if position >= len(data):
            raise DnsResponseError("DNS reply ended inside the answer section")
        owner, position = parse_name(data, position)
        if position + 10 > len(data):
            raise DnsResponseError("DNS reply ended inside a record header")
        record_type, record_class, ttl, rdlength = struct.unpack_from("!HHIH", data, position)
        position += 10
        rdata_offset = position
        if rdata_offset + rdlength > len(data):
            raise DnsResponseError("DNS reply ended inside a record")
        position += rdlength
        if record_class != QCLASS_IN:
            continue
        # Include CNAME chains alongside the requested record type for clarity.
        if record_type != qtype and record_type != QTYPE_CNAME:
            continue
        value = _decode_rdata(data, rdata_offset, rdlength, record_type)
        if value is not None:
            records.append(
                DnsRecord(
                    record_type=QNAME_BY_TYPE.get(record_type, f"TYPE{record_type}"),
                    name=owner.rstrip(".") or domain,
                    value=value,
                    ttl=ttl,
                )
            )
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


def _resolve_server_list(
    resolver: str | None = None,
    fallback_resolver: str | None = None,
    resolvers: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Return a deduplicated ordered tuple of resolvers, falling back to the system default."""
    ordered: list[str] = []
    for candidate in (resolver, fallback_resolver, *resolvers):
        if candidate is None:
            continue
        cleaned = candidate.strip()
        if cleaned and cleaned not in ordered:
            ordered.append(cleaned)
    if not ordered:
        return (default_resolver(),)
    return tuple(ordered)


def _execute_wire_query(
    server: str,
    domain: str,
    qtype: int,
    *,
    timeout: float,
) -> tuple[bytes, int]:
    query_id = random.randrange(0, 65536)
    payload = build_dns_query(domain, qtype, query_id)

    def matches(data: bytes) -> bool:
        return len(data) >= 2 and int.from_bytes(data[:2], "big") == query_id

    reply = udp_query(
        server,
        DNS_PORT,
        payload,
        timeout=timeout,
        max_bytes=MAX_UDP_REPLY,
        matcher=matches,
    )
    body = reply.body
    # Check header TC bit before falling back to TCP.
    if len(body) >= 4 and (struct.unpack_from("!H", body, 2)[0] & TC):
        body = _tcp_query(server, payload, timeout)
    return body, query_id


def query_mx(
    domain: str,
    resolver: str | None = None,
    *,
    fallback_resolver: str | None = None,
    resolvers: tuple[str, ...] = (),
    timeout: float = 3.0,
) -> MxLookup:
    """Query one MX record set with optional fallback resolver. Blocking; use `aquery_mx`."""
    target = validate_domain(domain)
    servers = _resolve_server_list(resolver, fallback_resolver, resolvers)
    started = time.monotonic()

    tried: list[str] = []
    records: tuple[MxRecord, ...] = ()
    error_text: str | None = None
    answering_server = servers[0]

    for index, server in enumerate(servers):
        tried.append(server)
        answering_server = server
        query_id = random.randrange(0, 65536)
        payload = build_query(target, query_id)

        def matches(data: bytes, expected_id: int = query_id) -> bool:
            return len(data) >= 2 and int.from_bytes(data[:2], "big") == expected_id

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
            if index < len(servers) - 1:
                continue
        except (LookupTransportError, LookupResponseError) as transport_error:
            records, error_text = (), str(transport_error)
            if index < len(servers) - 1:
                continue
        else:
            error_text = error
            break

    return MxLookup(
        query=target,
        resolver=answering_server,
        records=records,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=error_text,
        fallback_used=len(tried) > 1 and error_text is None,
        resolvers_tried=tuple(tried),
    )


def _normalize_dns_query_target(target: str, record_type: str) -> str:
    candidate = target.strip()
    if record_type == "PTR":
        try:
            ip = ipaddress.ip_address(candidate)
            return ip.reverse_pointer
        except ValueError:
            pass
    return validate_domain(candidate)


def validate_dns_record_type(record_type: str) -> str:
    """Normalise and validate a DNS record type name."""
    normalised = record_type.strip().upper()
    if normalised not in DNS_RECORD_TYPES:
        raise InvalidLookupInputError(f"Choose one of: {', '.join(DNS_RECORD_TYPES)}")
    return normalised


def _query_single_dns_type(
    target: str,
    record_type: str,
    servers: tuple[str, ...],
    *,
    timeout: float,
) -> tuple[str, tuple[DnsRecord, ...], str | None, tuple[str, ...]]:
    qtype = QTYPE_BY_NAME[record_type]
    tried: list[str] = []
    answering = servers[0]
    error_text: str | None = None
    records: tuple[DnsRecord, ...] = ()

    for index, server in enumerate(servers):
        tried.append(server)
        answering = server
        try:
            body, query_id = _execute_wire_query(server, target, qtype, timeout=timeout)
            records, error, _truncated = parse_dns_response(body, query_id, target, qtype)
        except DnsResponseError as parse_error:
            records, error_text = (), f"the DNS reply was unusable: {parse_error}"
            if index < len(servers) - 1:
                continue
        except (LookupTransportError, LookupResponseError) as transport_error:
            records, error_text = (), str(transport_error)
            if index < len(servers) - 1:
                continue
        else:
            error_text = error
            if error in {
                "the resolver refused the query",
                "the resolver failed",
                "the resolver refused to answer",
            } and index < len(servers) - 1:
                continue
            break

    return answering, records, error_text, tuple(tried)


def query_dns(
    target: str,
    record_type: str = "A",
    resolver: str | None = None,
    *,
    fallback_resolver: str | None = None,
    resolvers: tuple[str, ...] = (),
    timeout: float = 3.0,
) -> DnsLookup:
    """Query DNS records (A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA, or ALL)."""
    rtype = validate_dns_record_type(record_type)
    query_name = _normalize_dns_query_target(target, rtype)
    servers = _resolve_server_list(resolver, fallback_resolver, resolvers)
    started = time.monotonic()

    if rtype != "ALL":
        answering, records, error_text, tried = _query_single_dns_type(
            query_name, rtype, servers, timeout=timeout
        )
        return DnsLookup(
            query=query_name,
            record_type=rtype,
            resolver=answering,
            records=records,
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            error=error_text,
            fallback_used=len(tried) > 1 and error_text is None,
            resolvers_tried=tried,
        )

    combined: list[DnsRecord] = []
    seen_records: set[tuple[str, str, str]] = set()
    all_tried: list[str] = []
    errors: list[str] = []
    answering = servers[0]
    fallback_used = False

    def _run_one(kind: str) -> tuple[str, tuple[DnsRecord, ...], str | None, tuple[str, ...]]:
        return _query_single_dns_type(query_name, kind, servers, timeout=timeout)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_run_one, ALL_QUERY_TYPES))

    any_no_error = False
    for srv, recs, err, tried in results:
        answering = srv
        for item in tried:
            if item not in all_tried:
                all_tried.append(item)
        if len(tried) > 1 and err is None:
            fallback_used = True
        if err is None:
            any_no_error = True
        else:
            errors.append(err)
        for rec in recs:
            key = (rec.record_type, rec.name.lower(), rec.value)
            if key not in seen_records and len(combined) < MAX_ALL_RECORDS:
                seen_records.add(key)
                combined.append(rec)

    final_error: str | None = None
    if not combined and not any_no_error and errors:
        # If every query returned the same error (e.g. NXDOMAIN or timeout), surface it once.
        final_error = errors[0]

    return DnsLookup(
        query=query_name,
        record_type="ALL",
        resolver=answering,
        records=tuple(combined),
        duration_ms=round((time.monotonic() - started) * 1000, 2),
        error=final_error,
        fallback_used=fallback_used,
        resolvers_tried=tuple(all_tried),
    )


async def aquery_mx(
    domain: str,
    resolver: str | None = None,
    *,
    fallback_resolver: str | None = None,
    timeout_s: float = 3.0,
) -> MxLookup:
    """Threaded wrapper for `query_mx`."""
    return await asyncio.to_thread(
        query_mx, domain, resolver, fallback_resolver=fallback_resolver, timeout=timeout_s
    )


async def aquery_dns(
    target: str,
    record_type: str = "A",
    resolver: str | None = None,
    *,
    fallback_resolver: str | None = None,
    timeout_s: float = 3.0,
) -> DnsLookup:
    """Threaded wrapper for `query_dns`."""
    return await asyncio.to_thread(
        query_dns,
        target,
        record_type,
        resolver,
        fallback_resolver=fallback_resolver,
        timeout=timeout_s,
    )


__all__ = [
    "ALL_QUERY_TYPES",
    "DNS_PORT",
    "DNS_RECORD_TYPES",
    "MAX_RECORDS",
    "DnsLookup",
    "DnsRecord",
    "DnsResponseError",
    "MxLookup",
    "MxRecord",
    "aquery_dns",
    "aquery_mx",
    "build_dns_query",
    "build_query",
    "default_resolver",
    "encode_name",
    "parse_dns_response",
    "parse_mx_response",
    "parse_name",
    "query_dns",
    "query_mx",
    "validate_dns_record_type",
]
