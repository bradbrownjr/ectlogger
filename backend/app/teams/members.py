"""Shared member loading and the staff changes used by review."""
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update

from app.audit import record_event
from app.models import (
    TeamAppointment, TeamChangeRequest, TeamFollowUp, TeamGrant, TeamIssuedItem, TeamMemberInvite, TeamMemberProfile,
    TeamMembership, TeamUnitAssignment, TeamUnitNumber, User,
)
from app.teams import access as A
from app.teams import background_check as BG
from app.teams.administrators import require_administrator
from app.teams.constants import GRANT_TEAM_ADMIN, MAX_UNIT_NUMBER, TEAMMATE_STAGES
from app.teams.custom_fields import load_fields, load_values, record_values
from app.teams.fields import APPOINTMENT_FIELDS, ASSIGNMENT_FIELDS, RESPONSE_FIELD_GROUPS
from app.teams.history import record_team_history
from app.teams.invites import invite_summary
from app.teams.texting import left_team
from app.teams.issued_items import item_response
from app.teams.people import account_label, display_callsign, display_name
from app.teams.policy import settings_dict
from app.teams.review import period_days, review_settings, review_status, soon_days, today_utc
from app.teams.equipment import equipment_response, load_equipment, used_by_map
from app.teams.stations import load_stations, station_details
from app.teams.training import account_labels
from app.teams.units import get_team_unit
from app.teams.update_requests import ask_status


UNIT_NUMBER_RANGE = f"Enter a unit number from 1 to {MAX_UNIT_NUMBER}."


def now():
    return datetime.now(timezone.utc)


def check_version(record, version):
    if record.version != version:
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")


def _is_current(row, today) -> bool:
    """A unit assignment or appointment in effect today. A title waiting for
    review (an imported one, TeamAppointment.pending_since) is not in effect."""
    if getattr(row, "pending_since", None) is not None:
        return False
    return (row.starts_on is None or row.starts_on <= today) and (row.ends_on is None or row.ends_on >= today)


def member_target(membership, profile, assignments, today):
    """The MemberTarget the access rules judge: stage, the units the record
    is in today, and the member's sharing choices."""
    return A.MemberTarget(
        membership_id=membership.id, stage=membership.stage,
        unit_ids=frozenset(a.unit_id for a in assignments if _is_current(a, today)),
        share_with_team=bool(profile and profile.share_with_team),
        share_with_section=bool(profile and profile.share_with_section),
    )


async def load_member(db, team_id, membership_id, access):
    row = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.id == membership_id)
    )).one_or_none()
    if row is None:
        raise HTTPException(404, "Member not found.")
    membership, user, profile = row
    today = now().date()
    assignments = (await db.scalars(select(TeamUnitAssignment).where(
        TeamUnitAssignment.membership_id == membership.id,
        or_(TeamUnitAssignment.starts_on.is_(None), TeamUnitAssignment.starts_on <= today),
        or_(TeamUnitAssignment.ends_on.is_(None), TeamUnitAssignment.ends_on >= today),
    ))).all()
    target = member_target(membership, profile, assignments, today)
    if not A.member_read_groups(access, target):
        raise HTTPException(404, "Member not found.")
    return membership, user, profile, target


def require_member_rule(access, target, rule):
    if not rule(access, target):
        raise HTTPException(403, "You do not have permission for this member action.")


