"""Team only nets (Net.team_only, NetTemplate.team_only): a net linked to a
team that only the team takes part in.

Two things change on one, for a signed-out visitor and for any account
outside the team:

- it is left off the Nets page (routers/nets_core.py::list_nets);
- the server refuses their check-ins, chat messages, edits, images and
  reactions (routers/check_ins.py::create_check_in, routers/chat.py), and
  their traffic (routers/traffic_forms.py, traffic_log.py). When net control
  has logged such a station, its own account may check it out and fix its
  details, but not put it back on the air, change its callsign, answer the
  topic or poll, raise its hand, or add to the off-net log.

Nothing else does. It isn't a privacy setting: a direct link, the schedule's
page, the calendar, feeds, emails, reports and statistics are the same as on
any other net.

In the team means a linked membership at a teammate stage
(teams/access.py::teammate_team_ids). The people running the net
(permissions.runs_net) always see it and take part, member or not.

The switch means nothing without a team, so saving one on a net with no team
is refused (check_team_only), and so is a team administrator's unlink while
it is on (teams/activity.py). Only deleting a team leaves the switch on with
no team (teams/deletion.py). Such a net has no members, so it is kept to the
people running it until its manager turns Team only off or chooses a team.
"""
from typing import Dict, Iterable, Optional, Set

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CheckIn, Net, StationStatus, User
from app.permissions import NetAccess, is_admin, load_net_access, runs_net, runs_net_filter
from app.teams.access import teammate_team_ids

TEAM_ONLY_CHECK_IN_REFUSED = (
    "This net is team only. Only the team's members can check in here. "
    "If you call in on the air, net control can log you."
)
TEAM_ONLY_CHAT_REFUSED = "This net is team only. Only the team's members can use its chat."
TEAM_ONLY_CHANGE_REFUSED = (
    "This net is team only. Only the team's members can do that here. Net control can do it for you."
)
TEAM_ONLY_TRAFFIC_REFUSED = "This net is team only. Only the team's members can file or log traffic on it."
TEAM_ONLY_NEEDS_TEAM = "Team only needs a team. Choose a team, or turn Team only off."


def is_team_only(activity) -> bool:
    """Whether a net or schedule is team only. True with no team too, so
    deleting a team never opens its nets to everyone."""
    return bool(activity.team_only)


def check_team_only(activity) -> None:
    """Refuse to save the switch on a net or schedule with no team. Clearing
    the team of a team only net therefore takes turning the switch off in
    the same save, so it never opens to everyone as a side effect."""
    if activity.team_only and activity.team_id is None:
        raise HTTPException(status_code=422, detail=TEAM_ONLY_NEEDS_TEAM)


def on_net_list(user: Optional[User]):
    """The WHERE condition that leaves team only nets off the Nets page for
    anyone outside the team, or None when nothing is hidden (an admin in
    admin mode). In the query rather than after it, so the page's limit
    counts only nets the viewer gets. The same rule as net_outsiders."""
    if user is not None and is_admin(user):
        return None
    shown = [Net.team_only == False]  # noqa: E712
    if user is not None:
        shown += [Net.team_id.in_(teammate_team_ids(user.id)), runs_net_filter(user.id)]
    return or_(*shown)


async def net_outsiders(
    db: AsyncSession, nets: Iterable[Net], user: Optional[User],
    access: Optional[Dict[int, NetAccess]] = None,
) -> Set[int]:
    """The ids of the nets this viewer may not check into or chat on because
    they are team only. One membership query however many nets there are, and
    none when no net is team only. `access` is load_net_access's result, when
    the caller already has it."""
    team_only = [net for net in nets if is_team_only(net)]
    if not team_only:
        return set()
    if user is None:
        return {net.id for net in team_only}
    if access is None:
        access = await load_net_access(db, user, team_only)
    mine = set((await db.scalars(teammate_team_ids(user.id))).all())
    return {net.id for net in team_only if net.team_id not in mine and not runs_net(access[net.id])}


async def may_take_part(db: AsyncSession, net: Net, user: Optional[User]) -> bool:
    """Whether team only leaves this viewer free to check in and chat. True
    on every other net. Judged by the account, never by a typed callsign."""
    return net.id not in await net_outsiders(db, [net], user)


async def check_traffic_nets(db: AsyncSession, net_ids: Iterable[Optional[int]], user: User) -> None:
    """Refuse traffic that names a team only net this account can't take part
    in: the net a form is filed on, and the net a log entry says it moved on."""
    ids = {net_id for net_id in net_ids if net_id is not None}
    if not ids:
        return
    nets = (await db.scalars(select(Net).where(Net.id.in_(ids)))).all()
    if await net_outsiders(db, nets, user):
        raise HTTPException(status_code=403, detail=TEAM_ONLY_TRAFFIC_REFUSED)


def keeps_to_team(check_in: CheckIn, changes: dict) -> bool:
    """Whether an edit of a station's own row is one that a team only net
    keeps to its team: back on the air after checking out, another callsign, a
    topic or poll answer, or a raised hand. A value sent as it already is
    changes nothing."""
    if check_in.status == StationStatus.CHECKED_OUT and "status" in changes \
            and changes["status"] != StationStatus.CHECKED_OUT:
        return True
    if changes.get("hand_raised") and not check_in.hand_raised:
        return True
    return any(field in changes and (changes[field] or "") != (getattr(check_in, field) or "")
               for field in ("callsign", "topic_response", "poll_response"))
