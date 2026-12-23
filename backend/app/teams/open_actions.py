"""A team's open actions: what needs doing, who has it, by when, where it came
from and how it was closed (TEAM-ACTIVATION-CALLOUTS.md 5.18).

One list for the whole team. Closing an action records what was done and
changes nothing on the thing it links to: a kit stays out of service and a
procedure stays a draft until somebody changes it there. Nothing is emailed;
an overdue action shows in Needs attention.

A link is a pointer with its own reader. The title is looked up each time by
the linked record's own rule in access.py, so an action never tells a member
about a draft, a staff item or a callout that did not name them.

Someone who leaves the team keeps the action until it is given to somebody
else, and the list says they have left.
"""
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import (
    TeamAsset, TeamLibraryItem, TeamMemberProfile, TeamMembership, TeamOpenAction, TeamTagBoard, User,
)
from app.teams import access as A
from app.teams import callouts as C
from app.teams import radio_plans as R
from app.teams.constants import ASSET_KIT_CATEGORY, TEAMMATE_STAGES
from app.teams.maintenance import local_day
from app.teams.people import account_label, display_callsign, display_name

# The kind of a link, and the column that holds it. At most one is set.
LINKS = {"library": "library_item_id", "activity": "board_id", "callout": "callout_id", "kit": "kit_id",
         "radio_plan": "radio_plan_id"}
PEOPLE = "Choose a trainee, active member or reserve on this team."
CLOSED = "This action is closed. Only its retest can be changed."


def now():
    return datetime.now(timezone.utc)


def today(access):
    return local_day(now(), access.team_timezone)


def linked(row: TeamOpenAction) -> Optional[tuple]:
    """(kind, id) of what the action links to."""
    return next(((kind, getattr(row, column)) for kind, column in LINKS.items() if getattr(row, column) is not None), None)


# ========== READS ==========

async def people_of(db, team_id, ids=None) -> Dict[int, S.OpenActionHolder]:
    """Roster names, for `ids` or the whole team."""
    query = (select(TeamMembership, User, TeamMemberProfile).outerjoin(User, User.id == TeamMembership.user_id)
             .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
             .where(TeamMembership.team_id == team_id))
    if ids is not None:
        query = query.where(TeamMembership.id.in_(ids))
    return {m.id: S.OpenActionHolder(membership_id=m.id, name=display_name(m, u, p), callsign=display_callsign(m, u, p),
                                     on_team=m.stage in TEAMMATE_STAGES) for m, u, p in await db.execute(query)}


async def teammates(db, team_id) -> List[S.TeamLibraryPerson]:
    """Who can be given something, by name."""
    people = [p for p in (await people_of(db, team_id)).values() if p.on_team]
    people.sort(key=lambda p: ((p.name or p.callsign or "").casefold(), p.membership_id))
    return [S.TeamLibraryPerson(membership_id=p.membership_id, name=p.name, callsign=p.callsign) for p in people]


async def readable_links(db, access, wanted: Optional[Dict[str, set]] = None) -> Dict[tuple, S.OpenActionLink]:
    """{(kind, id): the link} for what this viewer may read. wanted: {kind:
    ids} to look up; None is everything the form offers (closed callouts and
    activities included, retired kits and archived plans left out)."""
    found = {}

    def asked(kind):
        return wanted is None or bool(wanted.get(kind))

    def add(kind, key, title, **extra):
        if wanted is None or key in wanted[kind]:
            found[(kind, key)] = S.OpenActionLink(kind=kind, id=key, title=title, **extra)

    if asked("library"):
        for item in await db.scalars(select(TeamLibraryItem).where(TeamLibraryItem.team_id == access.team_id)):
            if A.may_read_library_item(access, item):
                add("library", item.id, item.title, item_kind=item.kind)
    if asked("activity") and A.may_see_tag_boards(access):
        for key, name in await db.execute(select(TeamTagBoard.id, TeamTagBoard.name).where(
                TeamTagBoard.team_id == access.team_id).order_by(TeamTagBoard.id.desc())):
            add("activity", key, name)
    if asked("callout") and A.may_see_callouts(access):
        for callout in await C.load_callouts(db, access.team_id, texts=False):
            revision = C.visible_revision(access, callout)
            if revision is not None:
                add("callout", callout.row.id, revision.title)
    if asked("kit") and A.may_see_equipment(access):
        for key, name, archived in await db.execute(select(TeamAsset.id, TeamAsset.name, TeamAsset.archived_at).where(
                TeamAsset.team_id == access.team_id, TeamAsset.category == ASSET_KIT_CATEGORY)):
            if wanted is not None or archived is None:
                add("kit", key, name)
    if asked("radio_plan") and A.may_see_radio_plans(access):
        for plan in await R.load_plans(db, access.team_id):
            if A.may_read_radio_plan(access, plan) and (wanted is not None or plan.row.archived_at is None):
                add("radio_plan", plan.row.id, plan.name if A.may_see_radio_plan_drafts(access) else plan.adopted.name)
    return found


