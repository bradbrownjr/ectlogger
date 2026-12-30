"""Teams, policy settings, units, grants and section sharing."""
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app import schemas as S
from app.audit import field_changes, record_event
from app.database import get_db
from app.dependencies import get_current_user, get_current_user_optional
from app.email.team_deletion import send_deletion_notice
from app.models import (
    Net, NetStatus, NetTemplate, Team, TeamAppointment, TeamGrant, TeamHistory, TeamLibraryItem, TeamMemberProfile, TeamMembership,
    TeamMemberTag, TeamPolicySetting, TeamSectionLink, TeamTagBoard, TeamUnit, User,
)
from app.services.creation_limits import (
    TEAMS, CreationEligibilityResponse, creation_eligibility_response, require_creation_eligibility,
)
from app.teams import access as A
from app.teams import background_check as BG
from app.teams.activity import change_activity_team
from app.teams.admin_requests import close_when_given
from app.teams.administrators import administrator_addresses, require_administrator
from app.teams.constants import (
    GRANT_EQUIPMENT_MANAGER, GRANT_LIBRARY_EDITOR, GRANT_TEAM_ADMIN, MAX_UNIT_NUMBER, TEAMMATE_STAGES,
)
from app.teams.deletion import GRACE, NOTICES_PER_DAY, check_typed_name
from app.teams.decisions import list_decisions, with_decision
from app.teams.getting_started import getting_started_steps
from app.teams.history import record_team_history
from app.teams.hours import team_page_hours
from app.teams.imports.kinds import KINDS
from app.teams.locks import begin_team_write, load_team
from app.teams.members import check_version
from app.teams.people import account_label, display_callsign, display_name
from app.teams.policy import (
    CHECK_MINUTES_MAX, EXERCISE_GOAL_KEYS, EXERCISE_GOAL_MAX, REGISTER, RETENTION_DAYS_MAX, RETENTION_DAYS_MIN, RETENTION_KEYS,
    REVIEW_PERIOD_MAX, REVIEW_PERIOD_MIN, TRAINING_KEYS, settings_dict, valid_timezone,
)
from app.teams.roster_templates import published_template
from app.teams.service import create_team
from app.teams.setup import is_backup_title, setup_unfinished
from app.teams.units import check_unit_archive, get_team_unit, place_unit

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(get_current_user_optional)]
SignedIn = Annotated[User, Depends(get_current_user)]
OPEN_LINK_STATUSES = ("pending", "active")
# Background check settings that hold an id or a number, or null (teams/background_check.py).
BG_NUMBER_KEYS = (BG.AGENCY_KEY, BG.FORM_KEY, BG.RENEW_KEY)


# The team write lock lives in app/teams/locks.py, shared with the retention job.
_load_team = load_team
_begin_team_write = begin_team_write


# Set on the request's own session by seen_by_teammate.
_AS_TEAMMATE = "team_read_as_teammate"


async def seen_by_teammate(request: Request, db: Db, seen_by: Annotated[Literal["teammate"] | None, Query()] = None):
    """?seen_by=teammate on a Teams read answers as it would for a teammate
    with no grants, for a binder a leader prints to hand out. Reads only."""
    if seen_by is not None and request.method != "GET":
        raise HTTPException(400, "Only a read can be made as a teammate.")
    db.info[_AS_TEAMMATE] = seen_by is not None


async def _require_access(db, team, user, rule):
    if team is None:
        raise HTTPException(404, "Team not found.")
    access = await A.load_team_access(db, team, user)
    if db.info.get(_AS_TEAMMATE):
        if not A.may_print_binder(access):
            raise HTTPException(404, "Team not found.")
        access = A.as_teammate(access)
    # Check visibility first so a hidden team and a missing team look the same.
    if not A.may_see_public_page(access):
        raise HTTPException(404, "Team not found.")
    if not rule(access):
        raise HTTPException(403, "You do not have permission for this team action.")
    return access


async def _team_for(db, team_id, user, rule=A.may_see_public_page, *, write=False):
    lock = write and user is not None
    if lock:
        await _begin_team_write(db)
    team = await _load_team(db, team_id, lock=lock)
    return team, await _require_access(db, team, user, rule)


async def _support_read(db, access, user, team, what, rule):
    if A.note_support_read(db, access, user, team, what, rule=rule):
        await db.commit()


def _overview(team, access):
    return dict(
        id=team.id, name=team.name, callsign=team.callsign, kind=team.kind, region=team.region,
        country=team.country, programs=json.loads(team.programs), discoverable=team.discoverable,
        archived=team.archived_at is not None,
        # Kept off the public page.
        **({"delete_after": team.delete_after} if A.may_see_members_view(access) else {}),
        actions={**A.team_actions(access, access.stage), "manage_training": A.may_manage_training(access),
                 "see_tag_boards": A.may_see_tag_boards(access), "see_hours": A.may_see_hours(access),
                 "manage_tag_devices": A.may_manage_tag_devices(access),
                 "see_setup": A.may_see_setup(access), "see_decisions": A.may_see_decisions(access)},
    )


async def _member_counts(db, team_ids):
    return dict((await db.execute(
        select(TeamMembership.team_id, func.count(TeamMembership.id))
        .where(TeamMembership.team_id.in_(team_ids), TeamMembership.stage.in_(TEAMMATE_STAGES))
        .group_by(TeamMembership.team_id)
    )).all())


