"""Team roster, member records and reviewed change requests."""
import json
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select, update

from app import schemas as S
from app.models import TeamAppointment, TeamChangeRequest, TeamFollowUp, TeamMembership, TeamUnitAssignment
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import background_check as BG
from app.teams.custom_fields import PREFIX, apply_values, load_fields, load_values, parse_value
from app.teams.fields import FIELD_GROUPS, may_write_field
from app.teams.history import record_team_history
from app.teams.constants import CONFIRMING_OUTCOMES, TEAMMATE_STAGES
from app.teams.members import (
    add_appointment, assign_number, assign_unit, bump_membership, change_proposal, change_stage,
    check_new_record_units, check_version, clear_unit_number, follow_up_response, load_member, load_roster,
    load_team_targets, member_response, new_member_record, now, profile_changes, remove_unit_assignment,
    request_response, require_member_rule, review_appointment, write_profile_fields,
)
from app.teams.review import confirm_record, period_days, review_settings, soon_days, today_utc
from app.teams.library import remove_files
from app.teams.retention import clear_contact_details, delete_training
from app.teams import training as T
from app.teams.training import START_KEY as TRAINING_START, roster_counts as training_roster_counts, roster_levels
from app.teams.units import get_team_unit

router = APIRouter()


async def _member(db, team_id, membership_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, write=write)
    member, account, profile, target = await load_member(db, team.id, membership_id, access)
    return team, access, member, account, profile, target


async def _managed(db, team_id, membership_id, user, version):
    result = await _member(db, team_id, membership_id, user, write=True)
    team, access, member, _, _, target = result
    require_member_rule(access, target, A.may_manage_member)
    check_version(member, version)
    return result


async def roster_rows(db, team, access, review=None):
    """Read and sort the visible member responses for the roster and its
    exports. review: as members.py::_record_values takes it; exports pass
    none, so a file never carries review fields."""
    records = await load_roster(db, team.id, access, review)
    def sort_key(row):
        record, _ = row
        if record.get("last_name") or record.get("first_name"):
            first, last = record.get("first_name") or "", record.get("last_name") or ""
        else:
            first, _, last = (record.get("name") or "").rpartition(" ")
        return (last.casefold(), first.casefold(), (record.get("callsign") or "").casefold())
    records.sort(key=sort_key)
    return records


@router.get("/{team_id}/roster", response_model=S.TeamRosterResponse, response_model_exclude_unset=True)
async def roster(team_id: int, db: Db, user: Viewer, training_needs: bool = False):
    """Return visible records and actions. The binder can ask for course names on rows staff can read."""
    team, access = await _team_for(db, team_id, user)
    if not A.may_see_directory(access):
        raise HTTPException(404, "Roster not found.")
    settings = await review_settings(db, team.id, extra=(TRAINING_START,))
    period = period_days(settings)
    rows = await roster_rows(db, team, access, (period, soon_days(settings), today_utc()))
    # ---------- Training counts (5.9): staff only, once the team chose its training ----------
    # A team that never chose sends no training keys at all, so its roster
    # reads exactly as before (tests/test_teams_roster_snapshot.py).
    if settings[TRAINING_START] is not None:
        # Rows the viewer reads as staff carry the keys; counts only for teammates (a former,
        # interested or external record needs no training, so it reads null).
        staff_rows = [(record, target) for record, target in rows if A.may_see_training_counts(access, target)]
        counted = [record["id"] for record, target in staff_rows if target.stage in TEAMMATE_STAGES]
        counts = await training_roster_counts(db, team.id, counted, today_utc(), soon_days(settings)) if counted else {}
        # The Task Book level (signed "recommended") on every row the viewer reads as staff.
        levels = await roster_levels(db, [record["id"] for record, _ in staff_rows]) if staff_rows else {}
        for record, _ in staff_rows:
            record["training_missing"], record["training_due_soon"] = counts.get(record["id"], (None, None))
            record["training_level"] = levels.get(record["id"])
        if training_needs and A.reads_more_than_a_teammate(access):
            readable = [(record, target) for record, target in staff_rows
                        if target.stage in TEAMMATE_STAGES and A.may_see_training_records(access, target)]
            if readable:
                reqs = await T.requirements(db, team.id)
                infos = T.course_infos(await T.own_courses(db, team.id))
                records = await T.records_for(db, [record["id"] for record, _ in readable])
                for record, _ in readable:
                    summary = T.member_summary(reqs, records.get(record["id"], []), infos,
                                               today_utc(), soon_days(settings))
                    record["training_needs"] = {key: [infos[ref].label for ref in summary[key] if ref in infos]
                                                for key in ("missing", "due_soon")}
    # ---------- Background check (teams/background_check.py): staff only, once the team asks for one ----------
    # Each row staff manage says why the record still needs a check, or null; a team that does not
    # ask sends no such key at all, so its roster reads exactly as before.
    background = await BG.load_settings(db, team.id)
    if background.required:
        today = today_utc()
        for record, target in rows:
            if A.attention_background(access, target):
                record["background_check_needed"] = BG.need(
                    record.get("background_check"), record.get("background_check_on"), target.stage, background, today)
    def same_fields_without_support(other_access):
        return A.may_see_directory(other_access) and all(
            A.member_read_groups(other_access, target) >= A.member_read_groups(access, target) for _, target in rows
        )
    await _support_read(db, access, user, team, "roster", same_fields_without_support)
    response = {"members": [record for record, _ in rows], "actions": A.team_actions(access, access.stage)}
    if access.is_roster_staff:
        response["manages_whole_team"] = access.is_team_admin or access.roster_whole_team
        response["manageable_unit_ids"] = [] if response["manages_whole_team"] else sorted(access.roster_units)
        # The review filters exist only once the team has a review period.
        if period is not None:
            response["review_period_days"] = period
    return response


