"""Roster CSV downloads, value-free previews, and a member's own JSON download."""
import csv
import io
import re
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.models import TeamApplication, TeamChangeRequest, TeamIssuedItem, TeamMembership, TeamServedAgency, TeamTimeEntry, TeamUnit
from app.routers.teams_applications import _response as application_response
from app.routers.teams_core import Db, SignedIn, Viewer, _load_team, _team_for
from app.routers.teams_members import roster_rows
from app.teams import access as A
from app.teams import background_check as BG
from app.teams import announcements, callouts
from app.teams import library_versions
from app.teams import open_actions
from app.teams import planned_answers
from app.teams.constants import STAGES
from app.teams.custom_fields import column_key, display, load_fields, load_team_values, load_values
from app.teams.fields import FIELD_GROUPS
from app.teams.history import record_team_history
from app.teams.issued_items import ISSUED_KINDS, KIND_LABELS as ISSUED_LABELS, export_text, is_current
from app.teams import texting
from app.teams import training as T
from app.teams.members import load_member, member_response, now, request_response
from app.teams.review import today_utc
from app.utils_csv import spreadsheet_cell

router = APIRouter()
Kind = Literal["directory", "staff"]
DEFAULTS = {
    "directory": ("name", "callsign", "titles", "unit_number", "email", "phone_cell"),
    "staff": ("name", "callsign", "stage", "units", "unit_number", "email", "phone_cell", "deployment"),
}
# An explicit list keeps internal response metadata and future private fields out of downloads.
LABELS = {
    "name": "Name", "callsign": "Callsign", "titles": "Titles", "units": "Units",
    "unit_number": "Unit number", "email": "Email", "phone_cell": "Cell phone", "phone_home": "Home phone",
    "first_name": "First name", "last_name": "Last name", "gmrs_callsign": "GMRS callsign",
    "stage": "Member status", "joined_on": "Date joined", "stage_changed_at": "Member status changed",
    "historical_on": "Date left", "last_confirmed_at": "Last confirmed",
    "last_confirmed_by_id": "Confirmed by (account ID)", "deployment": "Deployment", "participation": "Participation",
    "email_mode": "Email source", "ok_to_call": "OK to call", "ok_to_text": "OK to text",
    "address": "Street address", "town": "Town", "county": "County",
    "share_with_team": "Share with team", "share_with_section": "Share with section",
    "share_changed_at": "Sharing changed", "share_changed_by_id": "Sharing changed by (account ID)",
    "share_changed_reason": "Reason for sharing change", "skills": "Skills", "other_memberships": "Other memberships",
    "license_class": "License class", "winlink_address": "Winlink address", "packet_address": "Packet address",
    # The step, each step's date, and the agency that checked (by name). Never the form or a result.
    "background_check": "Background check", "background_check_sent_on": "Background check sent",
    "background_check_submitted_on": "Background check submitted", "background_check_on": "Background check approved",
    "background_check_agency_id": "Checked by",
}
CONTACT_COLUMNS = {"email", "phone_cell", "phone_home"}
# The column chooser's group for the team's own fields.
CUSTOM_GROUP = "team_fields"
# Issued items: one "issued:<kind>" column per kind the team has recorded,
# Full roster only, off by default (TEAM-ROSTER-DATA-POINTS.md section 2:
# they stay out of general roster exports). A team that records none is
# offered none, so its export is as it was.
ISSUED_GROUP = "issued_items"
ISSUED_PREFIX = "issued:"
# Training: one "training:<course>" column per course on the team's list,
# Full roster only, off by default, holding the newest record's date ("2026-03-04",
# "date unknown", "expired 2026-01-02"). Offered only once the team has
# chosen its training, so a team that never chose exports as it did.
TRAINING_GROUP = "training"
TRAINING_PREFIX = "training:"
# The member's Task Book level (the highest signed "recommended"), in the
# Training group, off by default, offered on a list from the ARES Task Book.
# Tasks get no column: like imports, the columns are the list's courses.
TRAINING_LEVEL = "training_level"
# A spreadsheet shows the words the roster shows, not stored codes. Same
# labels as frontend/src/utils/teams.ts (STAGE_LABELS and the rest).
YES_NO = {True: "Yes", False: "No"}
VALUE_LABELS = {
    "stage": {"interested": "Interested", "trainee": "Trainee", "active": "Active", "reserve": "Reserve",
              "historical": "Former", "external": "External"},
    "deployment": {"willing": "Willing", "unable": "Unable", "not_willing": "Not willing",
                   "conditional": "Conditional", "unknown": "Unknown"},
    "participation": {"home": "Home", "mobile": "Mobile", "field": "Field", "remote": "Remote"},
    "background_check": BG.STEP_LABELS,
    "email_mode": {"account": "Sign-in address", "own": "Team address"},
    "share_changed_reason": {"member": "Member", "member_request": "At the member's request"},
    "ok_to_call": YES_NO, "ok_to_text": YES_NO, "share_with_team": YES_NO, "share_with_section": YES_NO,
}


