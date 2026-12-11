"""Request and response types for the host import."""

from pydantic import BaseModel

from app.services.importing import ImportPreview, ImportResult, ImportRow, ImportStatus


class ImportRowRead(BaseModel):
    """One row of the file, with what will happen to it."""

    line: int
    name: str
    address: str
    group_name: str | None = None
    notes: str | None = None
    status: ImportStatus
    reason: str | None = None

    @classmethod
    def from_row(cls, row: ImportRow) -> "ImportRowRead":
        return cls(
            line=row.line,
            name=row.name,
            address=row.address,
            group_name=row.group_name,
            notes=row.notes,
            status=row.status,
            reason=row.reason,
        )


class ImportPreviewRead(BaseModel):
    """The whole file, so the screen can show it before anything is written."""

    rows: list[ImportRowRead]
    encoding: str
    delimiter: str
    had_header: bool
    valid_count: int
    duplicate_count: int
    invalid_count: int

    @classmethod
    def from_preview(cls, preview: ImportPreview) -> "ImportPreviewRead":
        return cls(
            rows=[ImportRowRead.from_row(row) for row in preview.rows],
            encoding=preview.encoding,
            delimiter=preview.delimiter,
            had_header=preview.had_header,
            valid_count=preview.valid_count,
            duplicate_count=preview.duplicate_count,
            invalid_count=preview.invalid_count,
        )


class ImportResultRead(BaseModel):
    """What the import did."""

    imported: int
    duplicates: int
    invalid: int

    @classmethod
    def from_result(cls, result: ImportResult) -> "ImportResultRead":
        return cls(imported=result.imported, duplicates=result.duplicates, invalid=result.invalid)