@router.get("/{team_id}/me")
async def my_membership(team_id: int, db: Db, user: Viewer):
    """Return the caller's membership id and stage."""
    team, access = await _team_for(db, team_id, user)
    await _support_read(db, access, user, team, "membership", A.may_see_public_page)
    return {"membership_id": access.membership_id, "stage": access.stage}


@router.get("/{team_id}/members/{membership_id}", response_model=S.TeamMemberResponse, response_model_exclude_unset=True)
async def get_member(team_id: int, membership_id: int, db: Db, user: Viewer):
    """Return the fields, history and actions visible for one member."""
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user)
    result = await member_response(db, member, account, profile, target, access, detail=True)
    groups = A.member_read_groups(access, target)
    if A.note_support_read(db, access, user, team, "member record",
                           rule=lambda other_access: A.member_read_groups(other_access, target) >= groups):
        await db.commit()
    return result


@router.post("/{team_id}/members", status_code=201, response_model=S.TeamMemberResponse, response_model_exclude_unset=True)
async def create_member(team_id: int, data: S.TeamMemberCreate, db: Db, user: Viewer):
    """Create a roster record that has no linked account."""
    team, access = await _team_for(db, team_id, user, A.may_create_member_record, write=True)
    units = list(dict.fromkeys(data.units))
    await check_new_record_units(db, team.id, access, data.stage, units)
    member, profile = await new_member_record(
        db, team.id, user, stage=data.stage, historical_disposition=data.historical_disposition,
        historical_on=data.historical_on,
        profile_fields=data.model_dump(exclude={"stage", "units", "historical_disposition", "historical_on"}),
        unit_ids=units)
    record_team_history(db, team.id, "membership.created", user, member)
    await db.flush()
    target = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=frozenset(units))
    result = await member_response(db, member, None, profile, target, access, detail=True)
    await db.commit()
    return result


