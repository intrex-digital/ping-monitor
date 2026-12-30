"""Reading hosts from a CSV or TSV file.

PRD.md asks for an import that shows what will happen before it happens, so the file is parsed and
every row is classified as valid, duplicate or invalid, with a reason. The same parse drives the
import, so a preview and an import cannot disagree.

Encoding and delimiter are detected rather than assumed: a file saved by Excel on Windows is often
Windows-1252 and tab separated, and refusing it would be unhelpful.
"""

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import Host, Target
from app.repositories import HostRepository
from app.services.hosts import InvalidHostError, MonitorReloader, validate_address

#: A file of 500 hosts is a few tens of kilobytes; anything past this is not a host list.
MAX_UPLOAD_BYTES: Final = 2 * 1024 * 1024
#: SECURITY.md caps a file at 2,000 rows. The byte cap alone would allow a 2 MB file of short
#: rows to
#: hold tens of thousands of them, each one a round trip to the database.
MAX_ROWS: Final = 2_000
#: Column widths, which mirror the database schema. A row that is too long is reported as invalid
#: rather than truncated, because silently changing a name is worse than refusing it.
MAX_NAME_LENGTH: Final = 200
MAX_GROUP_LENGTH: Final = 100
MAX_NOTES_LENGTH: Final = 2_000

#: utf-8-sig first, because it also reads plain UTF-8 and strips a byte order mark if there is one.
ENCODINGS: Final = ("utf-8-sig", "cp1252")
DELIMITERS: Final = (",", "\t", ";", "|")

NAME = "name"
ADDRESS = "address"
GROUP = "group"
NOTES = "notes"

#: Header names that map onto the four fields, lowercased.
ALIASES: Final[dict[str, str]] = {
    "name": NAME,
    "host": NAME,
    "hostname": NAME,
    "address": ADDRESS,
    "ip": ADDRESS,
    "ip address": ADDRESS,
    "ip_address": ADDRESS,
    "group": GROUP,
    "group_name": GROUP,
    "notes": NOTES,
    "note": NOTES,
    "comment": NOTES,
}

SAMPLE_CSV = """name,address,group,notes
core-router,10.0.0.1,network,the default gateway
edge-switch,10.0.0.2,network,second floor
public-dns,8.8.8.8,external,used to prove internet access
"""


class ImportStatus(StrEnum):
    """What will happen to a row."""

    VALID = "valid"
    DUPLICATE = "duplicate"
    INVALID = "invalid"


class ImportFileError(Exception):
    """The file cannot be read as a host list."""


@dataclass(frozen=True, slots=True)
class ImportRow:
    """One row of the file, with what will happen to it."""

    line: int
    name: str
    address: str
    group_name: str | None
    notes: str | None
    status: ImportStatus
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ImportPreview:
    """The whole file, row by row."""

    rows: Sequence[ImportRow]
    encoding: str
    delimiter: str
    had_header: bool

    @property
    def valid_count(self) -> int:
        return sum(1 for row in self.rows if row.status is ImportStatus.VALID)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for row in self.rows if row.status is ImportStatus.DUPLICATE)

    @property
    def invalid_count(self) -> int:
        return sum(1 for row in self.rows if row.status is ImportStatus.INVALID)


@dataclass(frozen=True, slots=True)
class ImportResult:
    """What an import actually did."""

    imported: int
    duplicates: int
    invalid: int


def decode_file(data: bytes) -> tuple[str, str]:
    """Return the text and the encoding it was read with."""
    if not data:
        raise ImportFileError("The file is empty")

    for encoding in ENCODINGS:
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue

    raise ImportFileError("The file could not be read as UTF-8 or Windows-1252")


def detect_delimiter(text: str, filename: str) -> str:
    """Work out the column separator from the name or the first line."""
    if Path(filename).suffix.lower() == ".tsv":
        return "\t"

    first_line = text.splitlines()[0] if text.splitlines() else ""
    counts = {delimiter: first_line.count(delimiter) for delimiter in DELIMITERS}
    best = max(counts, key=lambda delimiter: counts[delimiter])

    return best if counts[best] > 0 else ","


