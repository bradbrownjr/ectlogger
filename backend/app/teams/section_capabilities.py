"""County radio capabilities, with member counts and EOC reports kept apart."""
import json
from dataclasses import dataclass, replace
from datetime import date
from itertools import product

from sqlalchemy import select

from app.models import Team, TeamMembership, TeamPolicySetting, TeamSectionLink
from app.teams import access as A, county_sheets, site_radio, stations
from app.teams.equipment import load_equipment
from app.teams.policy import settings_dict

SHARE = "section_share.capabilities"
HF = stations.BANDS[:stations.BANDS.index("10m") + 1]
VHF_UHF = stations.BANDS[stations.BANDS.index("6m"):stations.BANDS.index("70cm") + 1]
GROUP_FIELDS = {"matches": "reported", "needs_confirmation": "needs_confirmation", "not_stated": "not_stated"}
MEMBER_LABELS = {"not_shared": "Not shared", "no_team": "No team on ECTLogger"}
EOC_LABELS = {"tested": "Tested", "reported": "Reported", "not_sure": "Not sure",
              "not_stated": "Not stated"}
POWER_LABELS = {None: "Backup power not stated", "fixed": "Fixed backup power",
                "generator_spot": "Needs a generator brought in", "generator_inlet": "Needs a generator brought in",
                "none": "Backup power unavailable"}


def _alternatives(bands=(), modes=(), *, function=None, path=None, backup_power=False):
    """Expand selections to the station search's ANY requirements."""
    return tuple(stations.Requirement(band=band, mode=mode, function=function, path=path,
                                      power="backup" if backup_power else None)
                 for band, mode in product(bands or (None,), modes or (None,)))


@dataclass(frozen=True)
class Capability:
    label: str
    definition: str
    requirements: tuple[stations.Requirement, ...]

    def heading(self):
        return dict(label=self.label, definition=self.definition)


def _mode(label, mode, bands=()):
    return Capability(label, f"{mode} on {', '.join(bands) if bands else 'any listed band'}.",
                      _alternatives(bands, (mode,)))


# Labels head a narrow column, so they are two words at most. The definition says the rest.
COMMON = (
    _mode("HF voice", "SSB", HF),
    Capability("HF Winlink", f"Winlink client (any mode), Winlink mode or VARA on {', '.join(HF)}.",
               _alternatives(HF, function="winlink_client") + _alternatives(HF, ("Winlink", "VARA"))),
    _mode("VHF/UHF FM", "FM voice", VHF_UHF),
    *(_mode(label, mode) for label, mode in (("DMR", "DMR"), ("D-STAR", "D-STAR"), ("Fusion", "System Fusion"),
                                             ("Packet", "Packet"), ("APRS", "APRS"))),
    Capability("GMRS", "GMRS band, any mode.", _alternatives(("GMRS",))),
    Capability("RMS gateway", "Winlink RMS gateway use, any listed band or mode.",
               _alternatives(function="winlink_rms")),
)


def search_capability(search):
    bands = tuple(dict.fromkeys(band for choice in search.bands for band in (HF if choice == "all_hf" else (choice,))))
    # "All HF" stays two words. The ten bands it covers would fill the line.
    named = (["All HF"] if "all_hf" in search.bands else []) + [
        band for band in bands if "all_hf" not in search.bands or band not in HF]
    parts = ([", ".join(named)] if named else []) + ([", ".join(search.modes)] if search.modes else [])
    parts += [label for label in (site_radio.FUNCTION_LABELS.get(search.function),
                                  site_radio.PATH_LABELS.get(search.path)) if label]
    return Capability("Search results", " · ".join(parts) or "Any band and mode.",
                      _alternatives(bands, dict.fromkeys(search.modes), function=search.function, path=search.path,
                                    backup_power=search.backup_power))


# ========== MEMBER COUNTS ==========
# Membership and station data stay in this pass. Only the four counters and
# the number of active members leave it.
def _count(totals, prepared, requirements, *, tested):
    reported = stations.search_member(prepared, requirements, join="any")["group"]
    tested_group = stations.search_member(prepared, requirements, join="any", tested=True)["group"] if prepared else reported
    if reported == "matches" and tested_group == "matches":
        totals["tested"] += 1
    field = GROUP_FIELDS.get(reported)
    if field == "reported":
        totals[field] += 1
    field = GROUP_FIELDS.get(tested_group if tested else reported)
    if field in ("needs_confirmation", "not_stated"):
        totals[field] += 1


