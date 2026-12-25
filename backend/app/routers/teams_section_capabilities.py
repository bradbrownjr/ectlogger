"""The section's capability grid, search and spreadsheet."""
import csv
import io

from fastapi import APIRouter, HTTPException, Response
from pydantic import ValidationError

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A, section_capabilities as C
from app.teams.maintenance import local_day
from app.teams.members import now
from app.utils_csv import spreadsheet_cell

router = APIRouter()
CAPABILITIES = "/{section_id}/capabilities"


def _search(q):
    try:
        if len(q) <= 6000:
            return S.SectionCapabilitySearch.model_validate_json(q)
    except ValidationError:
        pass
    raise HTTPException(422, "Choose listed bands, modes, a use or path, or a search switch.") from None


async def _read(db, section_id, user, q, backup_power, tested):
    rule = A.may_see_section_capabilities
    section, access = await _team_for(db, section_id, user, rule)
    if q is None:
        capabilities = C.common_capabilities(backup_power)
    else:
        search = _search(q)
        backup_power, tested = search.backup_power, search.tested
        capabilities = (C.search_capability(search),)
    data = await C.build(db, section, access, user, capabilities, backup_power=backup_power, tested=tested,
                         searching=q is not None, made_on=local_day(now(), access.team_timezone))
    A.note_support_read(db, access, user, section, "section capabilities", rule=rule)
    await db.commit()
    return section, data, backup_power, tested


@router.get(CAPABILITIES, response_model=S.SectionCapabilities)
async def section_capabilities(section_id: int, db: Db, user: Viewer, response: Response, q: str | None = None,
                               backup_power: bool = False, tested: bool = False):
    """Read the common capabilities, or one search from the JSON in q."""
    _, data, _, _ = await _read(db, section_id, user, q, backup_power, tested)
    response.headers["Cache-Control"] = "no-store"
    return data


@router.get(CAPABILITIES + ".csv")
async def section_capabilities_csv(section_id: int, db: Db, user: Viewer, q: str | None = None,
                                   backup_power: bool = False, tested: bool = False):
    """Download the same summary or search as a spreadsheet."""
    section, data, backup_power, tested = await _read(db, section_id, user, q, backup_power, tested)
    buffer = io.StringIO(newline="")
    rows = C.csv_rows(data, backup_power=backup_power, tested=tested)
    csv.writer(buffer).writerows([spreadsheet_cell(value) for value in row] for row in rows)
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(section, "capabilities-{day}.csv"))
