"""The Contacts page: how to reach the team's stations and members, and where
to leave and pick up Winlink and packet mail when the internet is down.

The members' part shows everyone the same thing, staff included: a member's
details are there only while they share them with the team. Staff read the rest
on the roster.

Winlink normally moves mail through its servers on the internet. Without them,
a message left on a node can be collected only from that node, or from the
pickup stations the recipient chose. So the sender has to know, beforehand,
which nodes the other side checks.

- A team keeps one list, in the order to try it. A member uses it unless their
  own record holds a list (TeamMemberProfile.post_offices).
- The team's own stations (the EOC's radio room) are listed with their
  addresses and numbers, since a message for the team may go to one of those
  and not to a member. A station can list its desks.
- Whether a node holds mail with no internet is up to its operator, so it is
  unconfirmed until someone writes down the day it was confirmed.
- The section reads a team's list on its county sheet, while the team shares it.

Read with access.may_see_radio_plans, changed with access.may_edit_radio_plans.
"""
from fastapi import HTTPException
from sqlalchemy import select

from app.models import TeamPostOffices
from app.teams import access as A
from app.teams.history import record_team_history
from app.teams.members import _is_current, load_team_targets, now
from app.teams.people import display_callsign, display_name

KINDS = {"winlink": "Winlink post office", "pickup": "Winlink radio-only pickup station", "bbs": "Packet BBS"}


async def _row(db, team_id):
    return await db.scalar(select(TeamPostOffices).where(TeamPostOffices.team_id == team_id))


async def lists(db, team_id) -> dict:
    """What the county sheet takes: the team's stations and its nodes."""
    row = await _row(db, team_id)
    return dict(stations=row.stations if row else [], post_offices=row.nodes if row else [])


async def read(db, team, access) -> dict:
    row = await _row(db, team.id)
    return dict(version=row.version if row else 0, nodes=row.nodes if row else [],
                stations=row.stations if row else [],
                updated_at=row.updated_at if row else None, may_edit=A.may_edit_radio_plans(access))


async def save(db, team, user, data):
    row = await _row(db, team.id)
    if (row.version if row else 0) != data.version:
        raise HTTPException(409, "Someone else changed this list. Load it again.")
    after = [node.model_dump() for node in data.nodes]
    stations = [station.model_dump() for station in data.stations] if data.stations is not None else (row.stations if row else [])
    if after == (row.nodes if row else []) and stations == (row.stations if row else []):
        return
    if row is None:
        row = TeamPostOffices(team_id=team.id, version=0)
        db.add(row)
    row.nodes, row.stations, row.updated_at, row.updated_by_id = after, stations, now(), user.id
    row.version += 1
    record_team_history(db, team.id, "team.post_offices_changed", user, details={
        "nodes": [node["callsign"] for node in after],
        **({"stations": [station["name"] or station["callsign"] for station in stations]} if stations else {})})
    await db.flush()


MEMBER_DETAILS = ("phone_cell", "phone_home", "ok_to_text", "ok_to_call", "winlink_address", "packet_address", "ham_extensions")


async def members(db, team_id) -> list[dict]:
    """The team's teammates by last name, as a teammate may read them."""
    found, today = [], now().date()
    for membership, user, profile, target, appointments, _, _ in (await load_team_targets(db, team_id)).values():
        groups = A.directory_groups(target)
        if not groups:
            continue
        record = dict(id=membership.id, name=display_name(membership, user, profile),
                      callsign=display_callsign(membership, user, profile),
                      titles=[one.title for one in appointments if _is_current(one, today)], shared=A.CONTACT in groups)
        if record["shared"]:
            record["email"] = (user.email if user else None) if profile.email_mode == "account" else profile.email
            record.update({field: getattr(profile, field) for field in MEMBER_DETAILS})
        found.append(record)
    return sorted(found, key=lambda record: ((record["name"] or "").rpartition(" ")[2].casefold(), (record["name"] or "").casefold(), record["id"]))


def text(found) -> str:
    """The list as lines of text, for the counties spreadsheet."""
    lines = []
    for number, node in enumerate(found or (), 1):
        node = node if isinstance(node, dict) else node.model_dump()
        confirmed = "not confirmed to work without internet"
        if node["no_internet_on"]:
            confirmed = f"works without internet, confirmed {node['no_internet_on']}" + (f" by {node['no_internet_by']}" if node["no_internet_by"] else "")
        parts = [f"{node['callsign']} ({KINDS[node['kind']]})", node["reach"], node["place"],
                 node["check"] and f"checked {node['check']}", confirmed,
                 node["tested_on"] and f"tested {node['tested_on']}"]
        lines.append(f"{number}. " + ", ".join(part for part in parts if part))
    return "\n".join(lines)


def stations_text(found) -> str:
    """The team's stations as lines of text, for the counties spreadsheet."""
    lines = []
    for station in found or ():
        station = station if isinstance(station, dict) else station.model_dump()
        lines.append(_reach_text(station))
        lines += ["  " + _reach_text(desk) for desk in station.get("desks", ())]
    return "\n".join(lines)


def _reach_text(place) -> str:
    """One station or desk. A saved county sheet may predate some of the keys."""
    name, callsign = place.get("name", ""), place["callsign"]
    parts = [name, callsign if callsign not in name.upper().split() else "", place.get("use"), place.get("email"), place.get("phone"),
             place["winlink_address"] and f"Winlink {place['winlink_address']}", place["packet_address"] and f"packet {place['packet_address']}",
             *(f"{one['service']} {one['extension']}" for one in place.get("extensions", ()))]
    return ", ".join(part for part in parts if part)