async def responses(db, access, rows: List[TeamOpenAction]) -> List[S.OpenActionResponse]:
    people = await people_of(db, access.team_id, {r.holder_membership_id for r in rows})
    wanted: Dict[str, set] = {}
    for row in rows:
        if linked(row) is not None:
            wanted.setdefault(linked(row)[0], set()).add(linked(row)[1])
    links = await readable_links(db, access, wanted) if wanted else {}
    day = today(access)
    named = A.may_see_directory(access)
    manage = A.may_manage_open_actions(access)
    result = []
    for row in rows:
        holder = people.get(row.holder_membership_id)
        shown = holder is not None and A.may_see_action_holder(access, row)
        link = links.get(linked(row))
        result.append(S.OpenActionResponse(
            id=row.id, what=row.what, holder=holder if shown else None, holder_hidden=holder is not None and not shown,
            mine=A.has_open_action(access, row), due_on=row.due_on,
            overdue=row.closed_at is None and row.due_on is not None and row.due_on < day, source=row.source, link=link,
            link_hidden=manage and link is None and linked(row) is not None,
            created_at=row.created_at, created_by=row.created_by_label if named else None,
            closed_at=row.closed_at, closed_by=row.closed_by_label if named else None, closed_how=row.closed_how,
            retest_on=row.retest_on, retest_result=row.retest_result, version=row.version,
            actions=S.OpenActionActions(edit=manage, close=A.may_close_open_action(access, row))))
    return result


async def team_actions(db, team_id) -> List[TeamOpenAction]:
    """Open ones first, soonest due first; then closed ones, newest first."""
    rows = (await db.scalars(select(TeamOpenAction).where(TeamOpenAction.team_id == team_id))).all()
    still_open = sorted((r for r in rows if r.closed_at is None),
                        key=lambda r: (r.due_on is None, r.due_on.toordinal() if r.due_on else 0, r.id))
    return still_open + sorted((r for r in rows if r.closed_at is not None), key=lambda r: (r.closed_at, r.id), reverse=True)


async def overdue(db, access) -> List[TeamOpenAction]:
    return [r for r in await team_actions(db, access.team_id)
            if r.closed_at is None and r.due_on is not None and r.due_on < today(access)]


async def own_download(db, team_id, membership_id) -> List[dict]:
    """The actions a member has or had, for "Download my record"."""
    return [dict(what=r.what, due_on=r.due_on, source=r.source, closed_at=r.closed_at, closed_how=r.closed_how,
                 retest_on=r.retest_on, retest_result=r.retest_result)
            for r in await team_actions(db, team_id) if r.holder_membership_id == membership_id]


# ========== WRITES (the caller holds the team's write lock) ==========

async def _check_holder(db, team_id, membership_id):
    member = await db.get(TeamMembership, membership_id)
    if member is None or member.team_id != team_id or member.stage not in TEAMMATE_STAGES:
        raise HTTPException(400, PEOPLE)


async def _set_link(db, access, row, link: Optional[dict]):
    if link is not None and (link["kind"], link["id"]) not in await readable_links(
            db, access, {link["kind"]: {link["id"]}}):
        # The same answer for another team's record, a missing one and one this person may not open.
        raise HTTPException(400, "Choose something of this team's that you can open.")
    for kind, column in LINKS.items():
        setattr(row, column, link["id"] if link is not None and link["kind"] == kind else None)


async def save(db, access, row: TeamOpenAction, values: dict) -> List[str]:
    """Apply the fields sent and return the names of those that changed."""
    if row.closed_at is not None and set(values) - {"retest_on", "retest_result"}:
        raise HTTPException(400, CLOSED)
    changed = []
    if "link" in values:
        link = values.pop("link")
        if (link and (link["kind"], link["id"])) != linked(row):
            await _set_link(db, access, row, link)
            changed.append("link")
    for name, value in values.items():
        if getattr(row, name) == value:
            continue
        if name == "holder_membership_id" and value is not None:
            await _check_holder(db, access.team_id, value)
        setattr(row, name, value)
        changed.append("holder" if name == "holder_membership_id" else name)
    return sorted(changed)


def close(row: TeamOpenAction, how: str, user) -> None:
    row.closed_at, row.closed_by_id, row.closed_by_label = now(), user.id, account_label(user)
    row.closed_how = how
    row.version += 1