@router.patch("/{team_id}/members/{membership_id}/profile", response_model=S.TeamMemberResponse, response_model_exclude_unset=True)
async def update_profile(team_id: int, membership_id: int, data: S.TeamProfileUpdate, db: Db, user: Viewer):
    """Apply all permitted profile fields at the submitted profile version."""
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user, write=True)
    if profile is None:
        raise HTTPException(404, "Member profile not found.")
    # Refuse a caller who may change nothing on this record before anything
    # else, so an update naming no field cannot get past the field check below.
    allowed = A.member_write_groups(access, target)
    if not allowed:
        raise HTTPException(403, "You do not have permission for this member action.")
    check_version(profile, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version", "at_member_request", "custom_fields"})
    # ---------- Background check: the member's own "I sent the form" ----------
    # Staff over the record set any step (the BACKGROUND group). A member may send
    # exactly one background change, step "submitted" (with their own day as the date, if
    # they send it), from a step access.py names or an approved check that is due again,
    # while the team asks for a check; any other background field is refused below.
    background_settings = await BG.load_settings(db, team.id)
    today = today_utc()
    sent_fields = set(values) & set(BG.RECORD_FIELDS)
    if (A.BACKGROUND not in allowed and BG.STEP_FIELD in sent_fields
            and sent_fields <= {BG.STEP_FIELD, "background_check_submitted_on"} and values[BG.STEP_FIELD] == "submitted"):
        renewal_due = BG.need(profile.background_check, profile.background_check_on, target.stage,
                              background_settings, today) == "renewal"
        if A.may_mark_background_submitted(access, target, profile.background_check, background_settings.required,
                                           renewal_due):
            sent_day = values.get("background_check_submitted_on")
            if sent_day is not None and abs((sent_day - today).days) > BG.SUBMIT_DAY_SLACK_DAYS:
                raise HTTPException(422, "That date is not today.")
            # The member's day, or today (UTC). Set always: after a renewal the old date is stale.
            values["background_check_submitted_on"] = sent_day or today
            allowed = allowed | {A.BACKGROUND}
    denied = [field for field in values if field not in S.TeamProfileUpdate.model_fields
              or not may_write_field(field, allowed)]
    if member.user_id is not None:
        denied.extend(field for field in ("first_name", "last_name", "callsign", "gmrs_callsign") if field in values)
    if denied:
        raise HTTPException(403, "You cannot change these fields: " + ", ".join(sorted(set(denied))))
    for field in ("email_mode", "deployment", "participation", "background_check", "share_with_team", "share_with_section"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    # Checked by: one of this team's agencies; the one already on the record may stay if it was archived since.
    agency_id = values.get(BG.AGENCY_FIELD)
    agency_active = await BG.active_agency(db, team.id, background_settings.agency_id) is not None
    if agency_id is not None and agency_id != profile.background_check_agency_id \
            and await BG.active_agency(db, team.id, agency_id) is None:
        raise HTTPException(422, "Choose one of the team's agencies.")
    # A change of step fills the new step's date as today, and Approved the team's agency, when not given.
    values.update(BG.fill_step_defaults(profile, values, today, background_settings, agency_active))
    if values.get("email_mode") == "account" and member.user_id is None:
        raise HTTPException(400, "This member has no account.")
    if values.get("email_mode") == "account" and profile.email_mode != "account" \
            and not A.may_use_account_email(access, target):
        raise HTTPException(403, "Only the member can choose to use their sign-in address.")
    custom = await _custom_changes(db, team, member, access, target, data.custom_fields or {})
    changed = profile_changes(profile, values)
    if not changed and not custom:
        # Nothing to change: no new version, no history row, the record as it is.
        return await member_response(db, member, account, profile, target, access, detail=True)
    changed_sharing = [key for key in ("share_with_team", "share_with_section")
                       if key in values and values[key] != getattr(profile, key)]
    if changed_sharing:
        if not A.is_self(access, target) and not data.at_member_request:
            raise HTTPException(400, "Only the member can choose this, or you at their request.")
        profile.share_changed_at = now()
        profile.share_changed_by_id = user.id
        profile.share_changed_reason = "member" if A.is_self(access, target) else "member_request"
    write_profile_fields(profile, values, changed, user)
    # A change of background check step is its own history event, naming the step and nothing
    # else; its dates and agency are part of that change. A change of dates or agency alone is
    # listed by field name, like any other field.
    step_changed = BG.STEP_FIELD in changed
    if step_changed:
        record_team_history(db, team.id, "membership.background_check_changed", user, member,
                            {"step": profile.background_check})
        changed = [field for field in changed if field not in BG.RECORD_FIELDS]
    details = {"fields": sorted(changed)}
    if custom:
        existing, writes, labels = custom
        await apply_values(db, member.id, existing, writes, user)
        # Labels only, never a value (the history is read by administrators).
        details["custom_fields"] = labels
    if changed or custom:
        record_team_history(db, team.id, "membership.profile_updated", user, member, details)
    await db.flush()
    result = await member_response(db, member, account, profile, target, access, detail=True)
    await db.commit()
    return result


async def _custom_changes(db, team, member, access, target, sent):
    """The team-field part of a profile edit: ({field id: value row},
    {field id: canonical value or None}, [labels]) for the values that
    change, or None when none does. Each key must name a field this caller
    may write on the record (access.custom_field_write; never an archived
    one), and each value passes its kind's check. Null clears."""
    if not sent:
        return None
    fields = {f.key: f for f in await load_fields(db, team.id)}
    denied = sorted(PREFIX + key for key in sent
                    if key not in fields or not A.custom_field_write(access, target, fields[key]))
    if denied:
        raise HTTPException(403, "You cannot change these fields: " + ", ".join(denied))
    existing = (await load_values(db, [member.id])).get(member.id, {})
    writes, labels = {}, []
    for key, raw in sent.items():
        field = fields[key]
        try:
            value = None if raw is None else parse_value(field, raw)
        except ValueError as exc:
            raise HTTPException(422, f"{field.label}: {exc}") from exc
        row = existing.get(field.id)
        if (row.value if row is not None else None) != value:
            writes[field.id] = value
            labels.append(field.label)
    if not writes:
        return None
    return existing, writes, sorted(labels)


@router.patch("/{team_id}/members/{membership_id}/membership", response_model=S.TeamMemberResponse, response_model_exclude_unset=True)
async def update_membership(team_id: int, membership_id: int, data: S.TeamMembershipUpdate, db: Db, user: Viewer):
    """Update the stage and membership dates after staff review."""
    team, access, member, account, profile, target = await _managed(db, team_id, membership_id, user, data.version)
    await change_stage(db, member, data.model_dump(exclude_unset=True, exclude={"version"}), user, access)
    await db.flush()
    target = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=target.unit_ids)
    result = await member_response(db, member, account, profile, target, access, detail=True)
    await db.commit()
    return result


@router.post("/{team_id}/members/{membership_id}/unit-number")
async def issue_number(team_id: int, membership_id: int, data: S.TeamNumberUpdate, db: Db, user: Viewer):
    """Issue a number from the team's permanent ledger."""
    _, _, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    await assign_number(db, member, data.number, user)
    await db.commit()
    return {"unit_number": member.unit_number, "version": member.version}


@router.delete("/{team_id}/members/{membership_id}/unit-number")
async def clear_number(team_id: int, membership_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Clear the member's number while keeping its ledger entry."""
    _, _, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    clear_unit_number(db, member, user)
    await db.commit()
    return {"unit_number": None, "version": member.version}


@router.post("/{team_id}/members/{membership_id}/appointments", status_code=201)
async def create_appointment(team_id: int, membership_id: int, data: S.TeamAppointmentCreate, db: Db, user: Viewer):
    """Record an appointment, which grants no permissions."""
    _, _, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    appointment = await add_appointment(db, member, data.model_dump(exclude={"version"}), user)
    await db.commit()
    return {"id": appointment.id, "version": member.version}


@router.post("/{team_id}/members/{membership_id}/appointments/{appointment_id}/end")
async def end_appointment(team_id: int, membership_id: int, appointment_id: int, data: S.TeamAppointmentEnd,
                          db: Db, user: Viewer):
    """End an appointment without deleting it."""
    _, _, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    appointment = await db.scalar(select(TeamAppointment).where(
        TeamAppointment.id == appointment_id, TeamAppointment.membership_id == member.id))
    if appointment is None:
        raise HTTPException(404, "Appointment not found.")
    if appointment.pending_since is not None:
        raise HTTPException(409, "Approve or decline this title first.")
    if appointment.starts_on and data.ends_on < appointment.starts_on:
        raise HTTPException(422, "End date must be on or after the start date.")
    appointment.ends_on = data.ends_on
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.appointment_ended", user, member, {"appointment_id": appointment.id})
    await db.commit()
    return {"id": appointment.id, "version": member.version}


async def _review_title(team_id, membership_id, appointment_id, data, db, user, approve):
    """Approve or decline a title waiting for review (an imported one). Team
    administrators only (access.may_review_appointment), at the record's
    version. Returns {id, version}."""
    _, access, member, _, _, _ = await _member(db, team_id, membership_id, user, write=True)
    if not A.may_review_appointment(access):
        raise HTTPException(403, "Only a team administrator can review a title.")
    check_version(member, data.version)
    appointment = await db.scalar(select(TeamAppointment).where(
        TeamAppointment.id == appointment_id, TeamAppointment.membership_id == member.id))
    if appointment is None:
        raise HTTPException(404, "Appointment not found.")
    await review_appointment(db, member, appointment, approve, user)
    await db.commit()
    return {"id": appointment_id, "version": member.version}


@router.post("/{team_id}/members/{membership_id}/appointments/{appointment_id}/approve")
async def approve_appointment(team_id: int, membership_id: int, appointment_id: int, data: S.TeamVersion,
                              db: Db, user: Viewer):
    """Approve a title an import added: it is current from today."""
    return await _review_title(team_id, membership_id, appointment_id, data, db, user, True)


@router.post("/{team_id}/members/{membership_id}/appointments/{appointment_id}/decline")
async def decline_appointment(team_id: int, membership_id: int, appointment_id: int, data: S.TeamVersion,
                              db: Db, user: Viewer):
    """Decline a title an import added: it is deleted, never having been held."""
    return await _review_title(team_id, membership_id, appointment_id, data, db, user, False)


@router.post("/{team_id}/members/{membership_id}/units", status_code=201)
async def add_assignment(team_id: int, membership_id: int, data: S.TeamAssignmentCreate, db: Db, user: Viewer):
    """Assign a member to a unit within the caller's grant."""
    _, access, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    unit = await get_team_unit(db, team_id, data.unit_id)
    if unit.archived_at:
        raise HTTPException(400, "Choose an active unit.")
    scoped = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=frozenset({unit.id}))
    require_member_rule(access, scoped, A.may_manage_member)
    assignment = await assign_unit(db, member, unit, data.is_primary, user)
    await db.commit()
    return {"id": assignment.id, "version": member.version}


@router.patch("/{team_id}/members/{membership_id}/units/{assignment_id}")
async def update_assignment(team_id: int, membership_id: int, assignment_id: int, data: S.TeamAssignmentUpdate,
                            db: Db, user: Viewer):
    """Mark a unit assignment primary or not. A member has at most one primary unit."""
    _, access, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    assignment = await db.scalar(select(TeamUnitAssignment).where(
        TeamUnitAssignment.id == assignment_id, TeamUnitAssignment.membership_id == member.id))
    if assignment is None:
        raise HTTPException(404, "Unit assignment not found.")
    scoped = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=frozenset({assignment.unit_id}))
    require_member_rule(access, scoped, A.may_manage_member)
    if data.is_primary:
        await db.execute(update(TeamUnitAssignment).where(
            TeamUnitAssignment.membership_id == member.id, TeamUnitAssignment.id != assignment.id,
        ).values(is_primary=False))
    assignment.is_primary = data.is_primary
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.unit_primary_changed", user, member,
                        {"unit_id": assignment.unit_id, "is_primary": data.is_primary})
    await db.commit()
    return {"id": assignment.id, "version": member.version}


