"""Shared A4 portrait PDF report generation."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MARGIN = 18 * mm
PAGE_WIDTH, PAGE_HEIGHT = A4


class _PageCanvas(Canvas):
    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._saved: list[Canvas] = []

    def showPage(self) -> None:  # noqa: N802
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        page_count = len(self._saved)
        for page, state in enumerate(self._saved, start=1):
            self.__dict__.update(state)
            self._draw_page_chrome(page, page_count)
            super().showPage()
        super().save()

    def _draw_page_chrome(self, page: int, page_count: int) -> None:
        self.saveState()
        self.setStrokeColor(colors.HexColor("#d7dde5"))
        self.line(MARGIN, PAGE_HEIGHT - 14 * mm, PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 14 * mm)
        self.setFont("Helvetica-Bold", 9)
        self.setFillColor(colors.HexColor("#273142"))
        self.drawString(MARGIN, PAGE_HEIGHT - 11 * mm, self._title)
        self.setFont("Helvetica", 7)
        self.setFillColor(colors.HexColor("#667085"))
        self.drawRightString(PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 11 * mm, self._date)
        self.line(MARGIN, 13 * mm, PAGE_WIDTH - MARGIN, 13 * mm)
        self.drawString(MARGIN, 8 * mm, "PulseMonitor")
        self.drawRightString(PAGE_WIDTH - MARGIN, 8 * mm, f"Page {page} of {page_count}")
        self.restoreState()


def build_pdf(
    title: str,
    *,
    subtitle: str = "",
    columns: list[str] | tuple[str, ...] = (),
    rows: list[list[object]] | list[dict[str, object]] | tuple[()] = (),
    record_layout: bool = False,
) -> bytes:
    """Build an A4 portrait PDF with compact tables or per-record layouts."""
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=24 * mm,
        bottomMargin=18 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "report-title", parent=styles["Heading1"], fontName="Helvetica-Bold",
        fontSize=16, leading=19, textColor=colors.HexColor("#273142"), spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "report-body", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=8, leading=10, textColor=colors.HexColor("#273142"),
    )
    story = [Paragraph(title, title_style)]
    if subtitle:
        story.append(Paragraph(subtitle, body_style))
    story.append(Spacer(1, 4 * mm))
    normalized = [
        [row.get(column, "") for column in columns] if isinstance(row, dict) else row
        for row in rows
    ]
    use_records = record_layout or (columns and len(columns) > 6)
    if use_records:
        for index, row in enumerate(normalized):
            if index:
                story.append(PageBreak())
            record = [
                [Paragraph(str(column), body_style), Paragraph(str(value), body_style)]
                for column, value in zip(columns, row, strict=False)
            ]
            story.append(Table(record, colWidths=[40 * mm, PAGE_WIDTH - 2 * MARGIN - 40 * mm]))
            story.append(Spacer(1, 2 * mm))
    elif columns:
        data = [[Paragraph(str(c), body_style) for c in columns]]
        data += [[Paragraph(str(v), body_style) for v in row] for row in normalized]
        available = PAGE_WIDTH - 2 * MARGIN
        widths = [available / len(columns)] * len(columns)
        story.append(Table(data, colWidths=widths, repeatRows=1))
        story[-1].setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#273142")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f8")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7dde5")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
    else:
        story.append(Paragraph("No records.", body_style))
    date = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    def canvasmaker(*args: object, **kwargs: object) -> _PageCanvas:
        canvas = _PageCanvas(*args, **kwargs)
        canvas._title = title
        canvas._date = date
        return canvas

    document.build(story, canvasmaker=canvasmaker)
    return output.getvalue()