def _record_values(membership, user, profile, target, access, appointments, assignments, latest_invite, *,
                   detail, today, stations=None, equipment=None, review=None):
    """One record as this viewer may see it, from rows already loaded:
    appointments and unit assignments in id order, and the latest invite.
    Shared by member_response (one record) and load_roster (a team's).

    review: (review period, due-soon days, UTC today) from
    teams/review.py. With no review period set the record carries no review
    fields at all, so a team that never set one sees exactly what it did
    before reviews existed (tests/test_teams_roster_snapshot.py)."""
    groups = A.member_read_groups(access, target)
    current_titles = [a.title for a in appointments if _is_current(a, today)]
    if not A.may_see_pending_titles(access, target):
        appointments = [a for a in appointments if a.pending_since is None]
    values = {
        "name": display_name(membership, user, profile),
        "first_name": profile.first_name if membership.user_id is None and profile else None,
        "last_name": profile.last_name if membership.user_id is None and profile else None,
        "callsign": display_callsign(membership, user, profile),
        "gmrs_callsign": user.gmrs_callsign if user else profile.gmrs_callsign if profile else None,
        "titles": current_titles,
        "appointments": [
            {key: getattr(appointment, key) for key, group in APPOINTMENT_FIELDS.items() if group in groups}
            for appointment in appointments
        ],
        "unit_assignments": [
            {key: getattr(assignment, key) for key, group in ASSIGNMENT_FIELDS.items() if group in groups}
            for assignment in assignments
        ],
    }
    if A.INVITE in groups and latest_invite is not None:
        values["invite"] = invite_summary(latest_invite)
    if stations is not None:
        values["stations"] = stations
    # The member's equipment list, only when they have items (nothing is added to a record without any).
    if equipment:
        values["equipment"] = equipment
    for field in RESPONSE_FIELD_GROUPS:
        if field in values:
            continue
        if hasattr(membership, field):
            values[field] = getattr(membership, field)
        elif profile is not None and hasattr(profile, field):
            values[field] = getattr(profile, field)
    if profile is not None:
        values["participation"] = json.loads(profile.participation)
        if profile.email_mode == "account":
            values["email"] = user.email if user else None
    result = {"id": membership.id, "has_account": membership.user_id is not None}
    for field, value in values.items():
        if RESPONSE_FIELD_GROUPS[field] in groups and (detail or field not in {"appointments", "profile_version"}):
            result[field] = value
    # ---------- Review (5.11): only once the team set a review period ----------
    if review is not None and review[0] is not None and A.ROSTER in groups:
        status, due_on = review_status(membership, review[0], review[1], review[2])
        result["review_status"] = status
        result["review_due_on"] = due_on
    # ---------- An unanswered ask to check the record: only while there is one ----------
    if A.may_see_review_reminders(access, target) and (asked := ask_status(membership)) is not None:
        result["update_asked_at"] = membership.update_asked_at
        result["update_ask_status"] = asked
    result["actions"] = {
        "manage": A.may_manage_member(access, target),
        "request_change": A.may_request_change(access, target),
        "confirm": A.may_confirm_record(access, target),
    }
    return result


def follow_up_response(follow_up, recorder):
    return {
        "id": follow_up.id, "method": follow_up.method, "contacted_on": follow_up.contacted_on,
        "outcome": follow_up.outcome, "note": follow_up.note, "recorded_at": follow_up.recorded_at,
        "recorded_by": account_label(recorder),
    }


