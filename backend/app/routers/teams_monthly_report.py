"""The team's monthly report, ARRL ARES Form 2. app/teams/monthly_report.py
works out the figures; this reads and records what people do with them."""
import csv
import io
import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app import schemas as S
from app.audit import record_event
from app.models import Team, TeamMonthlyReport, TeamMonthlySubmission, TeamReportHeader, TeamSectionLink
from app.routers.teams_core import Db, Viewer, _policy_rows, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams import monthly_report as R
from app.teams.history import record_team_history
from app.teams.maintenance import local_day
from app.teams.people import account_label
from app.teams.policy import settings_dict
from app.utils_csv import spreadsheet_cell

router = APIRouter()

REPORT = "/{team_id}/monthly-report"


def _month(text, today):
    """YYYY-MM. Last month when left out, which is the one that is due. A month
    that hasn't started has nothing to report."""
    if not text:
        text = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", text)
    if not match or int(match[1]) < 2000:
        raise HTTPException(422, "Choose a month, such as 2026-12.")
    if date(int(match[1]), int(match[2]), 1) > today:
        raise HTTPException(422, "That month hasn't started.")
    return text


async def _submission(db, team_id, month):
    """The submission that stands: not one that has since been reopened."""
    return await db.scalar(select(TeamMonthlySubmission).where(
        TeamMonthlySubmission.team_id == team_id, TeamMonthlySubmission.month == month,
        TeamMonthlySubmission.reopened_at.is_(None)))


async def _draft(db, team_id, month):
    return await db.scalar(select(TeamMonthlyReport).where(
        TeamMonthlyReport.team_id == team_id, TeamMonthlyReport.month == month))


async def _header(db, team_id):
    return await db.scalar(select(TeamReportHeader).where(TeamReportHeader.team_id == team_id))


async def _live(db, team, access, month, instant):
    """The month as the records have it now, with what people changed."""
    draft = await _draft(db, team.id, month)
    return await R.build(db, team, access.team_timezone, month, instant, await _header(db, team.id),
                         draft.edits if draft else {})


def _actions(access, content, submitted):
    """Each button, from the rule its route enforces and the month's own state."""
    return {
        "edit": A.may_edit_monthly_report(access) and not submitted,
        "submit": A.may_submit_monthly_report(access) and not submitted and content["over"],
        "reopen": A.may_submit_monthly_report(access) and submitted,
        "export_csv": A.may_see_monthly_report(access),
    }


async def _section_reading(db, team_id):
    """The section team that reads each submitted month (teams/section_report.py), or None."""
    section = await db.scalar(
        select(Team.name).join(TeamSectionLink, TeamSectionLink.section_team_id == Team.id)
        .where(TeamSectionLink.team_id == team_id, TeamSectionLink.status == "active").limit(1))
    if section is None:
        return None
    return section if settings_dict(await _policy_rows(db, team_id))["section_share.monthly_report"] else None


async def _response(db, team, access, month):
    instant = datetime.now(timezone.utc)
    live = await _live(db, team, access, month, instant)
    submission = await _submission(db, team.id, month)
    # Once submitted the page shows what was submitted, and says what has changed since.
    shown = submission.snapshot if submission else live
    return dict(
        shown, section_reads=await _section_reading(db, team.id), fingerprint=R.fingerprint(live), actions=_actions(access, live, submission is not None),
        changed=R.changed(submission.snapshot, live) if submission else [],
        submitted=dict(at=submission.submitted_at, by=submission.submitted_by_label) if submission else None)


def _log(db, team, user, event, details):
    """The site's activity log, beside the team history, as for other team changes."""
    record_event(db, event, user, target_type="team", target_id=team.id, target_label=team.name, details=details)


@router.get(REPORT, response_model=S.TeamMonthlyReportResponse)
async def monthly_report(team_id: int, db: Db, user: Viewer, month: str | None = None):
    """Form 2 for one month (2026-12) in the team's time zone; last month when
    left out. Every item with the records behind it."""
    team, access = await _team_for(db, team_id, user, A.may_see_monthly_report)
    month = _month(month, local_day(datetime.now(timezone.utc), access.team_timezone))
    return await _response(db, team, access, month)