@router.delete("/{team_id}/members/{membership_id}/units/{assignment_id}")
async def remove_assignment(team_id: int, membership_id: int, assignment_id: int, data: S.TeamVersion,
                            db: Db, user: Viewer):
    """End a unit assignment within the caller's grant."""
    _, access, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    assignment = await db.scalar(select(TeamUnitAssignment).where(
        TeamUnitAssignment.id == assignment_id, TeamUnitAssignment.membership_id == member.id))
    if assignment is None:
        raise HTTPException(404, "Unit assignment not found.")
    scoped = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=frozenset({assignment.unit_id}))
    require_member_rule(access, scoped, A.may_manage_member)
    await remove_unit_assignment(db, member, assignment, user)
    await db.commit()
    return {"id": assignment.id, "version": member.version}


@router.patch("/{team_id}/members/{membership_id}/staff-note")
async def update_staff_note(team_id: int, membership_id: int, data: S.TeamNoteUpdate, db: Db, user: Viewer):
    """Save a restricted staff note. Never on one's own record."""
    _, access, member, _, profile, target = await _managed(db, team_id, membership_id, user, data.version)
    require_member_rule(access, target, A.may_write_staff_note)
    if profile is None:
        raise HTTPException(404, "Member profile not found.")
    profile.staff_note = data.staff_note
    profile.version += 1
    profile.updated_at, profile.updated_by_id = now(), user.id
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.staff_note_updated", user, member, {"fields": ["staff_note"]})
    await db.commit()
    return {"version": member.version}


