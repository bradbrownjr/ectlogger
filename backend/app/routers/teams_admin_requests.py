"""Asking for a new team administrator (app/teams/admin_requests.py)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import func, select

from app import schemas as S
from app.audit import record_event
from app.email.team_admin_requests import send_admin_request_notice
from app.models import Team, TeamAdminRequest, TeamMembership, TeamSectionLink, User
from app.permissions import is_admin
from app.routers.teams_core import Db, SignedIn, _support_read, _team_for
from app.services.admins import active_admin_emails
from app.teams import access as A
from app.teams import admin_requests as R
from app.teams.administrators import administrator_addresses, live_administrators
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.open_actions import people_of
from app.teams.people import NO_CALLSIGN_LABEL, account_label

router = APIRouter()
REQUESTS = "/{team_id}/admin-requests"
NOT_ELIGIBLE = "Choose a trainee, active member or reserve with an account who isn't already an administrator."


async def _label(db, team_id, membership_id):
    person = (await people_of(db, team_id, {membership_id})).get(membership_id)
    return (person and (person.callsign or person.name)) or NO_CALLSIGN_LABEL


@router.get("/admin-requests", response_model=list[S.AdminRequestResponse])
async def all_pending(db: Db, user: SignedIn):
    """Every team's pending request, oldest first, for a site administrator in admin mode."""
    if not is_admin(user):
        raise HTTPException(403, "Only a site administrator in admin mode can see these.")
    found = []
    for row, team in (await db.execute(
            select(TeamAdminRequest, Team).join(Team, Team.id == TeamAdminRequest.team_id)
            .where(TeamAdminRequest.status == "pending", Team.archived_at.is_(None)).order_by(TeamAdminRequest.id))).all():
        access = await A.load_team_access(db, team, user)
        found.append(await R.response(db, access, team, row))
        A.note_support_read(db, access, user, team, "request for an administrator", rule=A.may_see_admin_request)
    await db.commit()
    return found


@router.get(REQUESTS, response_model=S.AdminRequestState)
async def get_state(team_id: int, db: Db, user: SignedIn):
    """The pending request, if any, and who this viewer could propose."""
    team, access = await _team_for(db, team_id, user, A.may_see_admin_request)
    row = await R.pending(db, team.id)
    asking = A.may_request_admin(access) and row is None
    state = S.AdminRequestState(
        pending=await R.response(db, access, team, row) if row else None, may_request=asking,
        people=await R.candidates(db, team.id) if asking else [], has_administrator=bool(await live_administrators(db, team.id)))
    await _support_read(db, access, user, team, "request for an administrator", A.may_see_admin_request)
    return state


