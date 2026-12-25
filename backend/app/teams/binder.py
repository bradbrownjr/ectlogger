"""A team's printed binder: what its leaders chose to put in it, and the
newest copy each member made (Brad, 2026-12-23; TEAM-MANAGEMENT-NOTES.md 5.21).

Nothing a binder holds is kept here. The app reads each part from that record's
own endpoint and draws the PDF in the browser, so a binder can only hold what
its reader may read. A leader's copy to hand out is read with
?seen_by=teammate (routers/teams_core.py::seen_by_teammate).

A copy keeps a digest of each part, so the page can name the parts that read
differently since. It can't recall the paper.
"""
import json

from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamBinder, TeamBinderCopy, TeamLibraryItem, TeamPolicySetting, TeamRadioPlan, User
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.members import load_member, now
from app.teams.policy import REGISTER
from app.teams.people import account_label

LEFT_OUT = {"library": TeamLibraryItem, "radio_plan": TeamRadioPlan}


async def _binder(db, team_id):
    return await db.scalar(select(TeamBinder).where(TeamBinder.team_id == team_id))


async def _still_there(db, team_id, keys, saved_at):
    """The keys whose page or plan is the one that was left out. An id is used
    again once its row is deleted, so one made after the choice doesn't count."""
    kept = set()
    for kind, model in LEFT_OUT.items():
        ids = [int(key.split(":")[1]) for key in keys if key.startswith(kind + ":")]
        kept |= {f"{kind}:{row}" for row in await db.scalars(select(model.id).where(
            model.team_id == team_id, model.id.in_(ids), model.created_at <= saved_at))}
    return [key for key in keys if key in kept]


async def read(db, team, access):
    row = await _binder(db, team.id)
    result = dict(version=0, sections=None, left_out=[], updated_at=None, updated_by=None)
    if row is not None:
        account = await db.get(User, row.updated_by_id) if row.updated_by_id else None
        result = dict(version=row.version, sections=json.loads(row.sections), updated_at=row.updated_at,
                      left_out=await _still_there(db, team.id, json.loads(row.left_out), row.updated_at),
                      updated_by=account_label(account) if account else None)
    copies = [] if access.membership_id is None else (await db.scalars(
        select(TeamBinderCopy).where(TeamBinderCopy.membership_id == access.membership_id).order_by(TeamBinderCopy.kind))).all()
    key = "binder.paper_size"
    size = await db.scalar(select(TeamPolicySetting.value).where(TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == key))
    leader = A.reads_more_than_a_teammate(access)
    member_id = access.membership_id if A.may_print_binder(access) and (access.membership_id or 0) > 0 else None
    target = (await load_member(db, team.id, member_id, access))[3] if member_id is not None else None
    return dict(result, paper_size=json.loads(size) if size is not None else REGISTER[key].default, own_member_id=member_id,
                may_read_own_stations=target is not None and A.may_see_stations(access, target),
                may_read_own_training=target is not None and A.may_see_training_records(access, target),
                may_read_antenna_systems=leader and A.may_see_equipment(access),
                may_read_training_status=A.may_see_directory(access) and (access.is_roster_staff or access.is_support_admin),
                may_change=A.may_change_binder(access), may_print=A.may_print_binder(access),
                leader=leader,
                copies=[dict(kind=copy.kind, made_at=copy.made_at, parts=json.loads(copy.parts)) for copy in copies])


async def save(db, team, user, data):
    row = await _binder(db, team.id)
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "Someone else changed the binder. Load it again.")
    at = now()
    left_out = await _still_there(db, team.id, list(dict.fromkeys(data.left_out)), at)
    if row is None:
        row = TeamBinder(team_id=team.id, version=0)
        db.add(row)
    row.updated_at, row.updated_by_id = at, user.id
    row.sections, row.left_out = json.dumps(list(dict.fromkeys(data.sections))), json.dumps(left_out)
    row.version += 1
    record_team_history(db, team.id, "binder.changed", user, details={"sections": json.loads(row.sections)})
    await db.flush()


async def made(db, team, access, user, data):
    """Write down that a binder was made, replacing this member's last of the kind."""
    row = await db.scalar(select(TeamBinderCopy).where(
        TeamBinderCopy.membership_id == access.membership_id, TeamBinderCopy.kind == data.kind))
    if row is None:
        row = TeamBinderCopy(membership_id=access.membership_id, kind=data.kind)
        db.add(row)
    row.made_at, row.parts = now(), json.dumps([part.model_dump(exclude_unset=True) for part in data.parts])
    leader = data.kind == "own" and A.reads_more_than_a_teammate(access)
    record_team_history(db, team.id, "binder.made", user, details={"leader_copy": leader, "parts": len(data.parts)})
    await db.flush()
