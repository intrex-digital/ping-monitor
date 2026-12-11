"""Tests for address validation and for reading host files."""

import asyncio

import pytest

from app.services.hosts import INVALID_ADDRESS, InvalidHostError, validate_address
from app.services.importing import (
    MAX_ROWS,
    HostImportService,
    ImportFileError,
    decode_file,
    detect_delimiter,
    parse_rows,
    sample_csv,
)


@pytest.mark.parametrize("address", ["10.0.0.1", "127.0.0.1", "203.0.113.9"])
def test_an_ipv4_address_is_kept(address: str) -> None:
    assert validate_address(address) == address


def test_an_address_is_normalised() -> None:
    assert validate_address("  10.0.0.1  ") == "10.0.0.1"


def test_a_hostname_is_lowercased() -> None:
    assert validate_address("Router.LAN") == "router.lan"


def test_a_single_label_hostname_is_allowed() -> None:
    # Intranet machines often have names with no dots.
    assert validate_address("printer") == "printer"


def test_a_file_over_the_row_limit_is_refused() -> None:
    rows = "".join(f"host-{index},10.0.0.{index}\n" for index in range(MAX_ROWS + 1))
    data = f"name,address\n{rows}".encode()

    # The row check happens before the database is touched, so no session factory is needed.
    service = HostImportService(None)  # type: ignore[arg-type]

    with pytest.raises(ImportFileError, match="limit"):
        asyncio.run(service.preview(data, "hosts.csv"))


def test_the_sample_file_is_within_every_limit() -> None:
    rows, _had_header = parse_rows(sample_csv().decode(), ",")

    assert 0 < len(rows) <= MAX_ROWS


@pytest.mark.parametrize(
    "address",
    [
        "10.0.0.256",  # a mistyped address must not become a hostname
        "999.999.999.999",
        "not an address",  # spaces
        "",
        "   ",
        "-leading-hyphen.lan",
        "trailing-(bracket).lan",
        "a" * 300,
    ],
)
def test_an_unusable_address_is_refused(address: str) -> None:
    with pytest.raises(InvalidHostError, match=INVALID_ADDRESS):
        validate_address(address)


def test_a_byte_order_mark_is_stripped() -> None:
    text, encoding = decode_file(b"\xef\xbb\xbfname,address\ncore-1,10.0.0.1\n")

    assert encoding == "utf-8-sig"
    assert text.startswith("name")


def test_a_windows_file_is_read_as_1252() -> None:
    text, encoding = decode_file("café,10.0.0.1".encode("cp1252"))

    assert encoding == "cp1252"
    assert "café" in text


def test_an_empty_file_is_refused() -> None:
    with pytest.raises(ImportFileError, match="empty"):
        decode_file(b"")


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        ("hosts.tsv", "name\taddress\n", "\t"),
        ("hosts.csv", "name,address\n", ","),
        ("hosts.csv", "name;address\n", ";"),
        ("hosts.txt", "name|address\n", "|"),
        ("hosts", "name,address\n", ","),
    ],
)
def test_the_delimiter_is_detected(filename: str, content: str, expected: str) -> None:
    assert detect_delimiter(content, filename) == expected


def test_a_header_is_matched_by_name_in_any_order() -> None:
    text = "Address,Name,Group\n10.0.0.1,core-1,network\n"

    rows, had_header = parse_rows(text, ",")

    assert had_header is True
    assert rows[0].name == "core-1"
    assert rows[0].address == "10.0.0.1"
    assert rows[0].group_name == "network"


def test_a_header_may_use_aliases() -> None:
    text = "host,ip,comment\ncore-1,10.0.0.1,rack 3\n"

    rows, _ = parse_rows(text, ",")

    assert rows[0].name == "core-1"
    assert rows[0].notes == "rack 3"


def test_a_file_without_a_header_is_read_positionally() -> None:
    text = "core-1,10.0.0.1,network,rack 3\n"

    rows, had_header = parse_rows(text, ",")

    assert had_header is False
    assert (rows[0].name, rows[0].address) == ("core-1", "10.0.0.1")
    assert rows[0].notes == "rack 3"


def test_blank_lines_are_skipped() -> None:
    text = "name,address\n\ncore-1,10.0.0.1\n\n"

    rows, _ = parse_rows(text, ",")

    assert len(rows) == 1


def test_a_row_with_too_few_columns_still_parses() -> None:
    text = "name,address,group\ncore-1\n"

    rows, _ = parse_rows(text, ",")

    assert rows[0].name == "core-1"
    assert rows[0].address == ""


def test_a_file_with_no_rows_is_refused() -> None:
    with pytest.raises(ImportFileError, match="no rows"):
        parse_rows("\n\n", ",")


def test_the_sample_file_is_usable() -> None:
    rows, had_header = parse_rows(sample_csv().decode("utf-8"), ",")

    assert had_header is True
    assert len(rows) >= 3
    for row in rows:
        assert validate_address(row.address)