@router.post("/{team_id}/members/{membership_id}/clear-contact", response_model=S.TeamMemberResponse,
             response_model_exclude_unset=True)
async def clear_contact(team_id: int, membership_id: int, data: S.TeamClearContact, db: Db, user: Viewer):
    """Remove a former member's email, phone numbers and address from the team's
    record, as the daily retention rule does. Name, callsign, dates, units and
    history stay. Nothing to clear is not an error and writes no history.
    delete_training (off unless sent, for when the member asks): also delete
    their training records, level sign-offs and certificate files; the
    history row gives the counts only, and the files go after the commit."""
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_member)
    if member.stage != "historical":
        raise HTTPException(400, "Only a former member's contact details can be removed.")
    check_version(member, data.version)
    changed = await clear_contact_details(db, member, profile, user, how="staff")
    certificates = []
    if data.delete_training:
        require_member_rule(access, target, A.may_delete_former_training)
        counts, certificates = await delete_training(db, member, user)
        changed = changed or counts["records"] > 0 or counts["levels"] > 0
    if changed:
        bump_membership(member, user)
    await db.flush()
    result = await member_response(db, member, account, profile, target, access, detail=True)
    await db.commit()
    remove_files(certificates)
    return result


# ========== CHANGE REQUESTS ==========

@router.post("/{team_id}/members/{membership_id}/change-requests", status_code=201)
async def request_change(team_id: int, membership_id: int, data: S.TeamChangeCreate, db: Db, user: Viewer):
    """Submit one reviewed change, replacing an earlier pending request for that field."""
    _, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_request_change)
    try:
        proposed = change_proposal(data.field, data.proposed)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    await db.execute(update(TeamChangeRequest).where(
        TeamChangeRequest.membership_id == member.id, TeamChangeRequest.field == data.field,
        TeamChangeRequest.status == "pending",
    ).values(status="withdrawn", decided_at=now(), decided_by_id=user.id))
    change = TeamChangeRequest(membership_id=member.id, field=data.field, proposed=json.dumps(proposed, default=str),
                               note=data.note, status="pending", requested_at=now(), requested_by_id=user.id)
    db.add(change)
    await db.flush()
    record_team_history(db, team_id, "membership.change_requested", user, member,
                        {"request_id": change.id, "field": change.field})
    await db.commit()
    return request_response(change)


