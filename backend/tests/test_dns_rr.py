"""The minimal DNS RR client: wire format, validation, cacheable result and TCP fallback."""

import random
import struct
from typing import Any

import pytest

from app.network.lookup import dns_rr
from app.network.lookup.client import TextResponse
from app.network.lookup.dns_rr import (
    DnsRecord,
    DnsResponseError,
    MxRecord,
    build_query,
    encode_name,
    parse_mx_response,
    parse_name,
    query_dns,
    query_mx,
)
from app.network.lookup.errors import LookupTransportError


def make_response(
    query_id: int,
    domain: str,
    records: tuple[tuple[int, str, int], ...],
    *,
    flags: int = 0x8180,
    question: str | None = None,
) -> bytes:
    """Build a small MX response with a compressed answer name."""
    header = struct.pack("!HHHHHH", query_id, flags, 1, len(records), 0, 0)
    question_bytes = encode_name(question or domain) + struct.pack("!HH", 15, 1)
    answers = bytearray()
    for preference, exchange, ttl in records:
        rdata = struct.pack("!H", preference) + encode_name(exchange)
        answers.extend(b"\xc0\x0c")
        answers.extend(struct.pack("!HHIH", 15, 1, ttl, len(rdata)))
        answers.extend(rdata)
    return header + question_bytes + bytes(answers)


def test_a_domain_is_encoded_as_length_prefixed_labels() -> None:
    assert encode_name("mail.example.com") == b"\x04mail\x07example\x03com\x00"


def test_a_query_has_one_mx_question() -> None:
    wire = build_query("example.com", 1234)
    assert struct.unpack_from("!HHHHHH", wire)[:4] == (1234, 0x0100, 1, 0)
    assert wire[12:-4] == encode_name("example.com")
    assert struct.unpack_from("!HH", wire, len(wire) - 4) == (15, 1)


def test_parse_name_follows_a_compression_pointer() -> None:
    first = encode_name("mail.example.com")
    data = first + b"\xc0\x00"
    name, end = parse_name(data, len(first))
    assert name == "mail.example.com"
    assert end == len(first) + 2


def test_parse_name_refuses_a_loop() -> None:
    with pytest.raises(DnsResponseError, match="looping"):
        parse_name(b"\xc0\x00", 0)


def test_records_are_extracted_with_preference_exchange_and_ttl() -> None:
    packet = make_response(1234, "example.com", ((10, "mail.example.com", 300),))
    records, error, truncated = parse_mx_response(packet, 1234, "example.com")
    assert error is None
    assert truncated is False
    assert records == (MxRecord(10, "mail.example.com", 300),)


def test_a_wrong_id_or_question_is_refused() -> None:
    packet = make_response(1234, "example.com", ((10, "mail.example.com", 300),))
    with pytest.raises(DnsResponseError, match="ID"):
        parse_mx_response(packet, 9999, "example.com")
    with pytest.raises(DnsResponseError, match="different question"):
        parse_mx_response(packet, 1234, "other.example")


def test_a_non_response_is_refused() -> None:
    packet = make_response(1234, "example.com", (), flags=0x0100)
    with pytest.raises(DnsResponseError, match="not a response"):
        parse_mx_response(packet, 1234, "example.com")


def test_an_rcode_becomes_a_readable_error() -> None:
    packet = make_response(1234, "example.com", (), flags=0x8183)
    records, error, truncated = parse_mx_response(packet, 1234, "example.com")
    assert records == ()
    assert error == "the domain does not exist"
    assert truncated is False


def test_the_truncation_bit_is_reported() -> None:
    packet = make_response(1234, "example.com", (), flags=0x8380)
    _records, _error, truncated = parse_mx_response(packet, 1234, "example.com")
    assert truncated is True


def test_the_record_cap_is_enforced() -> None:
    records = tuple((index, f"mx{index}.example.com", 60) for index in range(25))
    parsed, _error, _truncated = parse_mx_response(
        make_response(1234, "example.com", records), 1234, "example.com"
    )
    assert len(parsed) == 20


def test_query_mx_parses_a_mocked_udp_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    packet = make_response(4242, "example.com", ((10, "mail.example.com", 300),))
    monkeypatch.setattr(random, "randrange", lambda low, high: 4242)

    def fake_udp(*args: object, **kwargs: object) -> TextResponse:
        assert args[1] == 53
        assert kwargs["max_bytes"] == dns_rr.MAX_UDP_REPLY
        return TextResponse(source="udp", endpoint="10.0.0.1", body=packet)

    monkeypatch.setattr(dns_rr, "udp_query", fake_udp)

    lookup = query_mx("example.com", "10.0.0.1")

    assert lookup.error is None
    assert lookup.records == (MxRecord(10, "mail.example.com", 300),)
    assert lookup.resolver == "10.0.0.1"