async def _detail(db, team, access, user):
    fields = _overview(team, access)
    fields["actions"]["see_section_calendar"] = A.may_see_section_calendar(access)
    fields["actions"]["see_exercises"] = A.may_see_exercises(access)
    fields["actions"]["see_incidents"] = A.may_see_incidents(access)
    if access.is_section_team:
        fields["actions"]["see_section_meeting_attendance"] = A.may_see_section_meeting_attendance(access)
        fields["actions"]["see_section_capabilities"] = A.may_see_section_capabilities(access)
        fields["actions"]["see_section_check_ins"] = A.may_see_section_check_ins(access)
    fields["description"] = team.description
    # Import choices belong only on a manager's team page.
    if A.may_import_any(access):
        fields["may_import_kinds"] = [kind for kind in KINDS if A.may_import_kind(access, kind)]
    if A.may_see_members_view(access):
        counts = await _member_counts(db, [team.id])
        # The team's own page only: the Teams list would work out every team's year.
        month, year = await team_page_hours(db, team.id, access.team_timezone)
        fields["stats"] = S.TeamStats(
            member_count=counts.get(team.id, 0), hours_this_month=month, hours_this_year=year,
        )
    if A.may_edit_team(access):
        fields["version"] = team.version
    if A.may_change_setup(access):
        fields["setup_unfinished"] = await setup_unfinished(db, team.id)
    if A.may_see_decisions(access):
        fields["has_decisions"] = bool((await list_decisions(db, team.id, limit=1))[0])

    section = await db.scalar(
        select(Team).join(TeamSectionLink, TeamSectionLink.section_team_id == Team.id)
        .where(TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active")
    )
    if section is not None:
        # A public county page must never disclose a hidden section.
        section_access = await A.load_team_access(db, section, user)
        if A.may_see_public_page(section_access):
            fields["section"] = S.TeamIdentity(id=section.id, name=section.name)
            A.note_support_read(db, section_access, user, section, "linked section", rule=A.may_see_public_page)
    # The team's own pending or active link, so whoever may request or end it can
    # see it after a reload. They chose the section, so its name is no disclosure.
    if A.may_link_section(access):
        link = await _open_link(db, team.id)
        if link is not None:
            linked = await db.get(Team, link.section_team_id)
            fields["section_link"] = S.TeamOwnSectionLink(
                id=link.id, version=link.version, section_team_id=link.section_team_id, name=linked.name, status=link.status,
                requested_at=link.requested_at, accepted_at=link.accepted_at,
            )
    return S.TeamDetail(**fields)


# ========== TEAM PAGES ==========

@router.get("", response_model=S.TeamList)
async def list_teams(db: Db, user: Viewer):
    """List visible memberships and discoverable teams with their action flags."""
    mine = TeamMembership.user_id == user.id if user is not None else false()
    rows = (await db.execute(
        select(Team, TeamMembership).outerjoin(TeamMembership, and_(TeamMembership.team_id == Team.id, mine))
        .where(or_(and_(Team.discoverable.is_(True), Team.archived_at.is_(None)),
                   TeamMembership.stage != "external"))
        .order_by(func.lower(Team.name), Team.id)
    )).all()

    my_teams, other_teams = [], []
    counts = await _member_counts(db, [team.id for team, _ in rows])
    for team, membership in rows:
        access = await A.load_team_access(db, team, user, membership=membership)
        # Support can open a hidden team by id. Discovery never uses that access.
        if not A.may_see_public_page(replace(access, is_support_admin=False)):
            continue
        fields = _overview(team, access)
        fields["member_count"] = counts.get(team.id, 0)
        if access.stage is not None and access.stage != "external":
            my_teams.append(S.MyTeamListItem(**fields, stage=access.stage))
        elif team.discoverable and team.archived_at is None:
            other_teams.append(S.TeamListItem(**fields))
    # No support-read entry here: the list shows only what any visitor sees,
    # and logging it would add a row per team every time an admin opens Teams.
    return S.TeamList(my_teams=my_teams, other_teams=other_teams)


@router.post("", response_model=S.TeamDetail, response_model_exclude_unset=True, status_code=201)
async def add_team(data: S.TeamCreate, db: Db, user: SignedIn):
    """Create a hidden team with its settings and its first administrator."""
    # The anti-spam limits schedules have (services/creation_limits.py).
    await require_creation_eligibility(db, user, TEAMS)
    team = await create_team(db, user, **data.model_dump())
    record_event(db, "team.created", user, target_type="team", target_id=team.id, target_label=team.name)
    await db.flush()
    access = await A.load_team_access(db, team, user)
    response = await _detail(db, team, access, user)
    await db.commit()
    return response


@router.get("/eligibility", response_model=CreationEligibilityResponse)
async def get_team_eligibility(db: Db, user: SignedIn):
    """Whether the signed-in user may start a team right now, asked when Start a
    team opens so a refusal comes before the form is filled in. The same check
    add_team makes on save. Response: { eligible, message, code }."""
    return await creation_eligibility_response(db, user, TEAMS)


@router.get("/linkable", response_model=list[S.TeamIdentity])
async def linkable_teams(db: Db, user: SignedIn):
    """Return the team's id and name for each choice in the activity picker."""
    return list((await A.activity_team_identities(db, user)).values())


@router.get("/{team_id}/linked", response_model=S.TeamLinkedActivity)
async def linked_activity(team_id: int, db: Db, user: Viewer):
    """Return the team's schedules, twenty most recent nets, and unlink permission.
    Someone outside the team sees no drafts, and a cancelled net only until its date has passed."""
    team, access = await _team_for(db, team_id, user)
    shown = []
    if not A.may_see_members_view(access):
        today = datetime.now(ZoneInfo(access.team_timezone)).replace(hour=0, minute=0, second=0, microsecond=0)
        shown = [Net.status != NetStatus.DRAFT,
                 or_(Net.status != NetStatus.CANCELLED, Net.scheduled_start_time >= today.astimezone(timezone.utc))]
    schedules = await db.execute(
        select(NetTemplate.id, NetTemplate.name, NetTemplate.is_active, NetTemplate.team_only)
        .where(NetTemplate.team_id == team_id).order_by(func.lower(NetTemplate.name), NetTemplate.id)
    )
    nets = await db.execute(
        select(Net.id, Net.name, Net.status, Net.scheduled_start_time, Net.started_at, Net.team_only)
        .where(Net.team_id == team_id, *shown)
        .order_by(func.coalesce(Net.started_at, Net.scheduled_start_time, Net.created_at).desc(), Net.id.desc())
        .limit(20)
    )
    await _support_read(db, access, user, team, "linked activity", A.may_see_public_page)
    return S.TeamLinkedActivity(schedules=schedules.mappings().all(), nets=nets.mappings().all(),
                                may_unlink=A.may_link_activity(access))


@router.delete("/{team_id}/linked/{kind}/{id}", status_code=204)
async def unlink_activity(team_id: int, kind: Literal["net", "schedule"], id: int, db: Db, user: Viewer):
    """Clear only this team's link to the named net or schedule. 409 while it is team only."""
    await _team_for(db, team_id, user, A.may_link_activity, write=True)
    model = Net if kind == "net" else NetTemplate
    activity = await db.scalar(select(model).where(model.id == id, model.team_id == team_id)
                               .execution_options(populate_existing=True))
    if activity is None:
        raise HTTPException(404, "Linked activity not found.")
    await change_activity_team(db, activity, None, user, team_side=True)
    await db.commit()
    return Response(status_code=204)


@router.get("/{team_id}", response_model=S.TeamDetail, response_model_exclude_unset=True)
async def get_team(team_id: int, db: Db, user: Viewer):
    """Return the public team page and any fields the viewer may see."""
    team, access = await _team_for(db, team_id, user)
    response = await _detail(db, team, access, user)
    A.note_support_read(db, access, user, team, "team page", rule=A.may_see_members_view)
    await db.commit()
    return response


@router.patch("/{team_id}", response_model=S.TeamDetail, response_model_exclude_unset=True)
async def update_team(team_id: int, data: S.TeamUpdate, db: Db, user: Viewer):
    """Save supplied fields if the submitted team version is still current."""
    team, _ = await _team_for(db, team_id, user, A.may_edit_team, write=True)
    check_version(team, data.version)

    values = data.model_dump(exclude_unset=True, exclude={"version"})
    changes = field_changes(team, values, values)
    if "programs" in values:
        values["programs"] = json.dumps(values["programs"])
    for field, value in values.items():
        setattr(team, field, value)
    team.version += 1
    team.updated_at = datetime.now(timezone.utc)
    record_team_history(db, team.id, "team.updated", user, details={"changes": changes})
    await db.flush()
    access = await A.load_team_access(db, team, user)
    response = await _detail(db, team, access, user)
    await db.commit()
    return response


async def _refuse_open_activities(db, team_id):
    """Nobody can be tagged out of an archived team's activity and nobody is
    emailed about it, so whoever is still in would stay in unseen."""
    rows = (await db.execute(
        select(TeamTagBoard.name, func.count(TeamMemberTag.id))
        .outerjoin(TeamMemberTag, (TeamMemberTag.board_id == TeamTagBoard.id) & TeamMemberTag.voided_at.is_(None)
                   & TeamMemberTag.state.in_(("en_route", "in")))
        .where(TeamTagBoard.team_id == team_id, TeamTagBoard.closed_at.is_(None))
        .group_by(TeamTagBoard.id, TeamTagBoard.name).order_by(TeamTagBoard.id))).all()
    if rows:
        listed = ", ".join(f"{name} ({f'{count} still in or en route' if count else 'no one is in'})" for name, count in rows)
        raise HTTPException(409, f"Close {'this activity' if len(rows) == 1 else 'these activities'} first: {listed}.")


async def _set_archived(db, team_id, user, version, *, archived):
    team, _ = await _team_for(db, team_id, user, A.may_edit_team, write=True)
    check_version(team, version)
    if archived != (team.archived_at is not None):
        if archived:
            await _refuse_open_activities(db, team.id)
        now = datetime.now(timezone.utc)
        team.archived_at = now if archived else None
        if not archived:
            team.delete_after = None
        team.updated_at = now
        team.version += 1
        if archived:
            action = "team.archived"
            record_event(db, "team.archived", user, target_type="team", target_id=team.id, target_label=team.name)
        else:
            action = "team.restored"
            record_event(db, "team.restored", user, target_type="team", target_id=team.id, target_label=team.name)
        record_team_history(db, team.id, action, user)
        await db.flush()
    access = await A.load_team_access(db, team, user)
    response = await _detail(db, team, access, user)
    await db.commit()
    return response


@router.post("/{team_id}/archive", response_model=S.TeamDetail, response_model_exclude_unset=True)
async def archive_team(team_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Archive a team and return its updated page."""
    return await _set_archived(db, team_id, user, data.version, archived=True)


@router.post("/{team_id}/restore", response_model=S.TeamDetail, response_model_exclude_unset=True)
async def restore_team(team_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Restore an archived team and return its updated page."""
    return await _set_archived(db, team_id, user, data.version, archived=False)


@router.post("/{team_id}/delete", response_model=S.TeamDetail, response_model_exclude_unset=True)
async def delete_team(team_id: int, data: S.TeamDeletion, db: Db, user: Viewer, background: BackgroundTasks):
    """Archive the team and set it to be deleted after the grace period. Restore undoes both.
    Every administrator is emailed, so one of them can't do it unseen."""
    team, _ = await _team_for(db, team_id, user, A.may_delete_team, write=True)
    check_version(team, data.version)
    check_typed_name(team, data.name)
    addresses = []
    if team.delete_after is None:
        if team.archived_at is None:
            await _refuse_open_activities(db, team.id)
        now = datetime.now(timezone.utc)
        team.archived_at = team.archived_at or now
        team.delete_after = now + GRACE
        team.updated_at = now
        team.version += 1
        record_event(db, "team.deletion_scheduled", user, target_type="team", target_id=team.id, target_label=team.name)
        record_team_history(db, team.id, "team.deletion_scheduled", user)
        await db.flush()
        # Restoring and deleting again and again would email them each time.
        asked = await db.scalar(select(func.count(TeamHistory.id)).where(
            TeamHistory.team_id == team.id, TeamHistory.action == "team.deletion_scheduled",
            TeamHistory.created_at >= now - timedelta(days=1)))
        if asked <= NOTICES_PER_DAY:
            addresses = [address async for address, _ in administrator_addresses(db, team.id)]
    access = await A.load_team_access(db, team, user)
    response = await _detail(db, team, access, user)
    name, delete_after = team.name, team.delete_after
    await db.commit()
    for address in addresses:
        background.add_task(send_deletion_notice, address, team_id, name, account_label(user), delete_after)
    return response


# ========== SETTINGS ==========

async def _policy_rows(db, team_id):
    return (await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team_id))).all()