async def member_counts(db, teams, capabilities, *, tested=False):
    rows = (await db.execute(select(TeamMembership.team_id, TeamMembership.id).where(
        TeamMembership.team_id.in_(teams), TeamMembership.stage == "active"))).all()
    ids = [member_id for _, member_id in rows]
    loaded = await stations.load_stations(db, ids)
    _, equipment = await load_equipment(db, ids)
    counts = {team_id: dict(active_members=0, counts=[
        dict(reported=0, tested=0, needs_confirmation=0, not_stated=0) for _ in capabilities]) for team_id in teams}
    for team_id, member_id in rows:
        prepared = [stations.station_with_combinations(*row, equipment.get(row[0].id, ()))
                    for row in loaded.get(member_id, ())]
        team = counts[team_id]
        team["active_members"] += 1
        for totals, capability in zip(team["counts"], capabilities):
            _count(totals, prepared, capability.requirements, tested=tested)
    return counts


async def share_preview(db, team):
    """The county's common counts while its link to a live section is active."""
    if team.archived_at is not None:
        return None
    linked = await db.scalar(select(TeamSectionLink.id).join(Team, Team.id == TeamSectionLink.section_team_id).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active",
        Team.kind == "section", Team.archived_at.is_(None)).limit(1))
    if linked is None:
        return None
    own = (await member_counts(db, [team.id], COMMON))[team.id]
    return dict(**own, headings=[cap.heading() for cap in COMMON])


# ========== EOC REPORTS ==========
def _line_match(line, requirements):
    """Rank an EOC line against the request's alternatives. An asked use or
    path may be blank. Every part stated on the line must agree."""
    rank = 0
    for requirement in requirements:
        parts = requirement.combination_parts()
        if any(line.get(field) != value and (field in ("band", "mode") or line.get(field) is not None)
               for field, value in parts.items()):
            continue
        if all(line.get(field) == value for field, value in parts.items()):
            return 2
        rank = 1
    return rank


def _eoc_match(eoc, capability, *, backup_power, tested):
    name, power = eoc["name"], eoc["backup_power"]
    if not eoc["lines"]:
        return dict(name=name, backup_power=power, status="not_stated", lines=[])
    lines = []
    relevant = False
    for line in eoc["lines"]:
        match = _line_match(line, capability.requirements)
        if not match:
            continue
        relevant = True
        if (tested and line.get("result") != "worked") or (backup_power and power == "none"):
            continue
        status = "not_sure" if match == 1 or (backup_power and power != "fixed") else (
            "tested" if line.get("result") == "worked" else "reported")
        lines.append({field: line.get(field) for field in (*stations.COMBINATION_FIELDS, "tested_on", "result")}
                     | {"status": status})
    if not relevant:
        return None
    statuses = {line["status"] for line in lines}
    status = next((choice for choice in ("tested", "reported", "not_sure") if choice in statuses), "none_reported")
    return dict(name=name, backup_power=power, status=status, lines=lines)


def _eocs_for(eocs, capability, *, backup_power, tested):
    if eocs is None:
        return None
    return [match for eoc in eocs if (match := _eoc_match(eoc, capability, backup_power=backup_power, tested=tested))]


def _section_eocs(county, member_status):
    eoc = json.loads(county.fields).get("eoc_radio")
    if eoc is None:
        return [] if member_status == "no_team" else None
    return [dict(name=f"{county.name} EOC", lines=eoc.get("lines", []), backup_power=eoc.get("backup_power"))]


# ========== ONE PASS OVER THE SECTION'S COUNTIES ==========
def _search_order(county):
    cell = county["cells"][0]
    members = cell["members"] or {}
    tested, reported = members.get("tested", 0), members.get("reported", 0)
    statuses = {eoc["status"] for eoc in cell["eocs"] or ()}
    # An EOC can put a county in a better evidence tier. It adds no people.
    return (not (tested or "tested" in statuses), -tested,
            not (reported or statuses & {"tested", "reported"}), -reported, county["name"].casefold())


def common_capabilities(backup_power):
    if not backup_power:
        return COMMON
    return tuple(replace(cap, requirements=tuple(replace(req, power="backup") for req in cap.requirements))
                 for cap in COMMON)