def _label(key, value):
    """The roster's word for a stored code; anything else as it is."""
    labels = VALUE_LABELS.get(key)
    if labels is None or value is None:
        return value
    if isinstance(value, list):
        return [labels.get(v, v) for v in value]
    return labels.get(value, value)


async def export_data(team_id: int, kind: Kind, db: Db, user: Viewer, fields: str | None = None,
                      stage: Annotated[list[str] | None, Query()] = None,
                      unit_id: Annotated[list[int] | None, Query()] = None):
    team, access = await _team_for(db, team_id, user)
    if access.is_support_admin:
        raise HTTPException(403, "Leave admin mode to download a record.")
    if not A.may_export_directory(access):
        raise HTTPException(404, "Roster not found.")
    if kind == "staff" and not A.may_export_staff_roster(access):
        raise HTTPException(403, "You do not have permission to export the full roster.")

    available = []
    for key, label in LABELS.items():
        group = FIELD_GROUPS["unit_assignments" if key == "units" else key]
        if kind == "staff" or group == A.IDENTITY or key in CONTACT_COLUMNS:
            available.append({"key": key, "label": label, "group": group})
    # The team's own fields, as "custom:<key>" columns, off by default. Only
    # those this export offers (access.custom_field_export); each cell below
    # is read through access.custom_field_export_cell.
    custom = {column_key(f): f for f in await load_fields(db, team.id) if A.custom_field_export(access, kind, f)}
    for key, field in custom.items():
        available.append({"key": key, "label": field.label, "group": CUSTOM_GROUP})
    issued = {}
    if kind == "staff" and A.may_export_staff_roster(access):
        items = (await db.scalars(select(TeamIssuedItem).join(
            TeamMembership, TeamMembership.id == TeamIssuedItem.membership_id).where(
            TeamMembership.team_id == team.id).order_by(TeamIssuedItem.id))).all()
        for item in items:
            issued.setdefault(item.membership_id, []).append(item)
        recorded = {item.kind for item in items}
        for item_kind in ISSUED_KINDS:
            if item_kind in recorded:
                available.append({"key": ISSUED_PREFIX + item_kind, "label": ISSUED_LABELS[item_kind],
                                  "group": ISSUED_GROUP})
    training_columns, training_records, training_infos, today = {}, {}, {}, today_utc()
    training_settings = await T.training_settings(db, team.id) if kind == "staff" else None
    if kind == "staff" and A.may_export_staff_roster(access) and training_settings[T.START_KEY] is not None:
        training_infos = T.course_infos(await T.own_courses(db, team.id))
        for row in await T.requirements(db, team.id):
            ref = T.course_ref(row)
            key = TRAINING_PREFIX + (ref[1] if ref[0] == "key" else f"own-{ref[1]}")
            if key not in training_columns and ref in training_infos and training_infos[ref].response["kind"] == "course":
                info = training_infos[ref]
                training_columns[key] = ref
                available.append({"key": key, "label": info.response["code"] or info.response["title"],
                                  "group": TRAINING_GROUP})
        if T.is_task_book(training_settings):
            available.append({"key": TRAINING_LEVEL, "label": "Task Book level", "group": TRAINING_GROUP})
    keys = list(dict.fromkeys(k.strip() for k in fields.split(","))) if fields is not None else list(DEFAULTS[kind])
    if set(keys) - {col["key"] for col in available}:
        raise HTTPException(422, "Choose columns available for this export.")
    if stage and set(stage) - set(STAGES):
        raise HTTPException(422, "Choose a listed member status.")

    unit_names = {}
    if "units" in keys:
        unit_names = dict((await db.execute(select(TeamUnit.id, TeamUnit.name).where(TeamUnit.team_id == team.id))).all())
    values = await load_team_values(db, team.id) if custom.keys() & set(keys) else {}
    agency_names = {}
    if BG.AGENCY_FIELD in keys:
        agency_names = dict((await db.execute(select(TeamServedAgency.id, TeamServedAgency.name).where(
            TeamServedAgency.team_id == team.id))).all())
    if training_columns.keys() & set(keys):
        training_records = await T.records_for(db, (await db.scalars(select(TeamMembership.id).where(
            TeamMembership.team_id == team.id))).all())
    training_levels = {}
    if TRAINING_LEVEL in keys:
        training_levels = await T.level_records_for(db, (await db.scalars(select(TeamMembership.id).where(
            TeamMembership.team_id == team.id))).all())
    rows = []
    for record, target in await roster_rows(db, team, access):
        directory = A.directory_groups(target)
        if kind == "directory" and not directory or kind == "staff" and not A.in_roster_scope(access, target):
            continue
        # Filtering a hidden field would disclose it through preview counts.
        if stage and record.get("stage") not in stage:
            continue
        if unit_id and ("unit_assignments" not in record or not target.unit_ids.intersection(unit_id)):
            continue
        row = []
        for key in keys:
            if key.startswith(ISSUED_PREFIX):
                # Items still out, each as "L, issued 2026-03-04"; never the note.
                out = [export_text(i) for i in issued.get(target.membership_id, [])
                       if i.kind == key[len(ISSUED_PREFIX):] and is_current(i)]
                show = out and A.may_see_issued_items(access, target)
                row.append("; ".join(out) if show else None)
                continue
            if key == TRAINING_LEVEL:
                show = A.may_see_training_levels(access, target)
                row.append(T.task_book_level(training_levels.get(target.membership_id, [])) if show else None)
                continue
            if key in training_columns:
                ref = training_columns[key]
                held = [r for r in training_records.get(target.membership_id, []) if T.course_ref(r) == ref]
                show = held and A.may_see_training_records(access, target)
                row.append(T.export_text(T.newest(held), training_infos[ref].renewal_months, today) if show else None)
                continue
            if key in custom:
                field = custom[key]
                held = values.get(target.membership_id, {}).get(field.id)
                show = held is not None and A.custom_field_export_cell(access, target, kind, field)
                row.append(display(field, held.value) if show else None)
                continue
            value = record.get(key)
            if key == "units":
                value = [unit_names[a["unit_id"]] for a in record.get("unit_assignments", [])
                         if a["unit_id"] in target.unit_ids and a["unit_id"] in unit_names]
            if key == BG.AGENCY_FIELD:
                value = agency_names.get(value)
            if kind == "directory" and key in CONTACT_COLUMNS and A.CONTACT not in directory:
                value = None
            value = _label(key, value)
            row.append(", ".join(value) if isinstance(value, list) else value)
        rows.append(row)
    labels = {**LABELS, **{key: field.label for key, field in custom.items()},
              **{col["key"]: col["label"] for col in available if col["group"] in (ISSUED_GROUP, TRAINING_GROUP)}}
    return team, kind, keys, available, rows, stage or [], unit_id or [], labels