def _setting_response(entry, row, access):
    return S.TeamSettingResponse(
        version=row.version if row is not None else 1, key=entry.key, label=entry.label, governs=entry.governs,
        value=json.loads(row.value) if row is not None else entry.default,
        default=json.loads(row.default_value) if row is not None else entry.default,
        changed_at=row.changed_at if row is not None else None,
        may_change=A.may_change_setting(access, entry) and entry.key not in TRAINING_KEYS,
    )


@router.get("/{team_id}/settings", response_model=list[S.TeamSettingResponse])
async def get_settings(team_id: int, db: Db, user: Viewer):
    """Return the policy register, including each setting's saved default."""
    team, access = await _team_for(db, team_id, user, A.may_see_members_view)
    rows = {row.key: row for row in await _policy_rows(db, team.id)}
    await _support_read(db, access, user, team, "settings", A.may_see_members_view)
    return [_setting_response(entry, rows.get(entry.key), access) for entry in REGISTER.values()]


@router.put("/{team_id}/settings/{key}", response_model=S.TeamSettingResponse)
async def set_setting(team_id: int, key: str, data: S.TeamSettingUpdate, db: Db, user: Viewer):
    """Set one registered policy value and record the old and new values,
    with the optional reason for the decision log."""
    team, access = await _team_for(db, team_id, user, A.may_change_settings, write=True)
    entry = REGISTER.get(key)
    if entry is None:
        raise HTTPException(404, "Setting not found.")
    if not A.may_change_setting(access, entry):
        raise HTTPException(403, "You do not have permission to change this setting.")
    if key in TRAINING_KEYS:
        # Choosing a starting point also replaces the course list (routers/teams_training.py).
        raise HTTPException(409, "Choose training courses on Manage > Training.")

    row = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key,
    ))
    if row is None:
        # An unseeded register entry is shown at its initial version.
        row = TeamPolicySetting(team_id=team.id, key=key, version=1, default_value=json.dumps(entry.default),
                                value=json.dumps(entry.default))
        db.add(row)
    check_version(row, data.version)
    default = json.loads(row.default_value)
    value = data.value
    valid = type(value) is type(default)
    if key in ("unit_number_start", "review_period_days", "tag_board.roster_template", *BG_NUMBER_KEYS) \
            or key in RETENTION_KEYS or key in EXERCISE_GOAL_KEYS:
        # null means keep (retention) or not set (unit_number_start, the exercise goals, and
        # review_period_days: records are not reviewed; the background check's
        # agency, form and renewal). bool is not a number here.
        valid = value is None or type(value) is int
    elif isinstance(default, list):
        valid = isinstance(value, list) and all(isinstance(item, str) for item in value)
    if not valid:
        raise HTTPException(422, "Use the same value type as the setting's default.")
    in_range = (
        (key != "needs_attention_days" or 1 <= value <= 365)
        and (key != "tag_board.who_may_open" or value in ("members", "staff"))
        and (key != "tag_board.check_minutes" or 0 <= value <= CHECK_MINUTES_MAX)
        and (key != "unit_number_start" or value is None or 1 <= value <= MAX_UNIT_NUMBER)
        and (key != "review_period_days" or value is None or REVIEW_PERIOD_MIN <= value <= REVIEW_PERIOD_MAX)
        and (key != BG.RENEW_KEY or value is None or BG.RENEW_MONTHS_MIN <= value <= BG.RENEW_MONTHS_MAX)
        and (key not in EXERCISE_GOAL_KEYS or value is None or 1 <= value <= EXERCISE_GOAL_MAX)
        and (key not in RETENTION_KEYS or value is None or RETENTION_DAYS_MIN <= value <= RETENTION_DAYS_MAX)
        and (key != "unit_level_names" or
             (1 <= len(value) <= 6 and all(name.strip() and len(name) <= 60 for name in value)))
        and (key not in ("doctrine_profile", "unit_number_label") or len(value) <= 60)
    )
    if not in_range:
        raise HTTPException(422, "Value is outside the allowed range.")
    if key == "unit_level_names":
        # A policy change cannot strand an open unit beyond the last level.
        too_deep = select(TeamUnit.id).where(
            TeamUnit.team_id == team.id, TeamUnit.archived_at.is_(None), TeamUnit.level >= len(value),
        ).limit(1)
        if await db.scalar(too_deep) is not None:
            raise HTTPException(409, "Move or archive the units at those levels first.")

    if key == "binder.paper_size" and value not in ("letter", "a4"):
        raise HTTPException(422, "Choose Letter or A4.")
    if key == "timezone" and not valid_timezone(value):
        raise HTTPException(422, "Choose a valid time zone.")

    if key == "tag_board.roster_template" and value is not None \
            and await published_template(db, team.id, value) is None:
        raise HTTPException(422, "Choose one of the team's published layouts.")
    if key == BG.AGENCY_KEY and value is not None and await BG.active_agency(db, team.id, value) is None:
        raise HTTPException(422, "Choose one of the team's agencies.")
    if key == BG.FORM_KEY and value is not None:
        # Members download it from the library, so it must be one they can read.
        form = await db.get(TeamLibraryItem, value)
        if form is None or form.team_id != team.id or form.status != "adopted" or form.visibility == "staff":
            raise HTTPException(422, "Choose an adopted library item that members can read.")

    row.version += 1
    previous = json.loads(row.value)
    row.value = json.dumps(value)
    row.changed_at = datetime.now(timezone.utc)
    row.changed_by_id = user.id
    details = with_decision({"changes": {key: [previous, value]}}, team, key, data.reason)
    record_team_history(db, team.id, "team.setting_changed", user, details=details)
    await db.commit()
    return _setting_response(entry, row, access)


