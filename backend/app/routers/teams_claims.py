"""Record-bound roster invites and staff review (TEAM-MANAGEMENT-NOTES sections 5.3 and 8)."""
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select

from app import schemas as S
from app.email.team_member_invites import send_held_notice
from app.models import Team, TeamMemberInvite, TeamMemberProfile, TeamMembership, User
from app.routers.teams_core import Db, SignedIn, Viewer, _begin_team_write, _load_team, _team_for
from app.routers.teams_members import _member
from app.services.account_email import account_addresses
from app.services.callsign_people import check_invite_budget
from app.teams import access as A
from app.teams import update_requests as U
from app.teams.administrators import administrator_addresses
from app.teams.constants import TEAMMATE_STAGES
from app.teams.invites import decide_claim, invite_status, invite_summary, record_invite_history, token_hash
from app.teams.members import bump_membership, check_version, load_member, load_team_targets, now, require_member_rule
from app.teams.people import display_callsign, display_name
from app.utils import normalize_email

router = APIRouter()
# Every token shares the same per-client limit. The token must never become a storage key.
_limiter = Limiter(key_func=get_remote_address, key_style="endpoint")


# ========== STAFF INVITATIONS ==========

@router.post("/{team_id}/members/{membership_id}/invite", response_model=S.TeamMemberInviteSummary, status_code=201)
async def send_invite(team_id: int, membership_id: int, data: S.TeamMemberInviteInput, db: Db, user: SignedIn,
                      background_tasks: BackgroundTasks):
    """Send a replacement invite to the supplied or team-held address and return its staff summary."""
    team, access, member, _, profile, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_member)
    problem = A.record_link_problem(member)
    if problem:
        raise HTTPException(400, problem)
    email = data.email or (profile.email if profile and profile.email_mode == "own" else None)
    if not email:
        raise HTTPException(400, "Enter an email address for this invite.")
    email = normalize_email(email)
    held = profile.email if profile and profile.email_mode == "own" else None
    from_record = bool(held) and normalize_email(held) == email
    await check_invite_budget(db, user, email, from_record=from_record)
    sent = now()
    invite, token = await U.mint_invite(db, member, email, user, sent, from_record=from_record)
    teammate = member.stage in TEAMMATE_STAGES
    if teammate:
        U.mark_asked(member, user, sent)
    mail = U.Outgoing(member.id, sent if teammate else None, email, U.first_name(member, None, profile), token,
                      invite.expires_at)
    reply_to = await U.reply_address(db, access, user)
    await db.commit()
    background_tasks.add_task(U.send_asks, db.bind, team.id, team.name, U.sender_name(user), reply_to, [mail])
    return invite_summary(invite)


@router.post("/{team_id}/members/ask-update", response_model=S.TeamAskUpdateResult)
async def ask_update(team_id: int, data: S.TeamAskUpdate, db: Db, user: Viewer, background_tasks: BackgroundTasks):
    """Ask members to check their status, availability and equipment: an
    invite for a record with no account, an email for one that has one. With
    send false, only says who would get what. Response: how many of each, who
    is skipped and why, and the address replies go to. An id that isn't on the
    roster, or that the caller may not manage, refuses the whole request."""
    team, access = await _team_for(db, team_id, user, write=data.send)
    targets = await load_team_targets(db, team.id)
    ids = set(data.membership_ids)
    if not ids <= {mid for mid, row in targets.items() if A.member_read_groups(access, row[3])}:
        raise HTTPException(404, "Member not found.")
    for mid in ids:
        require_member_rule(access, targets[mid][3], A.may_manage_member)
    at = now()
    asks = await U.plan(db, access, targets, ids, user, at)
    reply_to = await U.reply_address(db, access, user)
    result = S.TeamAskUpdateResult(
        sent=data.send, invites=sum(row.kind == "invite" for row in asks), asks=sum(row.kind == "ask" for row in asks),
        skipped=[dict(membership_id=row.member.id, reason=row.reason) for row in asks if row.reason], reply_to=reply_to)
    if data.send:
        outgoing = await U.record_asks(db, asks, user, at)
        team_name, sender = team.name, U.sender_name(user)
        await db.commit()
        background_tasks.add_task(U.send_asks, db.bind, team_id, team_name, sender, reply_to, outgoing)
    return result