Export = Annotated[tuple, Depends(export_data)]


@router.get("/{team_id}/roster/export/preview")
async def preview_roster(export: Export):
    """Describe the authorized export without returning values or recording a download."""
    _, _, keys, available, rows, _, _, labels = export
    return {"columns": [{"key": k, "label": labels[k]} for k in keys], "available": available, "rows": len(rows)}


def download_headers(team, suffix):
    slug = re.sub(r"[^a-z0-9]+", "-", team.name.lower()).strip("-") or f"team-{team.id}"
    day = now().astimezone(ZoneInfo("America/New_York")).date()
    return {"Content-Disposition": f'attachment; filename="{slug}-{suffix.format(day=day)}"', "Cache-Control": "no-store"}


@router.get("/{team_id}/roster/export.csv")
async def export_roster(export: Export, db: Db, user: Viewer):
    """Download the selected columns and record only the scope and row count."""
    team, kind, keys, _, rows, stage, unit_id, labels = export
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([spreadsheet_cell(labels[k]) for k in keys])
    writer.writerows([spreadsheet_cell(value) for value in row] for row in rows)
    record_team_history(db, team.id, "roster.exported", user, details={
        "kind": kind, "fields": keys, "rows": len(rows), "stage": stage, "unit_id": unit_id,
    })
    await db.commit()
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(team, kind + "-{day}.csv"))


