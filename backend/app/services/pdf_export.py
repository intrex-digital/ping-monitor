"""Shared A4 portrait PDF report generation."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MARGIN = 18 * mm
PAGE_WIDTH, PAGE_HEIGHT = A4
MAX_TABLE_COLUMNS = 6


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
    """Build an A4 portrait PDF with compact tables."""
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
        "report-title",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=19,
        textColor=colors.HexColor("#273142"),
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "report-body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=6.5,
        leading=8,
        textColor=colors.HexColor("#273142"),
    )
    header_style = ParagraphStyle(
        "report-header",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=8.5,
        textColor=colors.white,
    )
    story = [Paragraph(title, title_style)]
    if subtitle:
        story.append(Paragraph(subtitle, body_style))
    story.append(Spacer(1, 4 * mm))
    normalized = [
        [row.get(column, "") for column in columns] if isinstance(row, dict) else row
        for row in rows
    ]
    if columns:
        available = PAGE_WIDTH - 2 * MARGIN
        for section_index, (section_columns, section_rows) in enumerate(
            _table_sections(columns, normalized)
        ):
            if section_index:
                story.append(Spacer(1, 3 * mm))
            if len(columns) > MAX_TABLE_COLUMNS:
                story.append(
                    Paragraph(
                        f"Table section {section_index + 1}: "
                        f"{', '.join(str(column) for column in section_columns)}",
                        body_style,
                    )
                )
                story.append(Spacer(1, 1 * mm))
            story.append(
                _make_table(
                    section_columns,
                    section_rows,
                    available,
                    body_style,
                    header_style,
                )
            )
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


def _humanize_key(value: object) -> str:
    return str(value).replace("_", " ").strip().title()


def _pdf_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return "; ".join(f"{_humanize_key(key)}: {_pdf_value(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        items = sorted(value, key=str) if isinstance(value, set) else value
        return " | ".join(_pdf_value(item) for item in items)
    return str(value)


def _table_sections(
    columns: list[str] | tuple[str, ...],
    rows: list[list[object]],
) -> list[tuple[list[str], list[list[object]]]]:
    if len(columns) <= MAX_TABLE_COLUMNS:
        return [(list(columns), rows)]
    sections: list[tuple[list[str], list[list[object]]]] = []
    first_columns = list(columns[:MAX_TABLE_COLUMNS])
    sections.append((first_columns, [row[:MAX_TABLE_COLUMNS] for row in rows]))
    start = MAX_TABLE_COLUMNS
    while start < len(columns):
        section_columns = [columns[0], *columns[start : start + MAX_TABLE_COLUMNS - 1]]
        indexes = [0, *range(start, start + MAX_TABLE_COLUMNS - 1)]
        sections.append(
            (
                section_columns,
                [[row[index] if index < len(row) else "" for index in indexes] for row in rows],
            )
        )
        start += MAX_TABLE_COLUMNS - 1
    return sections


def _column_widths(
    columns: list[str],
    rows: list[list[object]],
    available: float,
) -> list[float]:
    desired: list[float] = []
    for column_index, column in enumerate(columns):
        values = [_pdf_value(row[column_index]) if column_index < len(row) else "" for row in rows]
        longest = max([len(str(column)), *(len(value) for value in values)], default=0)
        desired.append(max(35.0, min(180.0, longest * 4.2 + 12.0)))
    total = sum(desired)
    if total <= available:
        extra = (available - total) / len(desired)
        return [width + extra for width in desired]
    scale = available / total
    return [max(24.0, width * scale) for width in desired]


def _make_table(
    columns: list[str],
    rows: list[list[object]],
    available: float,
    body_style: ParagraphStyle,
    header_style: ParagraphStyle,
) -> Table:
    data = [[Paragraph(str(column), header_style) for column in columns]]
    data += [[Paragraph(_pdf_value(value), body_style) for value in row] for row in rows]
    widths = _column_widths(columns, rows, available)
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#273142")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 6.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f8")]),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7dde5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table
