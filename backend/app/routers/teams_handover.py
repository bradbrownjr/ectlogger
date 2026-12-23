"""Handing over what a member holds (app/teams/handover.py;
TEAM-ACTIVATION-CALLOUTS.md 5.18). Team administrators only, on any record of
their team, one that has left included."""
from fastapi import APIRouter

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import handover as H
from app.teams.history import record_team_history
from app.teams.members import load_member

router = APIRouter()


@router.get("/{team_id}/members/{membership_id}/holdings", response_model=S.TeamMemberHoldings)
async def member_holdings(team_id: int, membership_id: int, db: Db, user: Viewer):
    """The library items, open actions, activities, equipment and permissions
    this person holds, and the teammates the first two can go to."""
    team, access = await _team_for(db, team_id, user, A.may_hand_over)
    member, *_ = await load_member(db, team.id, membership_id, access)
    return await H.holdings(db, member)


@router.post("/{team_id}/members/{membership_id}/hand-over", response_model=S.TeamMemberHoldings)
async def hand_over(team_id: int, membership_id: int, data: S.TeamHandOver, db: Db, user: Viewer):
    """Move every library item and open action this person holds to one
    teammate. Send the list as it was shown; 409 when it has changed since.
    No permission, activity or equipment moves. Answers what they still hold."""
    team, access = await _team_for(db, team_id, user, A.may_hand_over, write=True)
    member, *_ = await load_member(db, team.id, membership_id, access)
    details = await H.hand_over(db, member, data.to_membership_id, data.library, data.actions, user)
    record_team_history(db, team.id, "membership.handed_over", user, member, details)
    await db.commit()
    return await H.holdings(db, member)