@router.get("/{team_id}/change-requests")
async def list_changes(team_id: int, db: Db, user: Viewer):
    """List pending requests for records the caller can manage."""
    team, access = await _team_for(db, team_id, user, A.may_see_full_roster)
    changes = (await db.scalars(select(TeamChangeRequest).join(
        TeamMembership, TeamMembership.id == TeamChangeRequest.membership_id,
    ).where(TeamMembership.team_id == team.id, TeamChangeRequest.status == "pending"))).all()
    result = []
    visible_targets = []
    records = await load_team_targets(db, team.id) if changes else {}
    for change in changes:
        target = records[change.membership_id][3]
        if not A.member_read_groups(access, target):
            raise HTTPException(404, "Member not found.")  # as load_member would; roster staff see every record
        if A.may_see_change_request(access, target):
            result.append(request_response(change))
            visible_targets.append(target)
    def same_requests_without_support(other_access):
        return A.may_see_full_roster(other_access) and all(
            A.may_see_change_request(other_access, target) for target in visible_targets
        )
    await _support_read(db, access, user, team, "change requests", same_requests_without_support)
    return result


async def _load_change(db, team_id, membership_id, change_id, user, rule):
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user, write=True)
    # Before the request is looked up, so a refusal doesn't say whether the id exists.
    require_member_rule(access, target, rule)
    change = await db.scalar(select(TeamChangeRequest).where(
        TeamChangeRequest.id == change_id, TeamChangeRequest.membership_id == member.id))
    if change is None:
        raise HTTPException(404, "Change request not found.")
    return team, access, member, account, profile, target, change


@router.post("/{team_id}/members/{membership_id}/change-requests/{change_id}/withdraw")
async def withdraw_change(team_id: int, membership_id: int, change_id: int, db: Db, user: Viewer):
    """Withdraw the member's own pending request."""
    _, _, member, _, _, _, change = await _load_change(db, team_id, membership_id, change_id, user,
                                                       A.may_request_change)
    # A change request has no version of its own; its pending status is the guard.
    if change.status != "pending":
        raise HTTPException(409, "This request has already been decided.")
    change.status, change.decided_at, change.decided_by_id = "withdrawn", now(), user.id
    record_team_history(db, team_id, "membership.change_withdrawn", user, member, {"request_id": change.id})
    await db.commit()
    return request_response(change)


