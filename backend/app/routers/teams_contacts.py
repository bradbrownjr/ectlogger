"""A team's Contacts page (app/teams/contacts.py)."""
from fastapi import APIRouter

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import contacts

router = APIRouter()


@router.get("/{team_id}/contacts", response_model=S.TeamContactsResponse)
async def read_contacts(team_id: int, db: Db, user: Viewer):
    """The team's stations, and its nodes in the order to try them."""
    team, access = await _team_for(db, team_id, user, A.may_see_radio_plans)
    result = await contacts.read(db, team, access)
    await _support_read(db, access, user, team, "contacts", A.may_see_radio_plans)
    return result


@router.get("/{team_id}/contacts/members", response_model=list[S.TeamMemberContact])
async def read_member_contacts(team_id: int, db: Db, user: Viewer):
    """The team's members, each with the details they share with the team."""
    team, access = await _team_for(db, team_id, user, A.may_see_directory)
    result = await contacts.members(db, team.id)
    await _support_read(db, access, user, team, "member contacts", A.may_see_directory)
    return result


@router.put("/{team_id}/contacts", response_model=S.TeamContactsResponse)
async def save_contacts(team_id: int, data: S.TeamContactsUpdate, db: Db, user: Viewer):
    """Replace the lists of stations and nodes."""
    team, access = await _team_for(db, team_id, user, A.may_edit_radio_plans, write=True)
    await contacts.save(db, team, user, data)
    result = await contacts.read(db, team, access)
    await db.commit()
    return result