async def member_response(db, membership, user, profile, target, access, *, detail=False):
    groups = A.member_read_groups(access, target)
    review = None
    if detail:
        settings = await review_settings(db, membership.team_id)
        review = (period_days(settings), soon_days(settings), today_utc())
    appointments = (await db.scalars(select(TeamAppointment).where(
        TeamAppointment.membership_id == membership.id,
    ).order_by(TeamAppointment.id))).all()
    assignments = (await db.scalars(select(TeamUnitAssignment).where(
        TeamUnitAssignment.membership_id == membership.id,
    ).order_by(TeamUnitAssignment.id))).all()
    # The member page lists the record's stations, with their combinations
    # and tests (access.may_see_stations), the items each uses, and the
    # member's own equipment list (access.may_see_member_equipment); the roster
    # never carries them.
    stations, equipment = None, None
    if detail and A.may_see_stations(access, target):
        rows = (await load_stations(db, [membership.id])).get(membership.id, [])
        by_member, by_station = await load_equipment(db, [membership.id])
        labels = await account_labels(db, [t.created_by_id for _, _, tests in rows for t in tests]
                                      + [t.reviewed_by_id for _, _, tests in rows for t in tests])
        stations = station_details(rows, by_station, labels=labels,
                                   may_change=lambda test: A.may_change_station_test(access, target, test))
        if A.may_see_member_equipment(access, target):
            used = used_by_map([row[0] for row in rows], by_station)
            serials = A.may_see_member_equipment_serials(access, target)
            equipment = [equipment_response(item, serial=serials, used_by=used.get(item.id, []))
                         for item in by_member.get(membership.id, [])]
    latest = None
    if A.INVITE in groups:
        latest = await db.scalar(select(TeamMemberInvite).where(
            TeamMemberInvite.membership_id == membership.id,
        ).order_by(TeamMemberInvite.sent_at.desc(), TeamMemberInvite.id.desc()).limit(1))
    result = _record_values(membership, user, profile, target, access, appointments, assignments, latest,
                            detail=detail, today=now().date(), stations=stations, equipment=equipment,
                            review=review)
    if detail:
        # ---------- Background check: the agency's name, and what the team's setting asks of this record ----------
        if A.BACKGROUND in groups:
            result.update(await BG.detail_for(db, membership.team_id, profile, target, access,
                                              await BG.load_settings(db, membership.team_id), today_utc()))
        # ---------- Freshness (5.11): who confirmed the record ----------
        # "the member" when the confirming account is the record's own,
        # otherwise the staff member's label (never an address).
        if A.ROSTER in groups and membership.last_confirmed_at is not None:
            by_self = membership.user_id is not None and membership.last_confirmed_by_id == membership.user_id
            result["last_confirmed_by_self"] = by_self
            if not by_self and membership.last_confirmed_by_id is not None:
                result["last_confirmed_by"] = account_label(await db.get(User, membership.last_confirmed_by_id))
        if A.may_see_review_reminders(access, target):
            result["last_review_reminder_at"] = membership.last_review_reminder_at
        if A.may_see_follow_ups(access, target):
            rows = (await db.execute(
                select(TeamFollowUp, User).outerjoin(User, User.id == TeamFollowUp.recorded_by_id)
                .where(TeamFollowUp.membership_id == membership.id)
                .order_by(TeamFollowUp.recorded_at.desc(), TeamFollowUp.id.desc())
            )).all()
            result["follow_ups"] = [follow_up_response(f, recorder) for f, recorder in rows]
        result["actions"]["follow_up"] = A.may_record_follow_up(access, target)
        # ---------- Issued items: staff over the record, and the member (no notes) ----------
        if A.may_see_issued_items(access, target):
            notes = A.may_see_issued_item_notes(access, target)
            items = (await db.scalars(select(TeamIssuedItem).where(
                TeamIssuedItem.membership_id == membership.id).order_by(TeamIssuedItem.id))).all()
            result["issued_items"] = [item_response(item, notes=notes) for item in items]
        result["actions"]["issued_items"] = A.may_manage_issued_items(access, target)
        if A.may_see_own_exercises(access, target):
            from app.teams.exercises import own_progress
            result["exercise_progress"] = await own_progress(db, access, now())
        result["actions"]["review_station_tests"] = A.may_review_station_tests(access, target)
        result["write_groups"] = sorted(A.member_write_groups(access, target))
        result["actions"]["review_titles"] = A.may_review_appointment(access)
        # A Former record that still holds training: staff may delete it when the member asks,
        # with or without contact details left to clear. Left out otherwise.
        if A.may_delete_former_training(access, target):
            from app.teams.retention import holds_training
            if await holds_training(db, membership.id):
                result["actions"]["delete_training"] = True
        # A Former record that still has contact details to clear, on it, an invite or an application.
        if membership.stage == "historical" and A.may_manage_member(access, target):
            from app.teams.retention import contact_left
            if await contact_left(db, membership, profile):
                result["actions"]["clear_contact"] = True
        # The stage choices that would switch the person's permissions on or off are an administrator's.
        if A.may_manage_member(access, target) and not A.may_manage_grants(access) \
                and await has_live_grant(db, membership.id):
            result["actions"]["stage_needs_admin"] = True
        if A.may_use_account_email(access, target):
            result["actions"]["use_account_email"] = True
        if A.may_hand_over(access):
            result["actions"]["hand_over"] = True
        if A.may_give_equipment_to_team(access, target):
            result["actions"]["give_equipment"] = True
        # The team's own fields this viewer reads here. Left out entirely when
        # there are none, so a team with no fields answers as it always has.
        fields = await load_fields(db, membership.team_id)
        if fields:
            values = (await load_values(db, [membership.id])).get(membership.id, {})
            custom = record_values(access, target, fields, values)
            if custom:
                result["custom_fields"] = custom
        if profile is not None and RESPONSE_FIELD_GROUPS["profile_version"] in groups:
            result["profile_version"] = profile.version
        if A.may_see_change_request(access, target):
            requests = (await db.scalars(select(TeamChangeRequest).where(
                TeamChangeRequest.membership_id == membership.id, TeamChangeRequest.status == "pending",
            ).order_by(TeamChangeRequest.id))).all()
            result["change_requests"] = [request_response(r) for r in requests]
    return result