@router.patch(REPORT, response_model=S.TeamMonthlyReportResponse)
async def change_monthly_report(team_id: int, data: S.TeamMonthlyReportEdit, db: Db, user: Viewer,
                                month: str | None = None):
    """Type over a figure or a text, fill in the header, or move an activity to
    another item. Only what is sent changes; null goes back to what ECTLogger
    works out."""
    team, access = await _team_for(db, team_id, user, A.may_edit_monthly_report, write=True)
    instant = datetime.now(timezone.utc)
    month = _month(month, local_day(instant, access.team_timezone))
    if await _submission(db, team.id, month):
        raise HTTPException(409, "This month is marked as submitted. Reopen it to change it.")
    live = await _live(db, team, access, month, instant)
    activities = {activity["key"]: activity for activity in live["activities"]}
    draft = await _draft(db, team.id, month)
    # A copy, so SQLAlchemy sees that the JSON column changed.
    edits = {name: dict((draft.edits if draft else {}).get(name, {})) for name in ("values", "texts", "placements")}
    changes = []

    def apply(store, key, value, label):
        if store.get(key) == value:
            return
        if value is None:
            store.pop(key)
        else:
            store[key] = value
        changes.append(label)

    for key, value in data.values.items():
        if value is not None and not key.startswith("hours_"):
            if value != int(value):
                raise HTTPException(422, "Counts are whole numbers.")
            value = int(value)
        item, label = R.VALUE_ITEMS[key]
        apply(edits["values"], key, value, f"Item {item}, {label}")
    for key, value in data.texts.items():
        apply(edits["texts"], key, value, R.TEXT_ITEMS[key])
    for key, placement in data.placements.items():
        activity = activities.get(key)
        if activity is None:
            raise HTTPException(422, "That activity is not in this month.")
        if placement is not None:
            if placement.row == R.NET_ROW and activity["net_id"] is None:
                raise HTTPException(422, "Only a net can be counted as a net session.")
            reason = (placement.reason or "").strip()
            if placement.row == R.OFF_ROW and not reason:
                raise HTTPException(422, "Say why it is left off the report.")
            # Choosing what ECTLogger would have chosen is not a change of its own.
            placement = (None if placement.row == activity["default_row"] and placement.row != R.OFF_ROW
                         else {"row": placement.row, "reason": reason if placement.row == R.OFF_ROW else None})
        apply(edits["placements"], key, placement, f"Where {activity['name']} is counted")

    if changes:
        if draft is None:
            db.add(TeamMonthlyReport(team_id=team.id, month=month, edits=edits, updated_at=instant,
                                     updated_by_id=user.id))
        else:
            draft.edits, draft.updated_at, draft.updated_by_id = edits, instant, user.id

    if data.header:
        header = await _header(db, team.id)
        if header is None:
            header = TeamReportHeader(team_id=team.id, updated_at=instant)
        for key, value in data.header.items():
            value = (value or "").strip() or None
            if getattr(header, key) != value:
                setattr(header, key, value)
                header.updated_at, header.updated_by_id = instant, user.id
                changes.append(R.HEADER_ITEMS[key][1])
                db.add(header)

    if changes:
        details = {"month": month, "changed": changes}
        record_team_history(db, team.id, "report.monthly_changed", user, details=details)
        _log(db, team, user, "team.report_changed", details)
        await db.commit()
    return await _response(db, team, access, month)


@router.post(REPORT + "/submit", response_model=S.TeamMonthlyReportResponse)
async def submit_monthly_report(team_id: int, data: S.TeamMonthlyReportSubmit, db: Db, user: Viewer,
                                month: str | None = None):
    """Mark the month as submitted and keep every value and its records as
    they are now. Unresolved entries do not stop it, once their number has
    been confirmed."""
    team, access = await _team_for(db, team_id, user, A.may_submit_monthly_report, write=True)
    instant = datetime.now(timezone.utc)
    month = _month(month, local_day(instant, access.team_timezone))
    if await _submission(db, team.id, month):
        raise HTTPException(409, "This month is already marked as submitted.")
    live = await _live(db, team, access, month, instant)
    if not live["over"]:
        raise HTTPException(409, "This month isn't over yet.")
    if data.fingerprint != R.fingerprint(live):
        raise HTTPException(409, "The report changed since you opened it. Check it again, then mark it submitted.")
    if data.confirmed_attention != live["attention_count"]:
        raise HTTPException(409, f"Confirm the {live['attention_count']} entries under Needs attention first.")
    db.add(TeamMonthlySubmission(
        team_id=team.id, month=month, submitted_at=instant, submitted_by_id=user.id,
        submitted_by_label=account_label(user), mapping_version=R.MAPPING_VERSION, snapshot=live))
    details = {"month": month, "unresolved": live["attention_count"]}
    record_team_history(db, team.id, "report.monthly_submitted", user, details=details)
    _log(db, team, user, "team.report_submitted", details)
    await db.commit()
    return await _response(db, team, access, month)


@router.post(REPORT + "/reopen", response_model=S.TeamMonthlyReportResponse)
async def reopen_monthly_report(team_id: int, db: Db, user: Viewer, month: str | None = None):
    """Take the submitted mark off so the month can be changed. What was
    submitted is kept."""
    team, access = await _team_for(db, team_id, user, A.may_submit_monthly_report, write=True)
    instant = datetime.now(timezone.utc)
    month = _month(month, local_day(instant, access.team_timezone))
    submission = await _submission(db, team.id, month)
    if submission is None:
        raise HTTPException(409, "This month is not marked as submitted.")
    submission.reopened_at, submission.reopened_by_id = instant, user.id
    submission.reopened_by_label = account_label(user)
    record_team_history(db, team.id, "report.monthly_reopened", user, details={"month": month})
    _log(db, team, user, "team.report_reopened", {"month": month})
    await db.commit()
    return await _response(db, team, access, month)


@router.get(REPORT + ".csv")
async def monthly_report_csv(team_id: int, db: Db, user: Viewer, month: str | None = None):
    """The month as a spreadsheet: what was submitted, or the live figures.
    Recorded in the team's history."""
    team, access = await _team_for(db, team_id, user, A.may_see_monthly_report)
    instant = datetime.now(timezone.utc)
    month = _month(month, local_day(instant, access.team_timezone))
    submission = await _submission(db, team.id, month)
    content = submission.snapshot if submission else await _live(db, team, access, month, instant)
    rows = list(R.csv_rows(content, submission is not None))
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(R.CSV_COLUMNS)
    writer.writerows([spreadsheet_cell(value) for value in row] for row in rows)
    record_team_history(db, team.id, "report.monthly_exported", user, details={"month": month, "rows": len(rows)})
    await db.commit()
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(team, f"form2-{month}-{{day}}.csv"))