# ========== GETTING STARTED ==========

@router.get("/{team_id}/getting-started", response_model=S.TeamGettingStarted)
async def get_getting_started(team_id: int, db: Db, user: Viewer):
    """The administrator's setup checklist, computed from the team's records."""
    team, access = await _team_for(db, team_id, user, A.may_see_getting_started)
    return S.TeamGettingStarted(steps=await getting_started_steps(
        db, team, access.membership_id, manage_agencies=A.may_manage_agencies(access),
        manage_training=A.may_manage_training(access)))


# ========== UNITS ==========

@router.get("/{team_id}/units", response_model=list[S.TeamUnitResponse])
async def get_units(team_id: int, db: Db, user: Viewer):
    """List the team's units, including archived units."""
    team, access = await _team_for(db, team_id, user, A.may_see_members_view)
    units = (await db.scalars(select(TeamUnit).where(TeamUnit.team_id == team.id)
                             .order_by(TeamUnit.level, TeamUnit.sort_order, TeamUnit.name, TeamUnit.id))).all()
    await _support_read(db, access, user, team, "units", A.may_see_members_view)
    return units


@router.post("/{team_id}/units", response_model=S.TeamUnitResponse, status_code=201)
async def add_unit(team_id: int, data: S.TeamUnitCreate, db: Db, user: Viewer):
    """Add a unit at the top level or under a unit on this team."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_units, write=True)
    settings = settings_dict(await _policy_rows(db, team.id))
    level = await place_unit(db, team.id, data.parent_id, len(settings["unit_level_names"]))
    unit = TeamUnit(team_id=team.id, **data.model_dump(), level=level, created_at=datetime.now(timezone.utc))
    db.add(unit)
    await db.flush()
    record_team_history(db, team.id, "team.unit_created", user, details={"unit_id": unit.id, "name": unit.name})
    await db.commit()
    return unit


@router.patch("/{team_id}/units/{unit_id}", response_model=S.TeamUnitResponse)
async def update_unit(team_id: int, unit_id: int, data: S.TeamUnitUpdate, db: Db, user: Viewer):
    """Update supplied fields and keep any moved branch within the team's levels."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_units, write=True)
    unit = await get_team_unit(db, team.id, unit_id)
    check_version(unit, data.version)
    unit.version += 1
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    changes = field_changes(unit, values, values)
    if "parent_id" in changes:
        settings = settings_dict(await _policy_rows(db, team.id))
        await place_unit(db, team.id, data.parent_id, len(settings["unit_level_names"]), unit)
    for field, value in values.items():
        setattr(unit, field, value)
    record_team_history(db, team.id, "team.unit_updated", user, details={"unit_id": unit.id, "changes": changes})
    await db.commit()
    return unit