async def load_team_targets(db, team_id):
    """Every record on the team with what the access rules and the roster
    need, in a fixed number of queries whatever the team's size (finding 20):
    {membership id: (membership, user, profile, target, appointments,
    assignments, latest invite)}, in membership id order. Nothing here
    decides access; callers apply member_read_groups to each target."""
    today = now().date()
    rows = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id)
        .order_by(TeamMembership.id)
    )).all()
    on_team = select(TeamMembership.id).where(TeamMembership.team_id == team_id)
    by_member = {}
    for model, store in ((TeamAppointment, "appointments"), (TeamUnitAssignment, "assignments")):
        for row in (await db.scalars(select(model).where(model.membership_id.in_(on_team)).order_by(model.id))).all():
            by_member.setdefault((store, row.membership_id), []).append(row)
    latest = {}
    for invite in (await db.scalars(select(TeamMemberInvite).where(TeamMemberInvite.membership_id.in_(on_team))
                                    .order_by(TeamMemberInvite.sent_at.desc(), TeamMemberInvite.id.desc()))).all():
        latest.setdefault(invite.membership_id, invite)
    found = {}
    for membership, user, profile in rows:
        assignments = by_member.get(("assignments", membership.id), [])
        found[membership.id] = (membership, user, profile, member_target(membership, profile, assignments, today),
                                by_member.get(("appointments", membership.id), []), assignments,
                                latest.get(membership.id))
    return found


async def load_roster(db, team_id, access, review=None):
    """[(record, target)] for every record this viewer may see, built as
    member_response builds one (detail=False), from load_team_targets.
    review: as _record_values takes it, or None for no review fields."""
    today = now().date()
    records = []
    for membership, user, profile, target, appointments, assignments, invite in (
            await load_team_targets(db, team_id)).values():
        if not A.member_read_groups(access, target):
            continue
        records.append((_record_values(membership, user, profile, target, access, appointments, assignments,
                                       invite, detail=False, today=today, review=review), target))
    return records


def request_response(request):
    return {
        "id": request.id, "membership_id": request.membership_id, "field": request.field,
        "proposed": json.loads(request.proposed), "note": request.note, "status": request.status,
        "requested_at": request.requested_at, "decided_at": request.decided_at,
    }


def bump_membership(membership, actor):
    membership.version += 1
    membership.updated_at = now()


# ========== SHARED RECORD WRITES ==========
# A hand edit (routers/teams_members.py) and a roster import
# (app/teams/imports/) write a record through these same functions, so an
# import follows the rules a hand edit does. Each adds to the caller's
# transaction; the caller checks permission and versions first.

def profile_changes(profile, values):
    """The fields in `values` whose value differs from the profile's, in
    the order given. participation is stored as JSON text."""
    return [field for field, value in values.items()
            if getattr(profile, field) != (json.dumps(value) if field == "participation" else value)]


