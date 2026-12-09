"""Team roster, member records and reviewed change requests."""
import json

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import or_, select, update

from app import schemas as S
from app.models import TeamAppointment, TeamChangeRequest, TeamMemberProfile, TeamMembership, TeamUnitAssignment
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams.fields import FIELD_GROUPS, may_write_field
from app.teams.history import record_team_history
from app.teams.members import (
    add_appointment, assign_number, bump_membership, change_proposal, change_stage, check_version, load_member,
    member_response, now, request_response, require_member_rule,
)
from app.teams.retention import clear_contact_details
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


async def roster_rows(db, team, access):
    """Read and sort the visible member responses for the roster and its exports."""
    ids = (await db.scalars(select(TeamMembership.id).where(TeamMembership.team_id == team.id))).all()
    records = []
    for member_id in ids:
        try:
            member, account, profile, target = await load_member(db, team.id, member_id, access)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        record = await member_response(db, member, account, profile, target, access)
        records.append((record, target))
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
async def roster(team_id: int, db: Db, user: Viewer):
    """Return visible records and per-record actions."""
    team, access = await _team_for(db, team_id, user)
    if not A.may_see_directory(access):
        raise HTTPException(404, "Roster not found.")
    rows = await roster_rows(db, team, access)
    def same_fields_without_support(other_access):
        return A.may_see_directory(other_access) and all(
            A.member_read_groups(other_access, target) >= A.member_read_groups(access, target) for _, target in rows
        )
    await _support_read(db, access, user, team, "roster", same_fields_without_support)
    response = {"members": [record for record, _ in rows], "actions": A.team_actions(access, access.stage)}
    if access.is_roster_staff:
        response["manages_whole_team"] = access.is_team_admin or access.roster_whole_team
        response["manageable_unit_ids"] = [] if response["manages_whole_team"] else sorted(access.roster_units)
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
    for unit_id in units:
        unit = await get_team_unit(db, team.id, unit_id)
        if unit.archived_at:
            raise HTTPException(400, "Choose an active unit.")
    target = A.MemberTarget(membership_id=0, stage=data.stage, unit_ids=frozenset(units))
    if not A.may_manage_member(access, target):
        raise HTTPException(403, "Choose a unit you manage.")
    # may_manage_member passes when any one unit is in scope. A unit-scoped
    # manager may place the record only in units they could assign it to
    # afterwards, so check each unit the way add_assignment does.
    for unit_id in units:
        scoped = A.MemberTarget(membership_id=0, stage=data.stage, unit_ids=frozenset({unit_id}))
        require_member_rule(access, scoped, A.may_manage_member)
    member = TeamMembership(team_id=team.id, stage=data.stage, stage_changed_at=now(),
                            historical_disposition=data.historical_disposition, historical_on=data.historical_on,
                            created_at=now(), created_by_id=user.id)
    db.add(member)
    await db.flush()
    fields = data.model_dump(exclude={"stage", "units", "historical_disposition", "historical_on"})
    profile = TeamMemberProfile(membership_id=member.id, email_mode="own", **fields)
    db.add(profile)
    for unit_id in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit_id, created_at=now()))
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
    values = data.model_dump(exclude_unset=True, exclude={"version", "at_member_request"})
    denied = [field for field in values if field not in S.TeamProfileUpdate.model_fields
              or not may_write_field(field, allowed)]
    if member.user_id is not None:
        denied.extend(field for field in ("first_name", "last_name", "callsign", "gmrs_callsign") if field in values)
    if denied:
        raise HTTPException(403, "You cannot change these fields: " + ", ".join(sorted(set(denied))))
    for field in ("email_mode", "deployment", "participation", "background_check", "share_with_team", "share_with_section"):
        if field in values and values[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")
    if values.get("email_mode") == "account" and member.user_id is None:
        raise HTTPException(400, "This member has no account.")
    changed = [field for field, value in values.items()
               if getattr(profile, field) != (json.dumps(value) if field == "participation" else value)]
    if not changed:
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
    for field in changed:
        value = values[field]
        setattr(profile, field, json.dumps(value) if field == "participation" else value)
    profile.version += 1
    profile.updated_at, profile.updated_by_id = now(), user.id
    record_team_history(db, team.id, "membership.profile_updated", user, member, {"fields": sorted(changed)})
    await db.flush()
    result = await member_response(db, member, account, profile, target, access, detail=True)
    await db.commit()
    return result


@router.patch("/{team_id}/members/{membership_id}/membership", response_model=S.TeamMemberResponse, response_model_exclude_unset=True)
async def update_membership(team_id: int, membership_id: int, data: S.TeamMembershipUpdate, db: Db, user: Viewer):
    """Update the stage and membership dates after staff review."""
    team, access, member, account, profile, target = await _managed(db, team_id, membership_id, user, data.version)
    await change_stage(db, member, data.model_dump(exclude_unset=True, exclude={"version"}), user)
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
    member.unit_number = None
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.unit_number_cleared", user, member)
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
    if appointment.starts_on and data.ends_on < appointment.starts_on:
        raise HTTPException(422, "End date must be on or after the start date.")
    appointment.ends_on = data.ends_on
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.appointment_ended", user, member, {"appointment_id": appointment.id})
    await db.commit()
    return {"id": appointment.id, "version": member.version}


@router.post("/{team_id}/members/{membership_id}/units", status_code=201)
async def add_assignment(team_id: int, membership_id: int, data: S.TeamAssignmentCreate, db: Db, user: Viewer):
    """Assign a member to a unit within the caller's grant."""
    _, access, member, _, _, _ = await _managed(db, team_id, membership_id, user, data.version)
    unit = await get_team_unit(db, team_id, data.unit_id)
    if unit.archived_at:
        raise HTTPException(400, "Choose an active unit.")
    scoped = A.MemberTarget(membership_id=member.id, stage=member.stage, unit_ids=frozenset({unit.id}))
    require_member_rule(access, scoped, A.may_manage_member)
    existing = await db.scalar(select(TeamUnitAssignment.id).where(
        TeamUnitAssignment.membership_id == member.id, TeamUnitAssignment.unit_id == unit.id,
        TeamUnitAssignment.ends_on.is_(None)))
    if existing:
        raise HTTPException(409, "This member is already assigned to the unit.")
    if data.is_primary:
        await db.execute(update(TeamUnitAssignment).where(
            TeamUnitAssignment.membership_id == member.id,
            or_(TeamUnitAssignment.ends_on.is_(None), TeamUnitAssignment.ends_on >= now().date()),
        ).values(is_primary=False))
    assignment = TeamUnitAssignment(membership_id=member.id, unit_id=unit.id,
                                    is_primary=data.is_primary, created_at=now())
    db.add(assignment)
    await db.flush()
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.unit_assigned", user, member, {"unit_id": unit.id})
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
    await db.delete(assignment)
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.unit_removed", user, member, {"unit_id": assignment.unit_id})
    await db.commit()
    return {"id": assignment.id, "version": member.version}


@router.patch("/{team_id}/members/{membership_id}/staff-note")
async def update_staff_note(team_id: int, membership_id: int, data: S.TeamNoteUpdate, db: Db, user: Viewer):
    """Save a restricted staff note."""
    _, _, member, _, profile, _ = await _managed(db, team_id, membership_id, user, data.version)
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
async def clear_contact(team_id: int, membership_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Remove a former member's email, phone numbers and address from the team's
    record, as the daily retention rule does. Name, callsign, dates, units and
    history stay. Nothing to clear is not an error and writes no history."""
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_member)
    if member.stage != "historical":
        raise HTTPException(400, "Only a former member's contact details can be removed.")
    check_version(member, data.version)
    if await clear_contact_details(db, member, profile, user, how="staff"):
        bump_membership(member, user)
    await db.flush()
    result = await member_response(db, member, account, profile, target, access, detail=True)
    await db.commit()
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
    for change in changes:
        _, _, _, target = await load_member(db, team.id, change.membership_id, access)
        if A.may_see_change_request(access, target):
            result.append(request_response(change))
            visible_targets.append(target)
    def same_requests_without_support(other_access):
        return A.may_see_full_roster(other_access) and all(
            A.may_see_change_request(other_access, target) for target in visible_targets
        )
    await _support_read(db, access, user, team, "change requests", same_requests_without_support)
    return result


async def _load_change(db, team_id, membership_id, change_id, user):
    team, access, member, account, profile, target = await _member(db, team_id, membership_id, user, write=True)
    change = await db.scalar(select(TeamChangeRequest).where(
        TeamChangeRequest.id == change_id, TeamChangeRequest.membership_id == member.id))
    if change is None:
        raise HTTPException(404, "Change request not found.")
    return team, access, member, account, profile, target, change


@router.post("/{team_id}/members/{membership_id}/change-requests/{change_id}/withdraw")
async def withdraw_change(team_id: int, membership_id: int, change_id: int, db: Db, user: Viewer):
    """Withdraw the member's own pending request."""
    _, access, member, _, _, target, change = await _load_change(db, team_id, membership_id, change_id, user)
    require_member_rule(access, target, A.may_request_change)
    # A change request has no version of its own; its pending status is the guard.
    if change.status != "pending":
        raise HTTPException(409, "This request has already been decided.")
    change.status, change.decided_at, change.decided_by_id = "withdrawn", now(), user.id
    record_team_history(db, team_id, "membership.change_withdrawn", user, member, {"request_id": change.id})
    await db.commit()
    return request_response(change)


async def _decide_change(db, team_id, membership_id, change_id, data, user, approve):
    _, access, member, _, _, target, change = await _load_change(db, team_id, membership_id, change_id, user)
    require_member_rule(access, target, A.may_manage_member)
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
            await change_stage(db, member, proposed, user)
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
    """Record that the member's information was confirmed."""
    _, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_confirm_record)
    check_version(member, data.version)
    member.last_confirmed_at, member.last_confirmed_by_id = now(), user.id
    bump_membership(member, user)
    record_team_history(db, team_id, "membership.confirmed", user, member)
    await db.commit()
    return {"last_confirmed_at": member.last_confirmed_at, "version": member.version}