@router.post("/{team_id}/units/{unit_id}/archive", response_model=S.TeamUnitResponse)
async def archive_unit(team_id: int, unit_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Archive a unit once its assignments and open child units are cleared."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_units, write=True)
    unit = await get_team_unit(db, team.id, unit_id)
    check_version(unit, data.version)
    if unit.archived_at is None:
        now = datetime.now(timezone.utc)
        await check_unit_archive(db, unit, now.date())
        unit.version += 1
        unit.archived_at = now
        record_team_history(db, team.id, "team.unit_archived", user, details={"unit_id": unit.id})
    await db.commit()
    return unit


# ========== GRANTS ==========

def _grant_response(grant, membership, account, profile, grantor):
    return S.TeamGrantResponse(
        id=grant.id, version=grant.version, membership_id=membership.id, name=display_name(membership, account, profile),
        callsign=display_callsign(membership, account, profile), kind=grant.kind, unit_id=grant.unit_id,
        include_descendants=grant.include_descendants, granted_at=grant.granted_at,
        granted_by_id=grant.granted_by_id, granted_by=account_label(grantor),
    )


@router.get("/{team_id}/grants", response_model=list[S.TeamGrantResponse])
async def get_grants(team_id: int, db: Db, user: Viewer):
    """List grants that have not been revoked and who gave each one."""
    team, access = await _team_for(db, team_id, user, A.may_see_grants)
    grantor = aliased(User)
    rows = (await db.execute(
        select(TeamGrant, TeamMembership, User, TeamMemberProfile, grantor)
        .join(TeamMembership, TeamMembership.id == TeamGrant.membership_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .outerjoin(grantor, grantor.id == TeamGrant.granted_by_id)
        .where(TeamMembership.team_id == team.id, TeamGrant.revoked_at.is_(None))
        .order_by(TeamGrant.id)
    )).all()
    await _support_read(db, access, user, team, "grants", A.may_see_grants)
    return [_grant_response(*row) for row in rows]


@router.post("/{team_id}/grants", response_model=S.TeamGrantResponse, status_code=201)
async def give_grant(team_id: int, data: S.TeamGrantCreate, db: Db, user: Viewer):
    """Give a teammate a grant and record the change in both logs."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_grants, write=True)
    row = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team.id, TeamMembership.id == data.membership_id)
    )).one_or_none()
    if row is None:
        raise HTTPException(404, "Member not found.")
    membership, account, profile = row
    # A grant belongs to the person, so it goes only on a record with an
    # account. Detaching an account revokes its grants (app/teams/accounts.py),
    # so linking an account to a record never hands it someone else's.
    if membership.user_id is None:
        raise HTTPException(400, "Link an account to this record before giving it a permission.")
    # Grants only take effect for teammates, and a team administrator serves the whole team.
    if membership.stage not in TEAMMATE_STAGES:
        raise HTTPException(400, "Choose a trainee, active member, or reserve member.")
    if data.unit_id is not None:
        await get_team_unit(db, team.id, data.unit_id)
        if data.kind == GRANT_TEAM_ADMIN:
            raise HTTPException(400, "A team administrator's grant must cover the whole team.")
        if data.kind == GRANT_LIBRARY_EDITOR:
            raise HTTPException(400, "A library editor's grant must cover the whole team.")
        if data.kind == GRANT_EQUIPMENT_MANAGER:
            raise HTTPException(400, "An equipment manager's grant must cover the whole team.")

    grant = TeamGrant(**data.model_dump(), granted_at=datetime.now(timezone.utc), granted_by_id=user.id)
    db.add(grant)
    await db.flush()
    if data.kind == GRANT_TEAM_ADMIN:
        await close_when_given(db, team.id, membership.id, user, account_label(user))
    details = {"grant_id": grant.id, **data.model_dump()}
    record_team_history(db, team.id, "team.grant_given", user, membership, details)
    record_event(db, "team.grant_given", user, target_type="team", target_id=team.id, target_label=team.name,
                 subject_user_id=membership.user_id, details=details)
    await db.commit()
    return _grant_response(grant, membership, account, profile, user)


@router.delete("/{team_id}/grants/{grant_id}", status_code=204)
async def revoke_grant(team_id: int, grant_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Revoke a grant while keeping at least one team administrator."""
    team, _ = await _team_for(db, team_id, user, A.may_manage_grants, write=True)
    row = (await db.execute(
        select(TeamGrant, TeamMembership).join(TeamMembership, TeamMembership.id == TeamGrant.membership_id)
        .where(TeamMembership.team_id == team.id, TeamGrant.id == grant_id)
    )).one_or_none()
    if row is None:
        raise HTTPException(404, "Grant not found.")
    grant, membership = row
    check_version(grant, data.version)
    if grant.revoked_at is not None:
        return Response(status_code=204)

    if grant.kind == GRANT_TEAM_ADMIN and grant.unit_id is None and membership.stage in TEAMMATE_STAGES:
        await require_administrator(db, team.id, excluding_grant=grant.id)

    grant.version += 1
    grant.revoked_at = datetime.now(timezone.utc)
    grant.revoked_by_id = user.id
    details = {"grant_id": grant.id, "membership_id": membership.id, "kind": grant.kind, "unit_id": grant.unit_id}
    record_team_history(db, team.id, "team.grant_revoked", user, membership, details)
    record_event(db, "team.grant_revoked", user, target_type="team", target_id=team.id, target_label=team.name,
                 subject_user_id=membership.user_id, details=details)
    await db.commit()
    return Response(status_code=204)


# ========== SECTION LINKS ==========

def _link_response(link, team):
    return S.TeamSectionLinkResponse(
        id=link.id, version=link.version, team_id=team.id, section_team_id=link.section_team_id,
        name=team.name, region=team.region, status=link.status, requested_at=link.requested_at,
        accepted_at=link.accepted_at, ended_at=link.ended_at,
    )


async def _open_link(db, team_id):
    return await db.scalar(select(TeamSectionLink).where(
        TeamSectionLink.team_id == team_id, TeamSectionLink.status.in_(OPEN_LINK_STATUSES),
    ))


def _record_link_change(db, team, link, user, previous):
    details = {
        "link_id": link.id, "team_id": link.team_id, "section_team_id": link.section_team_id,
        "changes": {"status": [previous, link.status]},
    }
    if link.status in OPEN_LINK_STATUSES:
        action = "team.section_linked"
        record_event(db, "team.section_linked", user, target_type="team", target_id=team.id,
                     target_label=team.name, details=details)
    else:
        action = "team.section_unlinked"
        record_event(db, "team.section_unlinked", user, target_type="team", target_id=team.id,
                     target_label=team.name, details=details)
    for team_id in (link.team_id, link.section_team_id):
        record_team_history(db, team_id, action, user, details=details)


@router.post("/{team_id}/section-link", response_model=S.TeamSectionLinkResponse, status_code=201)
async def request_section_link(team_id: int, data: S.TeamSectionLinkCreate, db: Db, user: Viewer):
    """Request a link to a discoverable section or a section the caller belongs to."""
    team, _ = await _team_for(db, team_id, user, A.may_link_section, write=True)
    if data.section_team_id == team.id:
        raise HTTPException(404, "Section team not found.")
    section = await _load_team(db, data.section_team_id, lock=True, kind="section")
    if section is None:
        raise HTTPException(404, "Section team not found.")
    target_access = await A.load_team_access(db, section, user)
    # Knowing an id gives no confirmation that a hidden section exists.
    if not A.may_select_section_target(target_access):
        raise HTTPException(404, "Section team not found.")
    if await _open_link(db, team.id) is not None:
        raise HTTPException(409, "This team already has a pending or active section link.")

    link = TeamSectionLink(
        team_id=team.id, section_team_id=section.id, status="pending",
        requested_at=datetime.now(timezone.utc), requested_by_id=user.id,
    )
    db.add(link)
    await db.flush()
    _record_link_change(db, team, link, user, None)
    await db.commit()
    return _link_response(link, team)


async def _change_link(db, team, link, user, status, version):
    check_version(link, version)
    previous = link.status
    if previous not in OPEN_LINK_STATUSES or (status != "ended" and previous != "pending"):
        raise HTTPException(409, "This section link has already changed.")
    now = datetime.now(timezone.utc)
    link.version += 1
    link.status = status
    if status == "active":
        link.accepted_at, link.accepted_by_id = now, user.id
    else:
        link.ended_at, link.ended_by_id = now, user.id
    _record_link_change(db, team, link, user, previous)
    await db.commit()
    return _link_response(link, team)


async def _section_link_action(db, section_id, link_id, user, status, version):
    section, _ = await _team_for(db, section_id, user, A.may_answer_section_link)
    link_scope = (TeamSectionLink.id == link_id, TeamSectionLink.section_team_id == section.id)
    team_id = await db.scalar(select(TeamSectionLink.team_id).where(*link_scope))
    if team_id is None:
        raise HTTPException(404, "Section link not found.")

    # Lock county before section on both sides of a link. Recheck the section
    # grant and link state under the locks in case either changed while waiting.
    await _begin_team_write(db)
    team = await _load_team(db, team_id, lock=True)
    section = await _load_team(db, section_id, lock=True)
    await _require_access(db, section, user, A.may_answer_section_link)
    link = await db.scalar(select(TeamSectionLink).where(*link_scope))
    if team is None or link is None:
        raise HTTPException(404, "Section link not found.")
    return await _change_link(db, team, link, user, status, version)


@router.post("/{section_id}/section-links/{link_id}/accept", response_model=S.TeamSectionLinkResponse)
async def accept_section_link(section_id: int, link_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Accept a pending request on this section team."""
    return await _section_link_action(db, section_id, link_id, user, "active", data.version)


@router.post("/{section_id}/section-links/{link_id}/decline", response_model=S.TeamSectionLinkResponse)
async def decline_section_link(section_id: int, link_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Decline a pending request on this section team."""
    return await _section_link_action(db, section_id, link_id, user, "declined", data.version)


@router.post("/{section_id}/section-links/{link_id}/end", response_model=S.TeamSectionLinkResponse)
async def end_section_link_as_section(section_id: int, link_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """End a pending or active link on this section team."""
    return await _section_link_action(db, section_id, link_id, user, "ended", data.version)


@router.post("/{team_id}/section-link/end", response_model=S.TeamSectionLinkResponse)
async def end_section_link_as_team(team_id: int, data: S.TeamSectionLinkEnd, db: Db, user: Viewer):
    """End the team's pending or active link to its section."""
    team, _ = await _team_for(db, team_id, user, A.may_link_section, write=True)
    # Pin the row seen by the county. A replacement link can also start at version one.
    link = await db.scalar(select(TeamSectionLink).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.id == data.link_id))
    if link is None:
        raise HTTPException(404, "Section link not found.")
    return await _change_link(db, team, link, user, "ended", data.version)


@router.get("/{section_id}/section-links", response_model=list[S.TeamSectionLinkResponse])
async def get_section_links(section_id: int, db: Db, user: Viewer):
    """The section's pending and active links, as access.may_see_section_link lets this viewer see them."""
    section, access = await _team_for(db, section_id, user, A.may_see_section_links)
    rows = (await db.execute(
        select(TeamSectionLink, Team).join(Team, Team.id == TeamSectionLink.team_id)
        .where(TeamSectionLink.section_team_id == section.id, TeamSectionLink.status.in_(OPEN_LINK_STATUSES))
        .order_by(func.lower(Team.name), TeamSectionLink.id)
    )).all()
    links = []
    for link, team in rows:
        response = _link_response(link, team)
        # Whoever answers links may be sent one by a hidden team they can't open.
        # Admin mode's support read doesn't count as opening it.
        team_access = await A.load_team_access(db, team, user)
        response.may_open = A.may_see_public_page(replace(team_access, is_support_admin=False))
        if A.may_see_section_link(access, link.status, response.may_open):
            links.append(response)
    await _support_read(db, access, user, section, "section links", lambda other: A.may_see_section_links(other) and all(
        A.may_see_section_link(other, link.status, link.may_open) for link in links))
    return links


# ========== SECTION SHARE ==========

def _share_contact(user, profile):
    # The team email follows the account only while the member uses account email.
    email = user.email if user is not None and profile.email_mode == "account" else profile.email
    return S.TeamSectionContact(
        email=email, phone_cell=profile.phone_cell, phone_home=profile.phone_home,
        ok_to_text=profile.ok_to_text, ok_to_call=profile.ok_to_call,
    )


async def _share_people(db, team, access, settings, fields):
    rows = (await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team.id, TeamMembership.stage.in_(TEAMMATE_STAGES))
        .order_by(TeamMembership.id)
    )).all()

    today = datetime.now(timezone.utc).date()
    titles = {}
    appointments = await db.execute(
        select(TeamAppointment.membership_id, TeamAppointment.title)
        .join(TeamMembership, TeamMembership.id == TeamAppointment.membership_id)
        .where(TeamMembership.team_id == team.id,
               or_(TeamAppointment.starts_on.is_(None), TeamAppointment.starts_on <= today),
               or_(TeamAppointment.ends_on.is_(None), TeamAppointment.ends_on >= today),
               TeamAppointment.pending_since.is_(None))  # a title waiting for review is not one yet
        .order_by(TeamAppointment.id)
    )
    for membership_id, title in appointments:
        titles.setdefault(membership_id, []).append(title)

    for membership, account, profile in rows:
        member_titles = titles.get(membership.id, [])
        target = A.MemberTarget(
            membership_id=membership.id, stage=membership.stage,
            # A backup leader is not on the leadership list for being named one (5.22: the section sees
            # only whether a deputy is named).
            is_leader=any(not is_backup_title(title) for title in member_titles),
            share_with_section=bool(profile and profile.share_with_section),
        )
        groups = A.member_read_groups(access, target, settings, as_section_share=True)
        if A.IDENTITY not in groups:
            continue
        person = S.TeamSectionPerson(
            name=display_name(membership, account, profile),
            callsign=display_callsign(membership, account, profile),
            titles=member_titles,
        )
        if A.CONTACT in groups:
            person.contact = _share_contact(account, profile)
        if target.is_leader and profile is not None:
            person.license_class = profile.license_class
            if A.CONTACT in groups:
                person.winlink_address = profile.winlink_address
                person.packet_address = profile.packet_address
                person.post_offices = profile.post_offices
        if "member_list" in fields:
            fields["member_list"].append(person)
        if "leadership" in fields and target.is_leader:
            fields["leadership"].append(person)


@router.get("/{team_id}/section-share", response_model=S.TeamSectionShare, response_model_exclude_unset=True)
async def get_section_share(team_id: int, db: Db, user: Viewer, response: Response, include_meeting_attendance: bool = True,
                            include_capabilities: bool = True, include_exercises: bool = True):
    """Return the share allowed by team policy and each person's consent."""
    team, access = await _team_for(db, team_id, user, A.may_see_section_share)
    settings = settings_dict(await _policy_rows(db, team.id))
    fields = {}
    for key in ("leadership", "member_list"):
        if settings[f"section_share.{key}"]:
            fields[key] = []
    if fields:
        await _share_people(db, team, access, settings, fields)

    # deputy_named stays empty while its switch is hidden (utils/teams.ts::HIDDEN_SETTINGS);
    # teams/setup.py::backup_leader is what it will read.
    # Submitted reports are read on the section's own page (teams/section_report.py).
    # M4: Read section net participation.
    for key in ("deputy_named", "monthly_report", "net_participation"):
        if settings[f"section_share.{key}"]:
            fields[key] = None
    if include_meeting_attendance and settings["section_share.meeting_attendance"] and not access.is_section_team:
        from app.teams.section_meetings import share_preview
        fields["meeting_attendance"] = await share_preview(db, team, datetime.now(timezone.utc))
    if include_capabilities and settings["section_share.capabilities"] and not access.is_section_team:
        from app.teams.section_capabilities import share_preview
        fields["capabilities"] = await share_preview(db, team)
        response.headers["Cache-Control"] = "no-store"
    if include_exercises and settings["section_share.exercises"] and not access.is_section_team:
        from app.teams.exercises import share_preview
        fields["exercises"] = await share_preview(db, team, access.team_timezone, datetime.now(timezone.utc))
    await _support_read(db, access, user, team, "section share", A.may_see_section_share)
    return S.TeamSectionShare(**fields)
