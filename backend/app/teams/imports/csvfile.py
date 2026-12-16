"""Reading an uploaded roster CSV (TEAM-MANAGEMENT-NOTES.md 5.11).

- UTF-8, with or without a byte order mark ("CSV UTF-8" in Excel saves one).
  Anything else is refused with a plain way to fix it, never guessed.
- Any line ending; quoted commas, quotes and multi-line cells, by Python's
  csv module (RFC 4180 rules; https://docs.python.org/3/library/csv.html).
- Nothing is evaluated: a cell starting with =, +, - or @ is text, and
  every CSV this module writes goes through app/utils_csv.py::spreadsheet_cell.
- Cells are kept as written apart from surrounding spaces, so a key or phone
  number keeps its leading zeros.
- Limits keep one upload small enough to preview: MAX_BYTES, MAX_ROWS data
  rows, MAX_COLUMNS columns, MAX_CELL characters per cell.
- Rows with every cell blank are skipped (spreadsheets save trailing empty
  rows) but still counted, so a row number is the file's own: the header
  row is row 1 (a template's marker line above it is not counted).
"""
import csv
import io
from dataclasses import dataclass, field
from typing import List, Optional

from fastapi import HTTPException

from app.teams.imports.targets import TEMPLATE_KIND, TEMPLATE_MARKER, TEMPLATE_VERSIONS

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
MAX_COLUMNS = 60
MAX_CELL = 2000


@dataclass
class ParsedFile:
    headers: List[str]
    rows: List[tuple]  # (row_number, [cell, ...]), at least one cell per header
    template_version: Optional[str] = None
    problems: dict = field(default_factory=dict)  # row_number -> message, for rows that cannot be read


def unique_headers(cells) -> List[str]:
    """Header names kept apart: a blank heading is "Column 3", and a repeated
    one is "Name (2)", "Name (3)" (compared case-insensitively)."""
    seen, result = set(), []
    for index, cell in enumerate(cells, start=1):
        name = cell.strip() or f"Column {index}"
        candidate, n = name, 1
        while candidate.casefold() in seen:
            n += 1
            candidate = f"{name} ({n})"
        seen.add(candidate.casefold())
        result.append(candidate)
    return result


def _marker(cells, kind) -> Optional[str]:
    """The template version from a marker line ("# ectlogger-teams-template
    members v1"), or None when the line is not one. Raises for a template of
    another kind or an unknown version."""
    if not cells or not cells[0].strip().startswith(TEMPLATE_MARKER) or any(c.strip() for c in cells[1:]):
        return None
    words = cells[0].strip()[len(TEMPLATE_MARKER):].split()
    if len(words) != 2 or words[0] != kind:
        raise HTTPException(422, "This file is a template for another kind of import.")
    if words[1] not in TEMPLATE_VERSIONS:
        raise HTTPException(422, "This template version is not supported. Download the current template.")
    return " ".join(words)


def parse_csv(data: bytes, kind: str = TEMPLATE_KIND) -> ParsedFile:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 2 MB. Split it into smaller files.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "Save the file as CSV UTF-8 and try again.")
    if "\x00" in text:
        raise HTTPException(422, "Save the file as CSV UTF-8 and try again.")

    # A cell longer than csv's own field limit would stop the reader; the
    # whole file is at most MAX_BYTES, so allow that and check MAX_CELL below.
    csv.field_size_limit(max(csv.field_size_limit(), MAX_BYTES + 1))
    reader = csv.reader(io.StringIO(text, newline=""))
    template_version, headers, rows, problems = None, None, [], {}
    number = 1  # the header is row 1; each record after it is the next row
    try:
        for cells in reader:
            if headers is None:
                if not any(c.strip() for c in cells):
                    continue
                if template_version is None:
                    version = _marker(cells, kind)
                    if version is not None:
                        template_version = version
                        continue
                if len(cells) > MAX_COLUMNS:
                    raise HTTPException(422, f"The file has more than {MAX_COLUMNS} columns.")
                if any(len(c.strip()) > MAX_CELL for c in cells):
                    raise HTTPException(422, f"A heading is longer than {MAX_CELL:,} characters.")
                headers = unique_headers(cells)
                continue
            number += 1
            if not any(c.strip() for c in cells):
                continue
            if len(rows) >= MAX_ROWS:
                raise HTTPException(422, f"The file has more than {MAX_ROWS:,} rows. Split it into smaller files.")
            values = [c.strip() for c in cells]
            if any(len(c) > MAX_CELL for c in values):
                raise HTTPException(422, f"A cell in row {number} is longer than {MAX_CELL:,} characters.")
            # Every cell is kept (the row's raw record); cells past the header
            # have no column to map to.
            if any(values[len(headers):]):
                problems[number] = "This row has more cells than the header row."
            values += [""] * (len(headers) - len(values))
            rows.append((number, values))
    except csv.Error:
        raise HTTPException(422, "The file could not be read as CSV. Save it as CSV UTF-8 and try again.")
    if headers is None:
        raise HTTPException(422, "The file has no header row.")
    if not rows and not (kind != TEMPLATE_KIND and template_version):
        raise HTTPException(422, "The file has no rows under the header.")
    return ParsedFile(headers=headers, rows=rows, template_version=template_version, problems=problems)