def parse_rows(text: str, delimiter: str) -> tuple[list[ImportRow], bool]:
    """Turn the text into rows, reading a header when there is one."""
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    raw_rows = [row for row in reader if any(cell.strip() for cell in row)]

    if not raw_rows:
        raise ImportFileError("The file has no rows")

    header = [_normalise_header(cell) for cell in raw_rows[0]]
    # A header is recognised by any cell that names the address column, including its aliases.
    had_header = ADDRESS in [ALIASES.get(cell) for cell in header]
    columns = _column_positions(header) if had_header else _default_positions()
    body = raw_rows[1:] if had_header else raw_rows

    rows: list[ImportRow] = []
    for offset, cells in enumerate(body):
        line = offset + (2 if had_header else 1)
        rows.append(
            ImportRow(
                line=line,
                name=_cell(cells, columns.get(NAME)),
                address=_cell(cells, columns.get(ADDRESS)),
                group_name=_optional(_cell(cells, columns.get(GROUP))),
                notes=_optional(_cell(cells, columns.get(NOTES))),
                status=ImportStatus.VALID,
            )
        )

    return rows, had_header


class HostImportService:
    """Previews and imports host files."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        monitor: MonitorReloader | None = None,
        target_monitor: MonitorReloader | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._monitor = monitor
        self._target_monitor = target_monitor

    async def preview(self, data: bytes, filename: str) -> ImportPreview:
        """Classify every row without changing anything."""
        if len(data) > MAX_UPLOAD_BYTES:
            raise ImportFileError(
                f"The file is larger than {MAX_UPLOAD_BYTES // 1024} kB; split it up"
            )

        text, encoding = decode_file(data)
        delimiter = detect_delimiter(text, filename)
        rows, had_header = parse_rows(text, delimiter)

        if len(rows) > MAX_ROWS:
            raise ImportFileError(
                f"The file has {len(rows)} rows; the limit is {MAX_ROWS}. Split it up"
            )

        async with session_scope(self._session_factory) as session:
            existing = set(
                (
                    await session.execute(
                        select(Target.host_or_ip).where(Target.legacy_host_id.is_not(None))
                    )
                ).scalars()
            )
            linked_host_ids = select(Target.legacy_host_id).where(
                Target.legacy_host_id.is_not(None)
            )
            existing.update(
                (
                    await session.execute(select(Host.address).where(~Host.id.in_(linked_host_ids)))
                ).scalars()
            )

        return ImportPreview(
            rows=_classify(rows, existing),
            encoding=encoding,
            delimiter=delimiter,
            had_header=had_header,
        )

    async def import_valid(self, data: bytes, filename: str) -> ImportResult:
        """Add every valid row, skipping duplicates and invalid rows."""
        preview = await self.preview(data, filename)
        accepted = [row for row in preview.rows if row.status is ImportStatus.VALID]

        imported = 0
        if accepted:
            async with session_scope(self._session_factory) as session:
                hosts = HostRepository(session)
                for row in accepted:
                    # Checked again here: another request may have added the address since the
                    # preview was made.
                    linked_hosts = select(Target.legacy_host_id).where(
                        Target.legacy_host_id.is_not(None)
                    )
                    mapped = await session.scalar(
                        select(Target.id).where(
                            Target.legacy_host_id.is_not(None),
                            Target.host_or_ip == row.address,
                        )
                    )
                    orphan = await session.scalar(
                        select(Host.id)
                        .where(Host.address == row.address, ~Host.id.in_(linked_hosts))
                        .limit(1)
                    )
                    if mapped is not None or orphan is not None:
                        continue
                    host = await hosts.add(
                        name=row.name.strip(),
                        address=row.address,
                        group_name=row.group_name,
                        notes=row.notes,
                    )
                    target = await session.scalar(
                        select(Target)
                        .where(
                            Target.host_or_ip == row.address,
                            Target.protocol == "icmp",
                            Target.legacy_host_id.is_(None),
                        )
                        .with_for_update()
                    )
                    if target is None:
                        target = Target(
                            name=row.name.strip(),
                            host_or_ip=row.address,
                            site=row.group_name,
                            notes=row.notes,
                            show_in_target_list=False,
                            legacy_host_id=host.id,
                        )
                        session.add(target)
                    else:
                        target.name = row.name.strip()
                        target.site = row.group_name
                        target.notes = row.notes
                        target.enabled = True
                        target.legacy_host_id = host.id
                    imported += 1

        if imported:
            for monitor in (self._monitor, self._target_monitor):
                if monitor is not None:
                    await monitor.reload()

        return ImportResult(
            imported=imported,
            duplicates=preview.duplicate_count,
            invalid=preview.invalid_count,
        )


def sample_csv() -> bytes:
    """The sample file the import screen offers."""
    return SAMPLE_CSV.encode("utf-8")


def _classify(rows: Sequence[ImportRow], existing: set[str]) -> list[ImportRow]:
    """Mark each row valid, duplicate or invalid, keeping the file's order."""
    seen = set(existing)
    classified: list[ImportRow] = []

    for row in rows:
        name = row.name.strip()

        if not name:
            classified.append(
                replace(row, status=ImportStatus.INVALID, reason="Enter a name for the host")
            )
            continue

        if len(name) > MAX_NAME_LENGTH:
            classified.append(
                replace(
                    row,
                    status=ImportStatus.INVALID,
                    reason=f"The name is longer than {MAX_NAME_LENGTH} characters",
                )
            )
            continue

        if row.group_name is not None and len(row.group_name) > MAX_GROUP_LENGTH:
            classified.append(
                replace(
                    row,
                    status=ImportStatus.INVALID,
                    reason=f"The group is longer than {MAX_GROUP_LENGTH} characters",
                )
            )
            continue

        if row.notes is not None and len(row.notes) > MAX_NOTES_LENGTH:
            classified.append(
                replace(
                    row,
                    status=ImportStatus.INVALID,
                    reason=f"The notes are longer than {MAX_NOTES_LENGTH} characters",
                )
            )
            continue

        try:
            address = validate_address(row.address)
        except InvalidHostError as error:
            classified.append(replace(row, status=ImportStatus.INVALID, reason=str(error)))
            continue

        if address in seen:
            classified.append(
                replace(
                    row,
                    name=name,
                    address=address,
                    status=ImportStatus.DUPLICATE,
                    reason=f"{address} is already on the list",
                )
            )
            continue

        seen.add(address)
        classified.append(replace(row, name=name, address=address, status=ImportStatus.VALID))

    return classified


def _normalise_header(cell: str) -> str:
    return " ".join(cell.strip().lower().split())


def _column_positions(header: Sequence[str]) -> dict[str, int]:
    positions: dict[str, int] = {}
    for index, cell in enumerate(header):
        canonical = ALIASES.get(cell)
        if canonical is not None and canonical not in positions:
            positions[canonical] = index
    return positions


def _default_positions() -> dict[str, int]:
    """Without a header the columns are name, address, group, notes."""
    return {NAME: 0, ADDRESS: 1, GROUP: 2, NOTES: 3}


def _cell(cells: Sequence[str], index: int | None) -> str:
    if index is None or index >= len(cells):
        return ""
    return cells[index].strip()


def _optional(value: str) -> str | None:
    return value or None


__all__ = [
    "MAX_GROUP_LENGTH",
    "MAX_NAME_LENGTH",
    "MAX_NOTES_LENGTH",
    "MAX_ROWS",
    "MAX_UPLOAD_BYTES",
    "HostImportService",
    "ImportFileError",
    "ImportPreview",
    "ImportResult",
    "ImportRow",
    "ImportStatus",
    "decode_file",
    "detect_delimiter",
    "parse_rows",
    "sample_csv",
]