async def _decide_change(db, team_id, membership_id, change_id, data, user, approve):
    _, access, member, _, _, _, change = await _load_change(db, team_id, membership_id, change_id, user,
                                                            A.may_manage_member)
    if approve:
        # Approving writes to the record, so it needs the version the reviewer saw. A decline
        # changes only the request, which its pending status already guards.
        check_version(member, data.version)
    if change.status != "pending":
        raise HTTPException(409, "This request has already been decided.")
    if approve:
        # The stored proposal goes through the same check as on submission, so
        # approval writes only the keys the review panel shows (a request
        # saved before that check could carry more).
        try:
            proposed = change_proposal(change.field, json.loads(change.proposed))
        except ValueError as exc:
            raise HTTPException(422, "The proposed value is invalid.") from exc
        if change.field == "stage":
            await change_stage(db, member, proposed, user, access)
        elif change.field == "unit_number":
            await assign_number(db, member, proposed, user)
        else:
            await add_appointment(db, member, proposed, user)
    change.status = "approved" if approve else "declined"
    change.decided_at, change.decided_by_id = now(), user.id
    record_team_history(db, team_id, "membership.change_decided", user, member,
                        {"request_id": change.id, "status": change.status})
    await db.commit()
    return request_response(change)


@router.post("/{team_id}/members/{membership_id}/change-requests/{change_id}/approve")
async def approve_change(team_id: int, membership_id: int, change_id: int, data: S.TeamChangeDecision,
                         db: Db, user: Viewer):
    """Approve a request using the same staff edit functions."""
    return await _decide_change(db, team_id, membership_id, change_id, data, user, True)


@router.post("/{team_id}/members/{membership_id}/change-requests/{change_id}/decline")
async def decline_change(team_id: int, membership_id: int, change_id: int, db: Db, user: Viewer):
    """Decline a pending request."""
    return await _decide_change(db, team_id, membership_id, change_id, None, user, False)


@router.post("/{team_id}/members/{membership_id}/confirm")
async def confirm_member(team_id: int, membership_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Record that the member's information was confirmed: "Still correct"
    from the member, or staff on the member's behalf."""
    _, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_confirm_record)
    check_version(member, data.version)
    confirm_record(db, member, user)
    await db.commit()
    return {"last_confirmed_at": member.last_confirmed_at, "version": member.version}


@router.post("/{team_id}/members/{membership_id}/follow-ups", status_code=201, response_model=S.TeamFollowUpResult)
async def record_follow_up(team_id: int, membership_id: int, data: S.TeamFollowUpCreate, db: Db, user: Viewer):
    """Record a phone, paper or in-person follow-up on a record (5.11), at the
    record's version. Request: method, contacted_on (default today, UTC; not
    after tomorrow, UTC, so a lead ahead of UTC can still enter their own
    today), outcome, an optional note of up to 500 characters (restricted).
    An outcome of confirmed or updated also confirms the record, by this staff
    member, as the confirm route does. Response: the follow-up, the record's
    new version and its last confirmed time. Never changes the stage."""
    _, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_record_follow_up)
    check_version(member, data.version)
    today = today_utc()
    contacted_on = data.contacted_on or today
    if contacted_on > today + timedelta(days=1):
        raise HTTPException(422, "The date can't be in the future.")
    note = (data.note or "").strip() or None
    follow_up = TeamFollowUp(membership_id=member.id, method=data.method, contacted_on=contacted_on,
                             outcome=data.outcome, note=note, recorded_by_id=user.id, recorded_at=now())
    db.add(follow_up)
    await db.flush()
    # Method and outcome only: the note is restricted, and the history is read by every team administrator.
    record_team_history(db, team_id, "membership.follow_up_recorded", user, member,
                        {"method": data.method, "outcome": data.outcome})
    if data.outcome in CONFIRMING_OUTCOMES:
        confirm_record(db, member, user, via="follow_up")
    else:
        bump_membership(member, user)
    await db.commit()
    return {"follow_up": follow_up_response(follow_up, user), "version": member.version,
            "last_confirmed_at": member.last_confirmed_at}