def write_profile_fields(profile, values, fields, actor):
    """Write `fields` from `values` to the profile and take a new profile
    version. Writes no history: the caller says how the change was made."""
    for field in fields:
        value = values[field]
        setattr(profile, field, json.dumps(value) if field == "participation" else value)
    profile.version += 1
    profile.updated_at, profile.updated_by_id = now(), actor.id


async def check_new_record_units(db, team_id, access, stage, unit_ids):
    """A new record's units: each active and on this team, and each one the
    caller could assign it to afterwards. may_manage_member passes when any
    one unit is in scope, so a unit-scoped manager is checked unit by unit,
    the way add_assignment does."""
    for unit_id in unit_ids:
        unit = await get_team_unit(db, team_id, unit_id)
        if unit.archived_at:
            raise HTTPException(400, "Choose an active unit.")
    target = A.MemberTarget(membership_id=0, stage=stage, unit_ids=frozenset(unit_ids))
    if not A.may_manage_member(access, target):
        raise HTTPException(403, "Choose a unit you manage.")
    for unit_id in unit_ids:
        scoped = A.MemberTarget(membership_id=0, stage=stage, unit_ids=frozenset({unit_id}))
        require_member_rule(access, scoped, A.may_manage_member)


async def new_member_record(db, team_id, actor, *, stage, historical_disposition=None, historical_on=None,
                            joined_on=None, profile_fields=None, unit_ids=()):
    """Add a record with no account, its profile ("own" email) and its unit
    assignments. Returns (membership, profile). Writes no history: the caller
    says how the record was made."""
    member = TeamMembership(team_id=team_id, stage=stage, stage_changed_at=now(),
                            historical_disposition=historical_disposition, historical_on=historical_on,
                            joined_on=joined_on, created_at=now(), created_by_id=actor.id)
    db.add(member)
    await db.flush()
    fields = dict(profile_fields or {})
    if "participation" in fields:
        fields["participation"] = json.dumps(fields["participation"])
    profile = TeamMemberProfile(membership_id=member.id, email_mode="own", **fields)
    db.add(profile)
    for unit_id in unit_ids:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit_id, created_at=now()))
    return member, profile


async def assign_unit(db, membership, unit, is_primary, actor):
    """Put the record in a unit. The caller checks the unit is active and in
    its scope."""
    existing = await db.scalar(select(TeamUnitAssignment.id).where(
        TeamUnitAssignment.membership_id == membership.id, TeamUnitAssignment.unit_id == unit.id,
        TeamUnitAssignment.ends_on.is_(None)))
    if existing:
        raise HTTPException(409, "This member is already assigned to the unit.")
    if is_primary:
        await db.execute(update(TeamUnitAssignment).where(
            TeamUnitAssignment.membership_id == membership.id,
            or_(TeamUnitAssignment.ends_on.is_(None), TeamUnitAssignment.ends_on >= now().date()),
        ).values(is_primary=False))
    assignment = TeamUnitAssignment(membership_id=membership.id, unit_id=unit.id,
                                    is_primary=is_primary, created_at=now())
    db.add(assignment)
    await db.flush()
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.unit_assigned", actor, membership, {"unit_id": unit.id})
    return assignment


async def remove_unit_assignment(db, membership, assignment, actor):
    """Take the record out of a unit. The caller checks scope."""
    await db.delete(assignment)
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.unit_removed", actor, membership,
                        {"unit_id": assignment.unit_id})


def clear_unit_number(db, membership, actor):
    """Clear the record's number. Its ledger entry stays, so it is never reissued."""
    membership.unit_number = None
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.unit_number_cleared", actor, membership)


def live_grants(membership_ids):
    """The records among these holding a grant that has not been revoked."""
    return select(TeamGrant.membership_id).where(
        TeamGrant.membership_id.in_(membership_ids), TeamGrant.revoked_at.is_(None))