@router.post("/{team_id}/members/{membership_id}/invite/{invite_id}/revoke", response_model=S.TeamMemberInviteSummary)
async def revoke_invite(team_id: int, membership_id: int, invite_id: int, db: Db, user: SignedIn):
    """Close an open invite on a managed record and return its updated summary."""
    _, access, member, _, _, target = await _member(db, team_id, membership_id, user, write=True)
    require_member_rule(access, target, A.may_manage_member)
    invite = await db.scalar(select(TeamMemberInvite).where(
        TeamMemberInvite.id == invite_id, TeamMemberInvite.membership_id == member.id))
    if invite is None:
        raise HTTPException(404, "Invite not found.")
    if invite_status(invite) != "open":
        raise HTTPException(409, "Only an open invite can be revoked.")
    invite.revoked_at = now()
    record_invite_history(db, member, invite, "invite.revoked", user)
    await db.commit()
    return invite_summary(invite)


# ========== PUBLIC LOOKUP AND SIGNED-IN CLAIM ==========

async def _addresses(db, user):
    return {normalize_email(email) for email in await account_addresses(db, user)}


@router.get("/invites/{token}", response_model=S.TeamMemberInviteLookup, response_model_exclude_unset=True)
@_limiter.limit("30/minute")
async def lookup_invite(token: str, request: Request, response: Response, db: Db, user: Viewer):
    """Return the team and invite state without disclosing a private roster record (5.3, 8)."""
    row = (await db.execute(select(Team.name, Team.id, TeamMemberInvite)
                            .join_from(TeamMemberInvite, TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
                            .join(Team, Team.id == TeamMembership.team_id)
                            .where(TeamMemberInvite.token_hash == token_hash(token)))).one_or_none()
    if row is None:
        raise HTTPException(404, "Invite not found.")
    name, team_id, invite = row
    result = dict(team_id=team_id, team_name=name, status=invite_status(invite), expires_at=invite.expires_at)
    if result["status"] == "open" and user is not None:
        result["email_matches"] = A.invite_email_matches(invite, await _addresses(db, user))
    response.headers["Cache-Control"] = "private, no-store"
    return result


async def _eligible_claim(db, team, member, invite, claimant, actor):
    existing_id = await db.scalar(select(TeamMembership.id).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id == claimant.id))
    problem = A.claim_refusal(team, member, existing_id)
    if problem:
        # A refusal is itself auditable. Save it before the error ends the request.
        record_invite_history(db, member, invite, "invite.claim_refused", actor, reason=problem)
        await db.commit()
        raise HTTPException(409, problem)


def _link(db, member, profile, invite, claimant, actor, how):
    """Keep the same roster record, team identity columns, stage and history
    (5.3). The record follows the account's address only when the team already
    holds that same address: linking never shows staff one they didn't have."""
    member.user_id = claimant.id
    bump_membership(member, actor)
    if profile:
        mode = "account" if profile.email and normalize_email(profile.email) == normalize_email(claimant.email) else "own"
        if profile.email_mode != mode:
            profile.email_mode = mode
            profile.version += 1
            profile.updated_at, profile.updated_by_id = now(), actor.id
    record_invite_history(db, member, invite, "membership.claimed", actor, how=how,
                          record_callsign=profile.callsign if profile else None, account_callsign=claimant.callsign)


@router.post("/invites/{token}/claim")
async def claim_invite(token: str, db: Db, user: SignedIn):
    """Consume one invite and return whether the account was linked or is waiting for review."""
    digest = token_hash(token)
    team_id = select(TeamMembership.team_id).join(
        TeamMemberInvite, TeamMemberInvite.membership_id == TeamMembership.id,
    ).where(TeamMemberInvite.token_hash == digest).scalar_subquery()
    await _begin_team_write(db)
    # Take the same lock as staff writes before reading token state, even for hidden teams.
    team = await _load_team(db, team_id, lock=True)
    if team is None:
        raise HTTPException(404, "Invite not found.")
    invite = await db.scalar(select(TeamMemberInvite).where(TeamMemberInvite.token_hash == digest)
                             .execution_options(populate_existing=True))
    if invite is None:
        raise HTTPException(404, "Invite not found.")
    status = invite_status(invite)
    if status != "open":
        if invite.used_at is not None:
            raise HTTPException(410, "This invite has already been used.")
        if status == "expired":
            raise HTTPException(410, "This invite has expired.")
        raise HTTPException(410, "This invite has been revoked.")
    # Serialize with account deletion and re-read the sign-in identity after the team lock.
    account_created_at = user.created_at
    user = await db.get(User, user.id, populate_existing=True, with_for_update=True)
    if user is None or user.created_at != account_created_at or not user.is_active:
        raise HTTPException(401, "Sign in again to claim this record.")
    member = await db.get(TeamMembership, invite.membership_id)
    await _eligible_claim(db, team, member, invite, user, user)
    addresses = await _addresses(db, user)
    invite.used_at, invite.used_by_id = now(), user.id
    if A.invite_email_matches(invite, addresses):
        profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
        _link(db, member, profile, invite, user, user, "invite")
        # The page then offers their record, which only a teammate can open.
        record_id = member.id if member.stage in TEAMMATE_STAGES else None
        await db.commit()
        return {"status": "linked", "membership_id": record_id}
    invite.claim_status = "held"
    record_invite_history(db, member, invite, "invite.claim_held", user)
    await db.commit()
    async for address, unsubscribe_token in administrator_addresses(db, team.id):
        await send_held_notice(address, team, user.callsign, invite.email, unsubscribe_token)
    return {"status": "held", "message": "Your account link is waiting for review."}


