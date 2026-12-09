"""Explicit decisions about a net or schedule's team, recorded with the caller's edit."""
from fastapi import HTTPException
from sqlalchemy import update

from app.models import Net
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.service import load_team


async def visible_activity_team(db, activity, user):
    """The {id, name} of the activity's team for one viewer, or None when it has no
    team or the viewer may not see that team's public page (a hidden team's name
    never reaches a public net or schedule read)."""
    if activity.team_id is None:
        return None
    identities = await A.activity_team_identities(db, user, team_ids={activity.team_id})
    return identities.get(activity.team_id)


async def change_activity_team(db, activity, destination, user, *, cloning=False, team_side=False):
    """The caller has checked the activity edit rule or the team-side unlink rule.

    Check only the destination. A clone silently omits a team the cloner cannot link.
    Compare the old link in the write itself so concurrent moves cannot unlink the
    wrong team or record two decisions about the same old link.
    """
    source = activity.team_id
    if source == destination:
        return
    if destination is not None:
        team = await load_team(db, destination, lock=True)
        access = await A.load_team_access(db, team, user) if team is not None else None
        if access is None or not A.may_link_activity(access):
            if cloning:
                return
            if access is None or not A.may_see_public_page(access):
                raise HTTPException(422, "Choose a team you administer.")
            raise HTTPException(403, "You can link only to a team you administer.")

    model = type(activity)
    result = await db.execute(
        update(model).where(model.id == activity.id, model.team_id == source)
        .values(team_id=destination, updated_at=model.updated_at)
    )
    if result.rowcount != 1:
        if team_side:
            raise HTTPException(404, "Linked activity not found.")
        raise HTTPException(409, "The team changed. Reload and try again.")
    details = {"kind": "net" if isinstance(activity, Net) else "schedule", "id": activity.id, "name": activity.name}
    if source is not None:
        record_team_history(db, source, "activity.unlinked", user, details=details)
    if destination is not None:
        record_team_history(db, destination, "activity.linked", user, details=details)
