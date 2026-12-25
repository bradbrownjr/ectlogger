"""What works by radio from a place: the bands and modes, what each is used
for, and the last test (TEAM-MANAGEMENT-NOTES.md 5.23, roadmap M1C-3).

Maine's Section Emergency Coordinator asked what each county's EOC can work,
not what is in it. So this is a list of what works, never of equipment.

- The bands, modes, uses, Winlink paths and results are the member stations'
  own (stations.py). There is no second list.
- A line that isn't there says nothing. "Not stated" is never "no".
- SHARES: only whether the site takes part. CISA treats its frequencies and
  station list as For Official Use Only, so nothing else about it is asked for
  or stored.
- What a section reads is an EOC the team supports, while the team shares it
  (section_share.eoc_radio): its name, these lines, its backup power and
  SHARES. No address, note, equipment or other location, or that one exists.
"""
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.teams.stations import BANDS, FUNCTIONS, MODES, PATHS, combination_key, combination_problem

MAX_LINES = 40
SHARE_SETTING = "section_share.eoc_radio"
EOC = "eoc"

# The words of the app's own labels (frontend/src/utils/teamStations.ts, teamLocations.ts), for the workbook.
FUNCTION_LABELS = {
    "net_control": "Voice net control", "relay": "Relay", "messages": "Message origination and delivery",
    "winlink_client": "Winlink client", "winlink_rms": "Winlink RMS gateway", "packet_bbs": "Packet BBS",
    "aprs": "APRS", "other": "Other"}
PATH_LABELS = {"telnet": "Telnet (internet)", "rf_gateway": "RF to a gateway", "rf_peer": "RF peer-to-peer"}
RESULT_LABELS = {"worked": "worked", "partial": "partly worked", "failed": "failed"}
BACKUP_POWER_LABELS = {
    "none": "None", "generator_spot": "Place for a portable generator",
    "generator_inlet": "Inlet for a portable generator", "fixed": "Generator on site"}


# ========== CHECKS (schemas.SiteRadioLine, SiteRadioLines) ==========

def line_problem(line: dict):
    """The first rule one line breaks, in words, or None."""
    problem = combination_problem(line)
    if problem:
        return problem
    if (line["tested_on"] is None) != (line["result"] is None):
        return "A test needs both a date and a result."
    # A day's room, as station tests have: somebody ahead of UTC can enter their own today.
    if line["tested_on"] is not None and line["tested_on"] > datetime.now(timezone.utc).date() + timedelta(days=1):
        return "The date can't be in the future."
    return None


def lines_problem(lines: list[dict]):
    if len(lines) > MAX_LINES:
        return f"List at most {MAX_LINES}."
    if len({combination_key(line) for line in lines}) != len(lines):
        return "The same band, mode and use is listed twice."
    return None


def sort_key(line: dict):
    """By band, then mode, use and path, each in its own list's order; nothing chosen comes first."""
    at = lambda order, value: order.index(value) if value in order else -1  # noqa: E731
    return at(BANDS, line["band"]), at(MODES, line["mode"]), at(FUNCTIONS, line["function"]), at(PATHS, line["path"])


# ========== STORED FORM ==========

def stored(lines):
    """The JSON kept on the location, or None when nothing is stated."""
    return json.dumps(lines) if lines else None


def read_lines(text) -> list[dict]:
    return json.loads(text) if text else []


# ========== WHAT A SECTION READS ==========

async def eoc_radio(db, team_ids) -> dict:
    """{team id: [its supported EOCs, by name]}, with only what may cross to a
    section. The caller has already checked the link and the team's setting."""
    from app.models import TeamLocation as Location
    found = {team_id: [] for team_id in team_ids}
    rows = await db.execute(
        select(Location.team_id, Location.name, Location.radio_capabilities, Location.backup_power, Location.shares_station)
        .where(Location.team_id.in_(found), Location.location_type == EOC, Location.is_supported.is_(True),
               Location.archived_at.is_(None))
        .order_by(func.lower(Location.name), Location.id))
    for team_id, name, lines, backup_power, shares_station in rows:
        found[team_id].append(dict(name=name, lines=read_lines(lines), backup_power=backup_power,
                                   shares_station=shares_station))
    return found


def states_radio(eoc) -> bool:
    return bool(eoc and eoc["lines"])


# ========== IN WORDS, for the workbook ==========

def line_text(line) -> str:
    what = " ".join(part for part in (line["band"], line["mode"]) if part)
    use = ", ".join(part for part in (FUNCTION_LABELS.get(line["function"]), PATH_LABELS.get(line["path"])) if part)
    test = f"{RESULT_LABELS[line['result']]} {line['tested_on']}" if line["result"] else "not tested"
    return f"{what}{f' ({use})' if use else ''}: {test}"


def eoc_text(eoc, not_stated) -> str:
    shares = {True: "Yes", False: "No"}.get(eoc["shares_station"], not_stated)
    return "\n".join([
        *([line_text(line) for line in eoc["lines"]] or [f"What works from here: {not_stated.lower()}"]),
        f"Backup power: {BACKUP_POWER_LABELS.get(eoc['backup_power'], not_stated)}", f"SHARES: {shares}"])