async def has_live_grant(db, membership_id) -> bool:
    return await db.scalar(live_grants([membership_id]).limit(1)) is not None


async def require_stage_rule(db, membership, stage, access, *, linking=False):
    """access.may_change_stage for the stage the record would move to. Called
    before anything is written, by every path that sets a stage. linking: the
    same change also gives the record its account."""
    old = None if linking else membership.stage
    if not A.may_change_stage(access, old, stage, await has_live_grant(db, membership.id)):
        raise HTTPException(403, A.STAGE_NEEDS_ADMIN)


async def change_stage(db, membership, values, actor, access):
    """access: the caller's, whoever the change is attributed to."""
    stage = values.get("stage", membership.stage)
    if stage is None:
        raise HTTPException(422, "Choose a member status.")
    if stage == "historical":
        disposition = values.get("historical_disposition", membership.historical_disposition)
        on = values.get("historical_on", membership.historical_on)
        if disposition is None or on is None:
            raise HTTPException(422, "Enter why they left and the date they left.")
    await require_stage_rule(db, membership, stage, access)
    if membership.stage in TEAMMATE_STAGES and stage not in TEAMMATE_STAGES:
        has_admin = await db.scalar(select(TeamGrant.id).where(
            TeamGrant.membership_id == membership.id, TeamGrant.kind == GRANT_TEAM_ADMIN,
            TeamGrant.unit_id.is_(None), TeamGrant.revoked_at.is_(None),
        ).limit(1))
        if has_admin is not None:
            await require_administrator(db, membership.team_id, excluding_member=membership.id)
        await left_team(db, membership)
    if stage != membership.stage:
        record_event(db, "team.membership_stage_changed", actor, target_type="team", target_id=membership.team_id,
                     subject_user_id=membership.user_id,
                     details={"membership_id": membership.id, "stage": [membership.stage, stage]})
        membership.stage_changed_at = now()
    membership.stage = stage
    membership.historical_disposition = values.get("historical_disposition", membership.historical_disposition) if stage == "historical" else None
    membership.historical_on = values.get("historical_on", membership.historical_on) if stage == "historical" else None
    if "joined_on" in values:
        membership.joined_on = values["joined_on"]
    if stage == "historical":
        await db.execute(update(TeamChangeRequest).where(
            TeamChangeRequest.membership_id == membership.id, TeamChangeRequest.status == "pending",
        ).values(status="withdrawn", decided_at=now(), decided_by_id=actor.id))
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.updated", actor, membership,
                        {"fields": sorted(values)})


def change_proposal(field, proposed):
    """The values a member's change request carries, checked by kind. These
    are exactly what the review panel shows and what approval writes, so a
    reviewer never approves a value they were not shown. Raises ValueError.

    - stage: the stage (a bare stage or {"stage": ...}); a historical stage
      also needs historical_disposition and historical_on, as change_stage
      does. Nothing else, so no joined date rides along.
    - title: the title only (a bare title or {"title": ...}), 1 to 60
      characters. Who appointed them and from when are staff's to record.
    - unit_number: a whole number from 1 to MAX_UNIT_NUMBER, or None to ask for the next one.
    """
    from datetime import date
    from app.teams.constants import DISPOSITIONS, STAGES
    if field == "stage":
        values = dict(proposed) if isinstance(proposed, dict) else {"stage": proposed}
        stage = values.get("stage")
        if stage not in STAGES:
            raise ValueError("Choose a listed member status.")
        historical = {"historical_disposition", "historical_on"}
        if set(values) - {"stage"} - (historical if stage == "historical" else set()):
            raise ValueError("A status request can change only the member status.")
        if stage == "historical":
            if values.get("historical_disposition") not in DISPOSITIONS or values.get("historical_on") is None:
                raise ValueError("Enter why they left and the date they left.")
            on = values["historical_on"]
            if not isinstance(on, date):
                if not isinstance(on, str):
                    raise ValueError("Enter why they left and the date they left.")
                on = date.fromisoformat(on)  # ValueError on a bad date
            values["historical_on"] = on
        return values
    if field == "title":
        values = proposed if isinstance(proposed, dict) else {"title": proposed}
        title = values.get("title")
        if set(values) != {"title"} or not isinstance(title, str) or not 1 <= len(title.strip()) <= 60:
            raise ValueError("Enter a title of up to 60 characters.")
        return {"title": title.strip()}
    if field == "unit_number":
        if proposed is not None and (type(proposed) is not int or not 1 <= proposed <= MAX_UNIT_NUMBER):
            raise ValueError(UNIT_NUMBER_RANGE)
        return proposed
    raise ValueError("Choose a listed field.")


