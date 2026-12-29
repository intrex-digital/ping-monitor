"""Bounded, non-executing parsers for IPAM inventory files."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime
from pathlib import PurePath
from typing import Any

import xlrd
from odf.opendocument import load as load_ods
from odf.table import Table, TableCell, TableRow
from odf.teletype import extractText
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

MAX_IPAM_IMPORT_BYTES = 20 * 1024 * 1024
MAX_IPAM_IMPORT_ROWS = 100_000
MAX_IPAM_IMPORT_COLUMNS = 128
SUPPORTED_IMPORT_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".ods"}


class IpamFileError(ValueError):
    """The uploaded inventory file is not supported or is invalid."""


def parse_ipam_file(
    file_name: str,
    content: bytes,
    *,
    sheet_name: str | None = None,
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    if not content:
        raise IpamFileError("The uploaded file is empty")
    if len(content) > MAX_IPAM_IMPORT_BYTES:
        raise IpamFileError("IPAM import files cannot exceed 20 MB")
    safe_name = PurePath(file_name).name
    extension = PurePath(safe_name).suffix.lower()
    if extension not in SUPPORTED_IMPORT_EXTENSIONS:
        raise IpamFileError("Supported import formats are CSV, TSV, TXT, XLSX, XLS, and ODS")
    if extension in {".xlsx", ".ods"}:
        _check_zip_size(content)
    if extension in {".csv", ".tsv", ".txt"}:
        headers, rows = _parse_delimited(content, extension)
    elif extension == ".xlsx":
        headers, rows = _parse_xlsx(content, sheet_name)
    elif extension == ".xls":
        headers, rows = _parse_xls(content, sheet_name)
    else:
        headers, rows = _parse_ods(content, sheet_name)
    _validate_headers(headers)
    if len(rows) > MAX_IPAM_IMPORT_ROWS:
        raise IpamFileError("IPAM imports are limited to 100,000 data rows")
    return headers, rows


def _check_zip_size(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            total_size = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as error:
        raise IpamFileError("The uploaded spreadsheet is not a valid ZIP-based workbook") from error
    if total_size > 200 * 1024 * 1024:
        raise IpamFileError("The uncompressed spreadsheet exceeds the 200 MB safety limit")


def _parse_delimited(
    content: bytes, extension: str
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise IpamFileError("CSV and text imports must use UTF-8 encoding") from error
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel_tab if extension == ".tsv" else csv.excel
    reader = csv.reader(io.StringIO(text, newline=""), dialect)
    try:
        headers = next(reader)
    except StopIteration as error:
        raise IpamFileError("The uploaded file has no header row") from error
    rows: list[tuple[int, dict[str, str]]] = []
    for row_number, values in enumerate(reader, start=2):
        if not any(value.strip() for value in values):
            continue
        if row_number > MAX_IPAM_IMPORT_ROWS + 1:
            raise IpamFileError("IPAM imports are limited to 100,000 data rows")
        rows.append((row_number, _row(headers, values)))
    return headers, rows


def _parse_xlsx(
    content: bytes, sheet_name: str | None
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    try:
        workbook = load_workbook(
            io.BytesIO(content),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
    except (InvalidFileException, OSError, ValueError, zipfile.BadZipFile) as error:
        raise IpamFileError("The uploaded XLSX workbook could not be read") from error
    try:
        sheet = _sheet(workbook.worksheets, sheet_name)
        iterator = sheet.iter_rows(values_only=True)
        headers = [_value(value) for value in next(iterator, ())]
        rows: list[tuple[int, dict[str, str]]] = []
        for row_number, values in enumerate(iterator, start=2):
            if not any(_value(value) for value in values):
                continue
            if row_number > MAX_IPAM_IMPORT_ROWS + 1:
                raise IpamFileError("IPAM imports are limited to 100,000 data rows")
            rows.append((row_number, _row(headers, values)))
        return headers, rows
    finally:
        workbook.close()


def _parse_xls(
    content: bytes, sheet_name: str | None
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    try:
        workbook = xlrd.open_workbook(file_contents=content, on_demand=True)
        sheet = workbook.sheet_by_name(sheet_name) if sheet_name else workbook.sheet_by_index(0)
    except (xlrd.XLRDError, IndexError, ValueError) as error:
        raise IpamFileError(
            "The uploaded XLS workbook or selected sheet could not be read"
        ) from error
    try:
        if sheet.nrows == 0:
            raise IpamFileError("The selected worksheet has no header row")
        if sheet.ncols > MAX_IPAM_IMPORT_COLUMNS:
            raise IpamFileError("Worksheets are limited to 128 columns")
        headers = [_value(sheet.cell_value(0, column)) for column in range(sheet.ncols)]
        rows: list[tuple[int, dict[str, str]]] = []
        for row_index in range(1, sheet.nrows):
            values = []
            for column in range(sheet.ncols):
                cell = sheet.cell(row_index, column)
                value: Any = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    value = xlrd.xldate.xldate_as_datetime(value, workbook.datemode)
                values.append(_value(value))
            if not any(values):
                continue
            if row_index > MAX_IPAM_IMPORT_ROWS:
                raise IpamFileError("IPAM imports are limited to 100,000 data rows")
            rows.append((row_index + 1, _row(headers, values)))
        return headers, rows
    finally:
        workbook.release_resources()


def _parse_ods(
    content: bytes, sheet_name: str | None
) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    try:
        document = load_ods(io.BytesIO(content))
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        raise IpamFileError("The uploaded ODS workbook could not be read") from error
    tables = document.spreadsheet.getElementsByType(Table)
    if sheet_name:
        tables = [table for table in tables if table.getAttribute("name") == sheet_name]
    if not tables:
        raise IpamFileError("The selected ODS worksheet does not exist")
    rows: list[list[str]] = []
    for table_row in tables[0].getElementsByType(TableRow):
        repeat = int(table_row.getAttribute("numberrowsrepeated") or 1)
        if repeat > MAX_IPAM_IMPORT_ROWS + 1:
            raise IpamFileError("The ODS workbook exceeds the row limit")
        values: list[str] = []
        for cell in table_row.getElementsByType(TableCell):
            columns = int(cell.getAttribute("numbercolumnsrepeated") or 1)
            if columns > MAX_IPAM_IMPORT_COLUMNS:
                raise IpamFileError("Worksheets are limited to 128 columns")
            value = (
                cell.getAttribute("datevalue")
                or cell.getAttribute("stringvalue")
                or cell.getAttribute("value")
                or extractText(cell)
            )
            values.extend([_value(value)] * columns)
        if len(values) > MAX_IPAM_IMPORT_COLUMNS:
            raise IpamFileError("Worksheets are limited to 128 columns")
        rows.extend([values] * repeat)
        if len(rows) > MAX_IPAM_IMPORT_ROWS + 1:
            raise IpamFileError("IPAM imports are limited to 100,000 data rows")
    if not rows:
        raise IpamFileError("The selected worksheet has no header row")
    headers = rows[0]
    return headers, [
        (row_number, _row(headers, values))
        for row_number, values in enumerate(rows[1:], start=2)
        if any(values)
    ]


def _sheet(worksheets: list[Any], sheet_name: str | None) -> Any:
    if sheet_name is None:
        if not worksheets:
            raise IpamFileError("The XLSX workbook contains no worksheets")
        return worksheets[0]
    for sheet in worksheets:
        if sheet.title == sheet_name:
            return sheet
    raise IpamFileError("The selected XLSX worksheet does not exist")


def _row(headers: list[Any], values: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for index, header in enumerate(headers):
        key = _value(header)
        if not key:
            continue
        result[key] = _value(values[index]) if index < len(values) else ""
    return result


def _value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def _validate_headers(headers: list[str]) -> None:
    normalized = [header.strip().casefold() for header in headers if header.strip()]
    if not normalized:
        raise IpamFileError("The selected worksheet has no named columns")
    if len(normalized) > MAX_IPAM_IMPORT_COLUMNS:
        raise IpamFileError("Worksheets are limited to 128 columns")
    if len(set(normalized)) != len(normalized):
        raise IpamFileError("Column headers must be unique ignoring case")