async def build(db, section, access, user, capabilities, *, backup_power, tested, searching, made_on):
    pairs = await county_sheets.county_teams(db, section)
    teams = {team.id: team for _, team in pairs if team is not None and not access.archived}
    grants = await A.section_share_access(db, teams, user, support=access.is_support_admin)
    policy = {team_id: [] for team_id in teams}
    for row in await db.scalars(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id.in_(teams), TeamPolicySetting.key.in_((SHARE, site_radio.SHARE_SETTING)))):
        policy[row.team_id].append(row)
    shared_members, shared_eocs = set(), set()
    for team_id in teams:
        if A.may_see_section_share(grants[team_id]):
            settings = settings_dict(policy[team_id])
            if settings[SHARE]:
                shared_members.add(team_id)
            if settings[site_radio.SHARE_SETTING]:
                shared_eocs.add(team_id)
    members = await member_counts(db, shared_members, capabilities, tested=tested)
    eocs = await site_radio.eoc_radio(db, shared_eocs)
    counties = []
    for county, team in pairs:
        team_id = team.id if team is not None else None
        counts = members.get(team_id)
        member_status = "shared" if counts is not None else (
            "not_shared" if team is not None or county.team_id is not None else "no_team")
        sites = eocs.get(team_id) if team is not None else _section_eocs(county, member_status)
        counties.append(dict(name=(county or team).name, county_id=county.id if county else None,
                             team_id=team_id, member_status=member_status,
                             active_members=counts["active_members"] if counts is not None else None,
                             cells=[dict(members=counts["counts"][index] if counts is not None else None,
                                         eocs=_eocs_for(sites, cap, backup_power=backup_power, tested=tested))
                                    for index, cap in enumerate(capabilities)]))
    for team_id in sorted(shared_members | shared_eocs):
        A.note_support_read(db, grants[team_id], user, teams[team_id], "section capabilities", rule=A.may_see_section_share)
    if searching:
        counties.sort(key=_search_order)
    return dict(section_name=section.name, made_on=made_on,
                headings=[cap.heading() for cap in capabilities], counties=counties)


# ========== CSV ==========
def _date_text(value):
    day = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{day:%b} {day.day}, {day.year}"


def _eoc_text(eocs, none):
    if eocs is None:
        return "Not shared"
    descriptions = []
    for eoc in eocs:
        lines = []
        for line in eoc["lines"]:
            what = " · ".join(filter(None, (line["band"], line["mode"], site_radio.FUNCTION_LABELS.get(line["function"]),
                                            site_radio.PATH_LABELS.get(line["path"]))))
            result = site_radio.RESULT_LABELS.get(line["result"])
            test = f"Last test {result} {_date_text(line['tested_on'])}" if result else "Not tested"
            lines.append(f"{what} ({EOC_LABELS[line['status']]}, {test})")
        descriptions.append(" · ".join([eoc["name"], none if eoc["status"] == "none_reported" else EOC_LABELS[eoc["status"]], POWER_LABELS[eoc["backup_power"]], *lines]))
    return "\n".join(descriptions) if descriptions else none


def csv_rows(data, *, backup_power, tested):
    yield ["County", "Capability", "Definition", "Members", "Reported", "Tested", "Not sure", "Not stated",
           "Active members", "EOCs", "Filters", "Made on"]
    # Members may have reported it without a test, so "Tested only" can't say nobody reported it.
    none = "None tested" if tested else "None reported"
    filters = " · ".join(label for enabled, label in ((backup_power, "On backup power"), (tested, "Tested only")) if enabled)
    for county in data["counties"]:
        for heading, cell in zip(data["headings"], county["cells"]):
            counts = cell["members"]
            if counts is None:
                summary = [MEMBER_LABELS[county["member_status"]], "", "", "", "", ""]
            else:
                shown = counts["tested"] if tested else counts["reported"]
                label = ("Tested" if tested else "Reported") if shown else none
                summary = [label, counts["reported"], counts["tested"], counts["needs_confirmation"],
                           counts["not_stated"], county["active_members"]]
            yield [county["name"], heading["label"], heading["definition"], *summary, _eoc_text(cell["eocs"], none),
                   filters, _date_text(data["made_on"])]