@router.get("/{team_id}/me/export.json")
async def export_own_record(team_id: int, db: Db, user: SignedIn):
    """Download this account's own team record, including after departure from a hidden team."""
    team = await _load_team(db, team_id)
    if team is None:
        raise HTTPException(404, "Member not found.")
    access = await A.load_team_access(db, team, user)
    if access.is_support_admin:
        raise HTTPException(403, "Leave admin mode to download a record.")
    if access.membership_id is None:
        raise HTTPException(404, "Member not found.")
    member, account, profile, target = await load_member(db, team.id, access.membership_id, access)
    record = await member_response(db, member, account, profile, target, access, detail=True)
    membership_fields = {"id", "stage", "unit_number", "joined_on", "stage_changed_at", "historical_on",
                         "last_confirmed_at", "last_confirmed_by_id", "last_review_reminder_at", "update_asked_at"}
    applications = await db.scalars(select(TeamApplication).where(
        TeamApplication.team_id == team.id, TeamApplication.user_id == user.id).order_by(TeamApplication.id))
    changes = await db.scalars(select(TeamChangeRequest).where(
        TeamChangeRequest.membership_id == member.id, TeamChangeRequest.requested_by_id == user.id,
    ).order_by(TeamChangeRequest.id))
    result = {
        "membership": {k: record[k] for k in membership_fields if k in record},
        "profile": {k: record[k] for k in LABELS if k in record and k not in membership_fields
                    and k != BG.AGENCY_FIELD},
        "appointments": record.get("appointments", []), "unit_assignments": record.get("unit_assignments", []),
        "applications": [application_response(a) for a in applications],
        "change_requests": [request_response(c) for c in changes],
    }
    # The agency that checked, by name (its id means nothing outside the team).
    if record.get("background_check_agency"):
        result["profile"]["background_check_agency"] = record["background_check_agency"]
    # Every team field whose audience includes the member, archived ones too
    # (access.custom_field_in_own_download). Left out when there are none.
    own = [f for f in await load_fields(db, team.id) if A.custom_field_in_own_download(f)]
    if own:
        held = (await load_values(db, [member.id])).get(member.id, {})
        result["custom_fields"] = [
            {"key": f.key, "label": f.label, "kind": f.kind, "archived": f.archived_at is not None,
             "value": held[f.id].value if f.id in held else None,
             "display": display(f, held[f.id].value) if f.id in held else None} for f in own]
    # The member's own stations, when they have any (an empty list adds nothing).
    if record.get("stations"):
        result["stations"] = record["stations"]
    # Their own equipment, serial numbers included (it is their data; there is no staff-only note on an item).
    if record.get("equipment"):
        result["equipment"] = record["equipment"]
    # What the team issued them, without staff notes, when there is any.
    if record.get("issued_items"):
        result["issued_items"] = [{k: v for k, v in i.items() if k != "note"} for i in record["issued_items"]]
    # Their training records, without staff notes, when there are any.
    own_training = (await T.records_for(db, [member.id])).get(member.id, [])
    if own_training:
        infos = T.course_infos(await T.own_courses(db, team.id))
        result["training_records"] = [T.own_download(r, infos.get(T.course_ref(r))) for r in own_training]
        # Their certificate files, named and sized but never the bytes, when there are any.
        certificates = [T.own_certificate(r, infos.get(T.course_ref(r)))
                        for r in own_training if r.certificate_stored_name is not None]
        if certificates:
            result["training_certificates"] = certificates
    # Their Task Book level records, comments included (the member reads them), when there are any.
    own_levels = (await T.level_records_for(db, [member.id])).get(member.id, [])
    if own_levels:
        signers = await T.account_labels(db, [r.signed_by_id for r in own_levels])
        result["training_levels"] = [
            {"level": r.level, "signed_on": r.signed_on, "signed_by": signers.get(r.signed_by_id),
             "outcome": r.outcome, "comments": r.comments} for r in own_levels]
    # What the team told them, when there is any.
    own_announcements = await announcements.own_download(db, member.id)
    if own_announcements:
        result["announcements"] = own_announcements
    # Their answers to callouts, without any note, when there are any.
    own_callouts = await callouts.own_download(db, team.id, member.id)
    if own_callouts:
        result["callout_answers"] = own_callouts
    # Whether they said they were coming to planned activities, when there is any.
    own_answers = await planned_answers.own_download(db, member.id)
    if own_answers:
        result["planned_answers"] = own_answers
    # What they confirmed reading, and the open actions they have or had, when there are any.
    own_confirmations = await library_versions.own_download(db, access)
    if own_confirmations:
        result["read_and_understood"] = own_confirmations
    own_actions = await open_actions.own_download(db, team.id, member.id)
    if own_actions:
        result["open_actions"] = own_actions
    # Time they logged, when there is any.
    own_time = (await db.scalars(select(TeamTimeEntry).where(TeamTimeEntry.membership_id == member.id)
                                 .order_by(TeamTimeEntry.day, TeamTimeEntry.id))).all()
    if own_time:
        result["time_logged"] = [{name: getattr(e, name) for name in (
            "what", "purpose", "day", "started_at", "ended_at", "minutes", "travel_minutes")} for e in own_time]
    # What they agreed to about texts, when they ever have.
    own_texts = await texting.own_download(db, user.id, team.id)
    if own_texts:
        result["texts"] = own_texts
    record_team_history(db, team.id, "member.self_exported", user, member)
    await db.commit()
    return JSONResponse(jsonable_encoder(result), headers=download_headers(team, "my-record-{day}.json"))