async def assign_number(db, membership, number, actor):
    if number is None:
        highest = await db.scalar(select(func.max(TeamUnitNumber.number)).where(
            TeamUnitNumber.team_id == membership.team_id))
        if highest is None:
            from app.models import TeamPolicySetting
            rows = (await db.scalars(select(TeamPolicySetting).where(
                TeamPolicySetting.team_id == membership.team_id))).all()
            number = settings_dict(rows)["unit_number_start"]
            if number is None:
                raise HTTPException(400, "Set the first unit number in the team's settings first.")
        else:
            number = highest + 1
            if number > MAX_UNIT_NUMBER:
                raise HTTPException(409, "The last number has been issued. Enter the number to give this member.")
    if type(number) is not int or not 1 <= number <= MAX_UNIT_NUMBER:
        raise HTTPException(422, UNIT_NUMBER_RANGE)
    issued = await db.scalar(select(TeamUnitNumber.id).where(
        TeamUnitNumber.team_id == membership.team_id, TeamUnitNumber.number == number))
    if issued is not None:
        raise HTTPException(409, f"Unit {number} was issued before and is not reused.")
    db.add(TeamUnitNumber(team_id=membership.team_id, membership_id=membership.id, number=number,
                          issued_at=now(), issued_by_id=actor.id))
    membership.unit_number = number
    bump_membership(membership, actor)
    record_team_history(db, membership.team_id, "membership.unit_number_changed", actor, membership,
                        {"number": number})


async def add_appointment(db, membership, values, actor, *, pending=False):
    """Record a title. A hand-added one (staff, or an approved change
    request) is current at once; pending=True (a roster import) records it
    waiting for a team administrator's review (review_appointment)."""
    title = values["title"].strip()
    if not title or len(title) > 60:
        raise HTTPException(422, "Enter a title of up to 60 characters.")
    if values.get("unit_id") is not None:
        await get_team_unit(db, membership.team_id, values["unit_id"])
    appointment = TeamAppointment(membership_id=membership.id, title=title, unit_id=values.get("unit_id"),
                                  appointed_by=values.get("appointed_by"), starts_on=values.get("starts_on"),
                                  pending_since=now() if pending else None,
                                  created_at=now(), created_by_id=actor.id)
    db.add(appointment)
    await db.flush()
    bump_membership(membership, actor)
    details = {"appointment_id": appointment.id, "title": title}
    if pending:
        details["pending"] = True
    record_team_history(db, membership.team_id, "membership.appointment_created", actor, membership, details)
    return appointment


async def review_appointment(db, membership, appointment, approve, actor):
    """Approve or decline a title waiting for review. Approved, it is current
    from today; declined, it is deleted, since it was never held. The caller
    checks access.may_review_appointment and the record's version."""
    if appointment.pending_since is None:
        raise HTTPException(409, "This title is not waiting for review.")
    details = {"appointment_id": appointment.id, "title": appointment.title}
    if approve:
        appointment.pending_since = None
        appointment.starts_on = now().date()
        record_team_history(db, membership.team_id, "membership.appointment_approved", actor, membership, details)
    else:
        await db.delete(appointment)
        record_team_history(db, membership.team_id, "membership.appointment_declined", actor, membership, details)
    bump_membership(membership, actor)
