from typing import get_args

from fastapi.testclient import TestClient
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle

from app.main import create_app
from app.schemas.reports import ReportFormat
from app.services.ipam import _render_ipam_pdf
from app.services.pdf_export import (
    _column_widths,
    _make_table,
    _pdf_value,
    _table_sections,
    build_pdf,
)
from tests.fakes import PASSWORD, FakeAuthenticator


def test_report_format_is_pdf_only() -> None:
    assert get_args(ReportFormat) == ("pdf",)


def test_shared_pdf_helper_uses_a4_portrait_and_page_chrome() -> None:
    content = build_pdf(
        "Test Report",
        subtitle="Test subtitle",
        columns=("Name", "Value"),
        rows=[["one", 1], ["two", 2]],
    )

    assert content.startswith(b"%PDF")
    assert b"/MediaBox" in content
    assert b"595.2756" in content
    assert b"841.8898" in content
    assert b"/Count" in content


def test_tool_export_endpoint_returns_pdf_filename_and_media_type() -> None:
    client = TestClient(create_app(FakeAuthenticator()))
    client.post("/api/auth/login", json={"password": PASSWORD})

    response = client.post(
        "/api/tools/export/pdf",
        json={
            "title": "Ping results",
            "columns": ["address", "reply"],
            "rows": [["10.0.0.1", "1 ms"]],
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"] == ('attachment; filename="ping-results.pdf"')
    assert response.content.startswith(b"%PDF")


def test_sla_headers_use_white_text_on_dark_background() -> None:
    columns = ["Target", "Address", "Availability", "SLA", "Downtime (s)", "Incidents"]
    table = _make_table(
        columns,
        [["target", "10.0.0.1", "99%", "99%", "1", "0"]],
        174 * 2.834645669,
        body_style=ParagraphStyle(
            "test-body",
            fontName="Helvetica",
            fontSize=6.5,
            leading=8,
        ),
        header_style=ParagraphStyle(
            "test-header",
            fontName="Helvetica-Bold",
            fontSize=7,
            leading=8.5,
            textColor=colors.white,
        ),
    )

    assert table._cellvalues[0][0].style.textColor == colors.white
    assert table._cellvalues[0][0].style.fontSize == 7


def test_ipam_customers_and_blocks_render_as_pdf_tables() -> None:
    customer = _render_ipam_pdf(
        "customers",
        [
            {
                "customer_id": 1,
                "name": "Acme",
                "current_prefixes": [{"cidr": "10.0.0.0/24", "name": "Office"}],
            }
        ],
    )
    blocks = _render_ipam_pdf(
        "blocks",
        [
            {
                "prefix_id": 2,
                "cidr": "10.0.0.0/24",
                "assignment_history": [{"customer_name": "Acme", "start_date": "2027-01-01"}],
            }
        ],
    )

    assert customer.startswith(b"%PDF")
    assert blocks.startswith(b"%PDF")


def test_nested_pdf_values_are_readable_and_not_raw_python_repr() -> None:
    value = _pdf_value(
        {
            "assignment_history": [
                {"customer_name": "Acme", "start_date": "2027-01-01"},
            ],
            "current_prefixes": [{"cidr": "10.0.0.0/24", "name": "Office"}],
        }
    )

    assert "Assignment History: Customer Name: Acme" in value
    assert "Current Prefixes: Cidr: 10.0.0.0/24" in value
    assert "{'" not in value
    assert "[{" not in value


def test_wide_table_sections_fit_a4_portrait_and_repeat_identity() -> None:
    columns = [f"column_{index}" for index in range(12)]
    rows = [[f"value_{index}" for index in range(12)]]
    sections = _table_sections(columns, rows)
    available = 174 * 2.834645669

    assert [len(section_columns) for section_columns, _ in sections] == [6, 6, 2]
    assert sections[1][0] == [
        "column_0",
        "column_6",
        "column_7",
        "column_8",
        "column_9",
        "column_10",
    ]
    assert sections[1][1][0][0] == "value_0"
    assert sum(_column_widths(sections[1][0], sections[1][1], available)) <= available + 0.01