@router.post(REQUESTS, status_code=204)
async def ask(team_id: int, data: S.AdminRequestCreate, db: Db, user: SignedIn, background_tasks: BackgroundTasks):
    """Ask. The team's administrators, the site's and a linked section's are emailed."""
    team, access = await _team_for(db, team_id, user, A.may_request_admin, write=True)
    if await R.pending(db, team.id):
        raise HTTPException(409, "There is already a request waiting for an answer.")
    now = datetime.now(timezone.utc)
    declined = await db.scalar(select(TeamAdminRequest.id).where(
        TeamAdminRequest.team_id == team.id, TeamAdminRequest.requested_by_id == user.id,
        TeamAdminRequest.status == "declined", TeamAdminRequest.decided_at > now - R.ASK_AGAIN).limit(1))
    if declined:
        raise HTTPException(409, "Your last request was declined less than 7 days ago.")
    asked = await db.scalar(select(func.count(TeamAdminRequest.id)).where(
        TeamAdminRequest.team_id == team.id, TeamAdminRequest.requested_by_id == user.id,
        TeamAdminRequest.requested_at > now - timedelta(days=1)))
    if asked >= R.REQUESTS_PER_DAY:
        raise HTTPException(429, f"You have asked {R.REQUESTS_PER_DAY} times in the last day. Try again tomorrow.")
    if data.membership_id not in {p.membership_id for p in await R.candidates(db, team.id)}:
        raise HTTPException(422, NOT_ELIGIBLE)
    row = TeamAdminRequest(team_id=team.id, membership_id=data.membership_id, reason=data.reason, requested_at=now,
                           requested_by_id=user.id, requested_by_label=account_label(user))
    db.add(row)
    await db.flush()
    member = await db.get(TeamMembership, data.membership_id)
    details = {"request_id": row.id, "membership_id": member.id}
    record_team_history(db, team.id, "team.admin_requested", user, member, details)
    record_event(db, "team.admin_requested", user, target_type="team", target_id=team.id, target_label=team.name,
                 subject_user_id=member.user_id, details=details)
    await db.commit()

    about = dict(person=await _label(db, team.id, member.id), asker=row.requested_by_label, until=await R.waits_until(db, row))
    # Each address once, with the first and most specific wording.
    notices = {address: ("administrators", token) async for address, token in administrator_addresses(db, team.id)}
    for address in await active_admin_emails(db):
        notices.setdefault(address, ("site", None))
    section_id = await db.scalar(select(TeamSectionLink.section_team_id).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active").limit(1))
    if section_id is not None:
        async for address, token in administrator_addresses(db, section_id):
            notices.setdefault(address, ("section", token))
    for address, (kind, token) in notices.items():
        background_tasks.add_task(send_admin_request_notice, address, team, kind, unsubscribe_token=token, **about)


async def _pending(db, team, request_id, version):
    row = await db.get(TeamAdminRequest, request_id)
    if row is None or row.team_id != team.id:
        raise HTTPException(404, "Request not found.")
    check_version(row, version)
    if row.status != "pending":
        raise HTTPException(409, "This request has already been answered.")
    return row


def _record(db, team, row, user, member, **extra):
    """Write the answer just given to the team's history and the activity log."""
    if row.status == "approved":
        action = "team.admin_request_approved"
    elif row.status == "declined":
        action = "team.admin_request_declined"
    else:
        action = "team.admin_request_withdrawn"
    details = {"request_id": row.id, "membership_id": row.membership_id, **extra}
    record_team_history(db, team.id, action, user, member, details)
    record_event(db, action, user, target_type="team", target_id=team.id, target_label=team.name,
                 subject_user_id=member.user_id, details=details)


@router.post(REQUESTS + "/{request_id}/approve", status_code=204)
async def approve(team_id: int, request_id: int, data: S.AdminRequestApprove, db: Db, user: SignedIn,
                  background_tasks: BackgroundTasks):
    """Make the proposed person a team administrator. Nobody else's permissions change."""
    team, access = await _team_for(db, team_id, user, A.may_decide_admin_request, write=True)
    row = await _pending(db, team, request_id, data.version)
    until = await R.waits_until(db, row)
    early = not access.is_team_admin and until is not None and datetime.now(timezone.utc) < until
    if early and not data.early_reason:
        raise HTTPException(409, "The team's administrators still have time to answer. Say why this can't wait.")
    if row.membership_id not in {p.membership_id for p in await R.candidates(db, team.id)}:
        raise HTTPException(409, "This person can't be made an administrator now. " + NOT_ELIGIBLE)
    member = await db.get(TeamMembership, row.membership_id)
    grant = R.new_grant(member.id, user)
    db.add(grant)
    await db.flush()
    R.decide(row, "approved", user, account_label(user))
    row.early_reason = data.early_reason if early else None
    _record(db, team, row, user, member, grant_id=grant.id,
            **({"early_reason": row.early_reason} if early else {}))
    await db.commit()

    person = await _label(db, team.id, member.id)
    notices = {address: token async for address, token in administrator_addresses(db, team.id)}
    asker = await db.get(User, row.requested_by_id) if row.requested_by_id else None
    if asker is not None and asker.is_active and asker.email:
        notices.setdefault(asker.email, asker.unsubscribe_token)
    for address, token in notices.items():
        background_tasks.add_task(send_admin_request_notice, address, team, "approved", person=person, unsubscribe_token=token)


@router.post(REQUESTS + "/{request_id}/decline", status_code=204)
async def decline(team_id: int, request_id: int, data: S.TeamVersion, db: Db, user: SignedIn,
                  background_tasks: BackgroundTasks):
    """Turn it down. The person who asked is emailed."""
    team, _ = await _team_for(db, team_id, user, A.may_decide_admin_request, write=True)
    row = await _pending(db, team, request_id, data.version)
    R.decide(row, "declined", user, account_label(user))
    _record(db, team, row, user, await db.get(TeamMembership, row.membership_id))
    await db.commit()
    asker = await db.get(User, row.requested_by_id) if row.requested_by_id else None
    if asker is not None and asker.is_active and asker.email:
        background_tasks.add_task(send_admin_request_notice, asker.email, team, "declined",
                                  person=await _label(db, team.id, row.membership_id), unsubscribe_token=asker.unsubscribe_token)


@router.post(REQUESTS + "/{request_id}/withdraw", status_code=204)
async def withdraw(team_id: int, request_id: int, data: S.TeamVersion, db: Db, user: SignedIn):
    """Take back your own request."""
    team, _ = await _team_for(db, team_id, user, A.may_see_admin_request, write=True)
    row = await _pending(db, team, request_id, data.version)
    if row.requested_by_id != user.id:
        raise HTTPException(403, "Only the person who asked can withdraw this.")
    R.decide(row, "withdrawn", user, account_label(user))
    _record(db, team, row, user, await db.get(TeamMembership, row.membership_id))
    await db.commit()