# ========== HELD CLAIM REVIEW ==========

@router.get("/{team_id}/claims")
async def held_claims(team_id: int, db: Db, user: SignedIn):
    """List the held claims this reviewer can decide, including the version needed to do so."""
    team, access = await _team_for(db, team_id, user, A.may_review_claims)
    rows = await db.execute(select(TeamMemberInvite, User)
                            .join(TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
                            .join(User, User.id == TeamMemberInvite.used_by_id)
                            .where(TeamMembership.team_id == team.id, TeamMemberInvite.claim_status == "held")
                            .order_by(TeamMemberInvite.used_at, TeamMemberInvite.id))
    claims = []
    for invite, claimant in rows:
        member, account, profile, target = await load_member(db, team.id, invite.membership_id, access)
        if A.may_manage_member(access, target):
            claims.append(dict(invite_id=invite.id, membership_id=member.id, version=member.version,
                               record_name=display_name(member, account, profile),
                               record_callsign=display_callsign(member, account, profile), invite_email=invite.email,
                               claimant_callsign=claimant.callsign, claimant_name=claimant.name,
                               claimant_email=claimant.email, held_at=invite.used_at))
    return claims


async def _review(db, team_id, invite_id, user, version, decision):
    team, access = await _team_for(db, team_id, user, write=True)
    invite = await db.scalar(select(TeamMemberInvite)
                             .join(TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
                             .where(TeamMembership.team_id == team.id, TeamMemberInvite.id == invite_id))
    if invite is None:
        raise HTTPException(404, "Invite not found.")
    member, _, profile, target = await load_member(db, team.id, invite.membership_id, access)
    require_member_rule(access, target, A.may_manage_member)
    check_version(member, version)
    # Lock account before invite, as deletion does. A deleted or merged claimant may have changed mid-review.
    claimant = None
    if decision == "approved" and invite.used_by_id is not None:
        claimant = await db.get(User, invite.used_by_id, populate_existing=True, with_for_update=True)
    await db.refresh(invite, with_for_update=True)
    if invite.claim_status != "held":
        raise HTTPException(409, "This claim is no longer waiting for review.")
    if decision == "approved":
        if claimant is None or invite.used_by_id != claimant.id:
            raise HTTPException(409, "The claimant's account changed. Reload and try again.")
        await _eligible_claim(db, team, member, invite, claimant, user)
        _link(db, member, profile, invite, claimant, user, "reviewed")
    else:
        bump_membership(member, user)
    decide_claim(db, member, invite, decision, user)
    await db.commit()
    return invite_summary(invite)


@router.post("/{team_id}/claims/{invite_id}/approve", response_model=S.TeamMemberInviteSummary)
async def approve_claim(team_id: int, invite_id: int, data: S.TeamVersion, db: Db, user: SignedIn):
    """Link the held claimant at the supplied membership version and return the used invite."""
    return await _review(db, team_id, invite_id, user, data.version, "approved")


@router.post("/{team_id}/claims/{invite_id}/decline", response_model=S.TeamMemberInviteSummary)
async def decline_claim(team_id: int, invite_id: int, data: S.TeamVersion, db: Db, user: SignedIn):
    """Decline a held claim at the supplied membership version and return its summary."""
    return await _review(db, team_id, invite_id, user, data.version, "declined")
