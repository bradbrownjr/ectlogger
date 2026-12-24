"""A section's monthly report, ARRL ARES Form 4 (app/teams/section_report.py)."""
import csv
import io
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app import schemas as S
from app.audit import record_event
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.routers.teams_monthly_report import _month
from app.teams import access as A
from app.teams import section_report as R
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.people import account_label
from app.utils_csv import spreadsheet_cell

router = APIRouter()
REPORT = "/{section_id}/section-report"
# The lines a section types for the month, as the team history names them.
LINES = {"positions": "Item 3, DECs and ECs appointed", "dec_callsigns": "DECs reporting",
         "activity_details": "Activity details", "comments": "Administrative and other comments"}


async def _open(db, section_id, user, month, rule, *, write=False):
    section, access = await _team_for(db, section_id, user, rule, write=write)
    instant = datetime.now(timezone.utc)
    return section, access, instant, _month(month, local_day(instant, access.team_timezone))


async def _response(db, section, access, user, month, instant):
    saved = await R.get_month(db, section.id, month)
    live = await R.build(db, section, user, access.team_timezone, month, instant, saved)
    submitted = saved is not None and saved.submitted_at is not None
    may_edit = A.may_edit_section_report(access)
    # Once submitted the page shows what was submitted, and says what has changed since.
    return dict(
        saved.snapshot if submitted else live, fingerprint=R.fingerprint(live), version=saved.version if saved else 0,
        submitted=dict(at=saved.submitted_at, by=saved.submitted_by_label) if submitted else None,
        changed=R.changed(saved.snapshot, live) if submitted else [],
        actions={"edit": may_edit and not submitted, "submit": may_edit and not submitted and live["over"],
                 "reopen": may_edit and submitted})


async def _read(db, section, access, user, month, instant):
    result = await _response(db, section, access, user, month, instant)
    A.note_support_read(db, access, user, section, "section report", rule=A.may_see_section_report)
    return result


@router.get(REPORT, response_model=S.SectionReportResponse)
async def section_report(section_id: int, db: Db, user: Viewer, month: str | None = None):
    """Form 4 for one month (2026-12): the counties' reports added up, and which
    counties are missing. Last month when left out."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_see_section_report)
    result = await _read(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.patch(REPORT, response_model=S.SectionReportResponse)
async def change_section_report(section_id: int, data: S.SectionReportEdit, db: Db, user: Viewer, month: str | None = None):
    """The lines no county's report holds. Only what is sent changes."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_edit_section_report, write=True)
    saved = await R.open_month(db, section.id, month)
    if (saved.version if saved else 0) != data.version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    changes = {key: value for key, value in data.model_dump(exclude_unset=True, exclude={"version"}).items()
               if getattr(saved, key, None) != value}
    if changes:
        saved = await R.month_row(db, section.id, month, saved)
        for key, value in changes.items():
            setattr(saved, key, value)
        saved.version += 1
        await db.flush()
        record_team_history(db, section.id, "section_report.changed", user,
                            details={"month": month, "changed": [LINES[key] for key in changes]})
    result = await _response(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.put(REPORT + "/counties", response_model=S.SectionReportResponse)
async def enter_county_report(section_id: int, data: S.SectionCountyReportEntry, db: Db, user: Viewer, month: str | None = None):
    """Type in what a county reported on ARRL's site or on paper."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_edit_section_report, write=True)
    await R.save_entry(db, section, user, month, data, instant)
    result = await _response(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.delete(REPORT + "/counties/{county_id}", response_model=S.SectionReportResponse)
async def remove_county_report(section_id: int, county_id: int, db: Db, user: Viewer,
                               version: Annotated[int, Query(ge=1)], month: str | None = None):
    """Take out what the section typed in for a county."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_edit_section_report, write=True)
    await R.remove_entry(db, section, user, month, county_id, version)
    result = await _response(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.post(REPORT + "/submit", response_model=S.SectionReportResponse)
async def submit_section_report(section_id: int, data: S.SectionReportSubmit, db: Db, user: Viewer, month: str | None = None):
    """Record that the figures were entered in Form 4, and keep them as they are
    now. Counties still missing don't stop it, once their number is confirmed."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_edit_section_report, write=True)
    saved = await R.get_month(db, section.id, month)
    if saved is not None and saved.submitted_at is not None:
        raise HTTPException(409, "This month is already marked as submitted.")
    live = await R.build(db, section, user, access.team_timezone, month, instant, saved)
    if not live["over"]:
        raise HTTPException(409, "This month isn't over yet.")
    if data.fingerprint != R.fingerprint(live):
        raise HTTPException(409, "The report changed since you opened it. Check it again, then mark it submitted.")
    if data.confirmed_missing != len(live["missing"]):
        raise HTTPException(409, f"Confirm the {len(live['missing'])} counties that haven't reported first.")
    saved = await R.month_row(db, section.id, month, saved)
    saved.snapshot, saved.submitted_at = live, instant
    saved.submitted_by_id, saved.submitted_by_label = user.id, account_label(user)
    saved.version += 1
    await db.flush()
    details = {"month": month, "missing": len(live["missing"])}
    record_team_history(db, section.id, "section_report.submitted", user, details=details)
    record_event(db, "team.section_report_submitted", user, target_type="team", target_id=section.id,
                 target_label=section.name, details=details)
    result = await _response(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.post(REPORT + "/reopen", response_model=S.SectionReportResponse)
async def reopen_section_report(section_id: int, db: Db, user: Viewer, month: str | None = None):
    """Take the submitted mark off. The page goes back to the counties' current reports."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_edit_section_report, write=True)
    saved = await R.get_month(db, section.id, month)
    if saved is None or saved.submitted_at is None:
        raise HTTPException(409, "This month is not marked as submitted.")
    saved.snapshot = saved.submitted_at = saved.submitted_by_id = saved.submitted_by_label = None
    saved.version += 1
    await db.flush()
    record_team_history(db, section.id, "section_report.reopened", user, details={"month": month})
    record_event(db, "team.section_report_reopened", user, target_type="team", target_id=section.id,
                 target_label=section.name, details={"month": month})
    result = await _response(db, section, access, user, month, instant)
    await db.commit()
    return result


@router.get(REPORT + ".csv")
async def section_report_csv(section_id: int, db: Db, user: Viewer, month: str | None = None):
    """The month as a spreadsheet, a column for each county."""
    section, access, instant, month = await _open(db, section_id, user, month, A.may_see_section_report)
    content = await _read(db, section, access, user, month, instant)
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([spreadsheet_cell(value) for value in row]
                                 for row in R.csv_rows(content, content["submitted"] is not None))
    record_team_history(db, section.id, "section_report.exported", user, details={"month": month})
    await db.commit()
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(section, f"form4-{month}-{{day}}.csv"))
