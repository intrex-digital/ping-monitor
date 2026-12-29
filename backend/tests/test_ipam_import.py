import io

import pytest
from openpyxl import Workbook

from app.services.ipam_import import IpamFileError, parse_ipam_file


def test_csv_import_preserves_row_numbers_and_normalizes_headers() -> None:
    headers, rows = parse_ipam_file(
        "blocks.csv",
        b"CIDR,Customer\n192.0.2.0/24,Example\n\n2001:db8::/32,IPv6\n",
    )

    assert headers == ["CIDR", "Customer"]
    assert rows == [
        (2, {"CIDR": "192.0.2.0/24", "Customer": "Example"}),
        (4, {"CIDR": "2001:db8::/32", "Customer": "IPv6"}),
    ]


def test_tsv_import_uses_tab_delimiters() -> None:
    headers, rows = parse_ipam_file("blocks.tsv", b"CIDR\tName\n192.0.2.0/24\tExample\n")

    assert headers == ["CIDR", "Name"]
    assert rows[0][1]["Name"] == "Example"


def test_xlsx_import_reads_values_without_evaluating_formulas() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["CIDR", "Name"])
    sheet.append(["192.0.2.0/24", "=1+1"])
    output = io.BytesIO()
    workbook.save(output)

    _headers, rows = parse_ipam_file("blocks.xlsx", output.getvalue())

    assert rows[0][1]["Name"] == ""


def test_import_rejects_unsupported_macro_enabled_workbooks() -> None:
    with pytest.raises(IpamFileError, match="Supported import formats"):
        parse_ipam_file("blocks.xlsm", b"not a workbook")
