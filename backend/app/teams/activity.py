"""Explicit decisions about a net or schedule's team, recorded with the caller's edit."""
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm.attributes import set_committed_value

from app.models import Net
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.service import load_team

UNLINK_TEAM_ONLY_REFUSED = (
    "This is team only, and unlinking it would open it to everyone. "
    "Ask its manager to turn Team only off first."
)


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

    A team administrator can't unlink a team only net or schedule: that would open
    it to everyone, which is up to the people who edit it. They turn Team only off
    first. Their own save is checked by services/team_nets.py::check_team_only.
    A copy that can't keep the team of a team only net is refused for the same reason.
    """
    source = activity.team_id
    if source == destination:
        return
    if destination is not None:
        team = await load_team(db, destination, lock=True)
        access = await A.load_team_access(db, team, user) if team is not None else None
        if access is None or not A.may_link_activity(access):
            if cloning:
                if activity.team_only:
                    raise HTTPException(403, "This net is team only. Only an administrator of its team can copy it.")
                return
            if access is None or not A.may_see_public_page(access):
                raise HTTPException(422, "Choose a team you administer.")
            raise HTTPException(403, "You can link only to a team you administer.")

    model = type(activity)
    if team_side and activity.team_only:
        raise HTTPException(409, UNLINK_TEAM_ONLY_REFUSED)
    link = update(model).where(model.id == activity.id, model.team_id == source)
    if team_side:
        link = link.where(model.team_only == False)  # noqa: E712
    values = {"team_id": destination, "updated_at": model.updated_at}
    if model is Net:
        values["incident_id"] = None  # the old team's incident
    result = await db.execute(link.values(**values))
    if result.rowcount != 1:
        if team_side:
            raise HTTPException(404, "Linked activity not found.")
        raise HTTPException(409, "The team changed. Reload and try again.")
    # The bulk write doesn't reach a new row's own attribute, which the caller reads next.
    set_committed_value(activity, "team_id", destination)
    if model is Net:
        set_committed_value(activity, "incident_id", None)
    details = {"kind": "net" if isinstance(activity, Net) else "schedule", "id": activity.id, "name": activity.name}
    if source is not None:
        record_team_history(db, source, "activity.unlinked", user, details=details)
    if destination is not None:
        record_team_history(db, destination, "activity.linked", user, details=details)
