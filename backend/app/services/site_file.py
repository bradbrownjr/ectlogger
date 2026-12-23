"""Reading an agency's site list (.xlsx or .csv) into rows of text.

Shared by the net's coverage-site import (routers/coverage_sites.py) and the
team's location import (routers/teams_locations.py). It only reads: matching
columns, choosing a type and saving all happen afterward, through each
feature's own save. The file is never stored.
"""
import asyncio
import csv
import datetime as dt
import io
import zipfile
from typing import Optional

from fastapi import HTTPException, UploadFile

from app.schemas import SiteFileResponse

# The import reads at most this much of a spreadsheet: an EMA's list is a few
# hundred rows, and the caps keep a malformed or hostile file from costing
# more than that.
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILE_ROWS = 2000
# The parts of a workbook unpack in full before its first row is read, and a
# 45 KB file can hold a million repeated strings (30 s to parse).
MAX_UNPACKED_BYTES = 4 * 1024 * 1024
MAX_FILE_COLUMNS = 40


def _cell_text(value) -> str:
    """A spreadsheet cell as text. Whole-number floats lose their ".0" (a
    capacity of 150 reads as 150), and nothing is ever evaluated."""
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    return str(value).strip()


def _read_xlsx(data: bytes, sheet: Optional[str]):
    # defusedxml must be importable: openpyxl uses it when present to refuse
    # the XML entity attacks (billion laughs, quadratic blowup) that it
    # doesn't guard against on its own. Fail closed rather than parse
    # without it.
    import defusedxml  # noqa: F401
    from openpyxl import load_workbook
    # Pictures don't count: they are never read.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(part.file_size for part in archive.infolist()
               if not part.filename.startswith("xl/media/")) > MAX_UNPACKED_BYTES:
            raise HTTPException(status_code=413, detail="That workbook is too large to read. Save the sheet you need as CSV.")
    # data_only reads the value Excel last saved, never the formula.
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        names = workbook.sheetnames
        chosen = sheet if sheet in names else names[0]
        rows, truncated = [], False
        for row in workbook[chosen].iter_rows(values_only=True):
            if len(rows) >= MAX_FILE_ROWS:
                truncated = True
                break
            rows.append([_cell_text(v) for v in row[:MAX_FILE_COLUMNS]])
        return names, chosen, rows, truncated
    finally:
        workbook.close()


def _read_csv(data: bytes):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('latin-1')
    rows, truncated = [], False
    for row in csv.reader(io.StringIO(text)):
        if len(rows) >= MAX_FILE_ROWS:
            truncated = True
            break
        rows.append([c.strip() for c in row[:MAX_FILE_COLUMNS]])
    return [], None, rows, truncated


async def read_site_upload(file: UploadFile, sheet: Optional[str]) -> SiteFileResponse:
    """The uploaded workbook or CSV as cells of text, with blank rows
    dropped. 413 over 5 MB, 400 for any other type or a file that will not
    parse."""
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="That file is over 5 MB")
    name = (file.filename or '').lower()
    try:
        if name.endswith('.xlsx') or data[:2] == b'PK':
            sheets, chosen, rows, truncated = await asyncio.to_thread(_read_xlsx, data, sheet)
        elif name.endswith('.csv') or name.endswith('.txt'):
            sheets, chosen, rows, truncated = _read_csv(data)
        else:
            raise HTTPException(status_code=400, detail="Choose an Excel workbook (.xlsx) or a CSV file")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="That file couldn't be read as a spreadsheet")
    rows = [r for r in rows if any(c for c in r)]
    return SiteFileResponse(sheets=sheets, sheet=chosen, rows=rows, truncated=truncated)
