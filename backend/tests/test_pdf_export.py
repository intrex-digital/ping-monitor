from typing import get_args

from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.reports import ReportFormat
from app.services.pdf_export import build_pdf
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
    assert response.headers["content-disposition"] == (
        'attachment; filename="ping-results.pdf"'
    )
    assert response.content.startswith(b"%PDF")
