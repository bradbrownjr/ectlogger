"""Which county or agency a check-in is for, on a section's own net
(TEAM-MANAGEMENT-NOTES.md 5.22 "Section net participation", 5.23).

A section net, such as a state's emergency communications net, calls the
counties it covers. A station may answer for the county EMA it is sitting in,
for a county team from home, as an independent support station, or for itself.
None of that follows from its callsign, its location or its account, so it is
recorded on the check-in.

- Only on a net whose team is a section. Any other net stores nothing.
- The words are kept as logged (CheckIn.represents). The link to the section's
  county list (represents_county_id) is what counts are read from, and a log
  still reads the same after a county is renamed or taken off the list.
- It is what the station said, never proof that it may speak for the agency.
- A check-in that doesn't say uses the station's last answer on that section's
  nets, so a station that checks in every week is asked once.
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import HTTPException

from app.models import CheckIn, Net, Team, TeamSectionCounty

FIELDS = ("represents", "represents_county_id", "represents_as", "represents_remote")
KINDS = {"agency": "Agency", "member": "Team member", "iss": "Independent support station", "general": "General"}
BLANK = dict.fromkeys(FIELDS)


async def section_of(db: AsyncSession, net: Net) -> Team | None:
    """The section whose net this is, or None for every other net."""
    if net is None or net.team_id is None:
        return None
    return await db.scalar(select(Team).where(
        Team.id == net.team_id, Team.kind == "section", Team.archived_at.is_(None)))


async def choices(db: AsyncSession, section: Team) -> list[dict]:
    """The counties to pick from: names only, since the net is public. A
    linked team the section hasn't put on its list appears under its own name,
    unless it keeps itself off the public team list."""
    from app.teams.county_sheets import county_teams
    return [{"county_id": county.id if county else None, "name": (county or team).name}
            for county, team in await county_teams(db, section) if county is not None or team.discoverable]


async def last_answer(db: AsyncSession, section_id: int, callsign: str) -> dict:
    row = (await db.execute(
        select(*(getattr(CheckIn, name) for name in FIELDS))
        .join(Net, Net.id == CheckIn.net_id)
        .where(Net.team_id == section_id, func.upper(CheckIn.callsign) == callsign.strip().upper(),
               CheckIn.represents_as.is_not(None))
        .order_by(CheckIn.checked_in_at.desc(), CheckIn.id.desc()).limit(1)
    )).first()
    return dict(row._mapping) if row else dict(BLANK)


async def _settled(db: AsyncSession, section: Team, values: dict) -> dict:
    """Agree the name, the county and the kind with each other."""
    out = {**BLANK, **values}
    name = (out["represents"] or "").strip()
    county = None
    if out["represents_county_id"] is not None:
        county = await db.scalar(select(TeamSectionCounty).where(
            TeamSectionCounty.id == out["represents_county_id"], TeamSectionCounty.section_team_id == section.id))
        if county is None:
            raise HTTPException(status_code=400, detail="That county isn't on the section's list.")
    elif name:
        counties = (await db.scalars(select(TeamSectionCounty).where(
            TeamSectionCounty.section_team_id == section.id))).all()
        county = next((row for row in counties if row.name.casefold() == name.casefold()), None)
    out["represents_county_id"] = county.id if county else None
    out["represents"] = county.name if county else name or None
    if out["represents"] and out["represents_as"] is None:
        out["represents_as"] = "agency"
    if out["represents_as"] is None:
        out["represents_remote"] = None
    return out


async def for_new_check_in(db: AsyncSession, net: Net, callsign: str, given: dict) -> dict:
    """The values to store on a new check-in. given: only what was sent."""
    section = await section_of(db, net)
    if section is None:
        return dict(BLANK)
    if not given:
        remembered = await last_answer(db, section.id, callsign)
        try:
            return await _settled(db, section, remembered)
        except HTTPException:  # the county was taken off the list since
            return await _settled(db, section, {**remembered, "represents_county_id": None})
    return await _settled(db, section, given)


async def for_edit(db: AsyncSession, net: Net, check_in: CheckIn, given: dict) -> dict:
    """The values to store after an edit that sent any of the fields."""
    section = await section_of(db, net)
    if section is None:
        return {}
    current = {name: getattr(check_in, name) for name in FIELDS}
    if "represents" in given and "represents_county_id" not in given:
        current["represents_county_id"] = None  # a new name isn't the old county
    if given.get("represents_county_id") is not None and "represents" not in given:
        current["represents"] = None
    return await _settled(db, section, {**current, **given})


# ========== CSV ==========

CSV_COLUMNS = ("Checking In For", "Checking In As", "Remote")
_KIND_WORDS = {
    **{key: key for key in KINDS}, **{label.casefold(): key for key, label in KINDS.items()},
    "team": "member", "team member": "member", "independent": "iss",
}


def csv_values(check_in) -> list[str]:
    remote = check_in.represents_remote
    return [check_in.represents or "", KINDS.get(check_in.represents_as, ""),
            "" if remote is None else "Yes" if remote else "No"]


def from_csv(name: str, kind: str, remote: str) -> dict:
    """The three columns as fields. Empty when the file has none of them."""
    given = {}
    if name.strip():
        given["represents"] = name.strip()[:200]
    key = _KIND_WORDS.get(kind.strip().casefold())
    if key:
        given["represents_as"] = key
    word = remote.strip().casefold()
    if word in ("yes", "y", "true", "1", "x", "no", "n", "false", "0"):
        given["represents_remote"] = word in ("yes", "y", "true", "1", "x")
    return given