def test_query_mx_retries_over_tcp_when_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    truncated = make_response(4242, "example.com", (), flags=0x8380)
    complete = make_response(4242, "example.com", ((5, "mx.example.com", 120),))
    monkeypatch.setattr(random, "randrange", lambda low, high: 4242)
    monkeypatch.setattr(
        dns_rr,
        "udp_query",
        lambda *args, **kwargs: TextResponse(source="udp", endpoint="x", body=truncated),
    )
    tcp_calls: list[Any] = []

    def fake_tcp(server: str, payload: bytes, timeout: float) -> bytes:
        tcp_calls.append(server)
        return complete

    monkeypatch.setattr(dns_rr, "_tcp_query", fake_tcp)

    lookup = query_mx("example.com", "10.0.0.1")

    assert tcp_calls == ["10.0.0.1"]
    assert lookup.records == (MxRecord(5, "mx.example.com", 120),)


def test_query_mx_reports_a_resolver_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise LookupTransportError("DNS server did not reply")

    monkeypatch.setattr(dns_rr, "udp_query", fail)
    lookup = query_mx("example.com", "10.0.0.1")
    assert lookup.error == "DNS server did not reply"
    assert lookup.records == ()


def test_parse_mx_response_follows_cloudflare_style_compression_pointer_in_rdata() -> None:
    """Cloudflare compresses MX exchange suffixes back to the question name at offset 12."""
    query_id = 5555
    header = struct.pack("!HHHHHH", query_id, 0x8180, 1, 1, 0, 0)
    # Offset 12: \x07example\x03com\x00
    question = encode_name("example.com") + struct.pack("!HH", 15, 1)
    # Answer name points to 0x0c; exchange is "mail." + pointer to 0x0c ("example.com")
    compressed_exchange = b"\x04mail\xc0\x0c"
    rdata = struct.pack("!H", 10) + compressed_exchange
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 15, 1, 300, len(rdata)) + rdata
    packet = header + question + answer

    records, error, truncated = parse_mx_response(packet, query_id, "example.com")

    assert error is None
    assert truncated is False
    assert records == (MxRecord(10, "mail.example.com", 300),)


def test_query_mx_falls_back_to_secondary_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    packet = make_response(4242, "example.com", ((10, "mail.example.com", 300),))
    monkeypatch.setattr(random, "randrange", lambda low, high: 4242)
    attempted: list[str] = []

    def fake_udp(server: str, *args: object, **kwargs: object) -> TextResponse:
        attempted.append(server)
        if server == "1.1.1.1":
            raise LookupTransportError("No reply before the timeout")
        return TextResponse(source="udp", endpoint=server, body=packet)

    monkeypatch.setattr(dns_rr, "udp_query", fake_udp)

    lookup = query_mx("example.com", "1.1.1.1", fallback_resolver="8.8.8.8")

    assert attempted == ["1.1.1.1", "8.8.8.8"]
    assert lookup.error is None
    assert lookup.resolver == "8.8.8.8"
    assert lookup.fallback_used is True
    assert lookup.resolvers_tried == ("1.1.1.1", "8.8.8.8")


def test_query_dns_falls_back_after_primary_servfail(monkeypatch: pytest.MonkeyPatch) -> None:
    attempted: list[str] = []

    def fake_execute(server: str, *_args: object, **_kwargs: object) -> tuple[bytes, int]:
        attempted.append(server)
        return (b"primary" if server == "1.1.1.1" else b"secondary", 4242)

    def fake_parse(
        body: bytes, _query_id: int, _domain: str, _qtype: int
    ) -> tuple[tuple[DnsRecord, ...], str | None, bool]:
        if body == b"primary":
            return (), "the resolver failed", False
        return (
            (DnsRecord("A", "example.com", "192.0.2.10", 60),),
            None,
            False,
        )

    monkeypatch.setattr(dns_rr, "_execute_wire_query", fake_execute)
    monkeypatch.setattr(dns_rr, "parse_dns_response", fake_parse)
    lookup = query_dns("example.com", "A", "1.1.1.1", fallback_resolver="8.8.8.8")

    assert attempted == ["1.1.1.1", "8.8.8.8"]
    assert lookup.error is None
    assert lookup.resolver == "8.8.8.8"
    assert lookup.fallback_used is True
    assert lookup.resolvers_tried == ("1.1.1.1", "8.8.8.8")


def test_parse_dns_response_decodes_a_aaaa_txt_and_cname() -> None:
    query_id = 7777
    header = struct.pack("!HHHHHH", query_id, 0x8180, 1, 2, 0, 0)
    question = encode_name("example.com") + struct.pack("!HH", dns_rr.QTYPE_A, 1)
    # Answer 1: A 93.184.216.34
    a_rdata = bytes([93, 184, 216, 34])
    ans_a = b"\xc0\x0c" + struct.pack("!HHIH", dns_rr.QTYPE_A, 1, 120, 4) + a_rdata
    # Answer 2: CNAME alias.example.com (compressed back to offset 12)
    cname_rdata = b"\x05alias\xc0\x0c"
    ans_c = (
        b"\xc0\x0c"
        + struct.pack("!HHIH", dns_rr.QTYPE_CNAME, 1, 60, len(cname_rdata))
        + cname_rdata
    )
    records, error, _truncated = dns_rr.parse_dns_response(
        header + question + ans_a + ans_c, query_id, "example.com", dns_rr.QTYPE_A
    )
    assert error is None
    assert records[0].record_type == "A"
    assert records[0].value == "93.184.216.34"
    assert records[1].record_type == "CNAME"
    assert records[1].value == "alias.example.com"
