"""The team's monthly report: ARRL ARES Form 2, the monthly EC report
(TEAM-MANAGEMENT-NOTES.md 5.5).

ARRL's instructions, https://ares.arrl.org/aresform2instructions.pdf (update of
11-13-2024, read 2026-12-23), are cited below by item number. ARRL's site has no
way for another program to fill the form in, so this produces each value, the
records behind it, and a record of what was submitted.

Who was there and for how long comes from teams/hours.py and nowhere else, so
this report and the Hours page agree. Everything here is read from the records
except what somebody types over (TeamMonthlyReport) and what was submitted
(TeamMonthlySubmission). No figure is rounded before it is stored: hours are
kept as whole minutes and cut to one decimal only to be shown.

build() returns plain JSON values, because a submitted month stores it whole.
"""
import hashlib
import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.models import CheckIn, DrillPlan, Team, TeamAppointment, TeamMembership, TeamSectionLink, TeamTagBoard
from app.teams import hours as H
from app.teams.constants import TEAMMATE_STAGES
from app.teams.maintenance import local_day
from app.teams.members import _is_current
from app.teams.titles import is_ec_title

# Stored with every submitted month. Change it with any change to which row an
# activity goes to or what an item counts: a submitted month is never recounted.
MAPPING_VERSION = "ARRL Form 2 of 11-13-2024, mapping 2"

# Where an activity is counted: items 5 and 7 (a net session), one of items
# 8 to 15, or nowhere.
NET_ROW, OFF_ROW = "net", "off"
CATEGORIES = {
    "8": "Exercises",
    "9": "Training events",
    "10": "Public service events",
    "11": "Community service events",
    "12": "Emergency events",
    "13": "SKYWARN events",
    "14": "Meetings",
    "15": "Unclassified events",
}
ROWS = (NET_ROW, *CATEGORIES, OFF_ROW)
# A net held at a business meeting is still a net session, so it counts in items
# 5 and 7 as well as in the meeting's row. ARRL's item 5 sends only "special
# training nets" and "other special nets" to the event items instead.
SESSION_ROWS = (NET_ROW, "14")

# Each event counts in one row, so with several purposes the first of these wins.
# ARRL's items 8 to 15 say what each row holds. Equipment maintenance goes to 10
# after ARRL's own example there, a clean-up day for the county's van.
PURPOSE_ROWS = (
    ("emergency", "12", "Emergency"),
    ("exercise", "8", "Exercise"),
    ("training", "9", "Training"),
    ("skywarn", "13", "SKYWARN"),
    ("public_service", "10", "Public service"),
    ("community_service", "11", "Community service"),
    ("business_meeting", "14", "Business meeting"),
    ("equipment_maintenance", "10", "Equipment maintenance"),
    ("other", "15", "Other"),
)

# The stages item 4 counts ("registered members in your group as of the end of
# the month"). Trainees are not counted.
MEMBER_STAGES = ("active", "reserve")

# ---------- The form, in its own order and numbering ----------
HEADER_ITEMS = {"section": ("1", "Section"), "jurisdiction": ("3", "Jurisdiction"),
                "ec_name": ("", "Emergency Coordinator")}
VALUE_ITEMS = {
    "members": ("4", "Total ARES members"),
    "net_sessions": ("5", "Net sessions held"),
    # ARRL item 6. ECTLogger records no liaison, so it is only ever typed.
    "nts_sessions": ("6", "Net sessions with an NTS liaison"),
    "net_participants": ("7", "Participants in nets"),
    **{f"{kind}_{row}": (row, f"{label}: {'number' if kind == 'count' else 'person-hours'}")
       for row, label in CATEGORIES.items() for kind in ("count", "hours")},
}
TEXT_ITEMS = {"activity_details": "Activity details", "comments": "Administrative and other comments"}


def one_decimal(minutes):
    """Hours as they are shown, rounded as the Hours page rounds them."""
    return round(minutes / 60, 1)


def _shown(drafted, typed):
    return dict(drafted=drafted, typed=typed, value=drafted if typed is None else typed)


# ========== WHERE AN ACTIVITY IS COUNTED ==========

def default_row(activity, purposes, has_drill):
    """(row, why). An activity nobody signed in on was most likely started by
    mistake (each kind starts with a purpose, so a purpose doesn't say it took
    place). Then the team's own purposes come first. A net with a drill plan
    and no purpose is a special training net, which ARRL's item 5 says to
    report under item 9."""
    if activity.net_id is None and not (
            activity.people or activity.missing or activity.unresolved or activity.not_counted):
        return OFF_ROW, "No sign-ins were recorded."
    for purpose, row, label in PURPOSE_ROWS:
        if purpose in purposes:
            also = " Its net also counts in items 5 and 7." if activity.net_id is not None and row in SESSION_ROWS else ""
            return row, f"Purpose: {label}.{also}"
    if activity.net_id is not None:
        if has_drill:
            return "9", "A net with a drill plan. ARRL counts special training nets in item 9."
        return NET_ROW, "A net."
    return "15", "No purpose set."


def recorded_purposes(activity, board_purposes):
    """The purposes of the activity's boards, or else of the time members reported."""
    return sorted(set(board_purposes)) or sorted({entry.purpose for entry in activity.entries})


# ========== ITEM 4 ==========

def members_at(roster, at):
    """(counted, unknown): the active and reserve members at this moment, and
    the records whose standing then the history can't say."""
    counted, unknown = [], []
    for member_id, member in roster.members.items():
        status = roster.standing(member_id, at)
        person = roster.people[member_id]
        if status == "teammate":
            stage = H.stage_at(member, roster.timelines[member_id], at)
            if stage in MEMBER_STAGES:
                counted.append(dict(person, stage=stage))
                continue
            if stage == "trainee":
                continue
            # A member who has since left, typed in later: active or trainee is not said.
            status = "membership_unknown"
        if status in H.UNRESOLVED:
            unknown.append(dict(person, reason=status, message=H.UNRESOLVED[status]))
    order = lambda row: ((row["callsign"] or row["name"] or "").casefold(), row["membership_id"])  # noqa: E731
    return sorted(counted, key=order), sorted(unknown, key=order)


# ========== WHAT THE TEAM'S SETTINGS CAN SAY ==========

async def _drafted_header(db, team_id, roster, today):
    """Section: the section team this team is linked to. Emergency Coordinator:
    the one current member titled EC. No setting holds the jurisdiction."""
    section = await db.scalar(
        select(Team.name).join(TeamSectionLink, TeamSectionLink.section_team_id == Team.id)
        .where(TeamSectionLink.team_id == team_id, TeamSectionLink.status == "active")
        .order_by(TeamSectionLink.id.desc()).limit(1))
    titled = (await db.scalars(
        select(TeamAppointment).join(TeamMembership, TeamMembership.id == TeamAppointment.membership_id)
        .where(TeamMembership.team_id == team_id, TeamMembership.stage.in_(TEAMMATE_STAGES),
               TeamAppointment.unit_id.is_(None)))).all()
    holders = {row.membership_id for row in titled if is_ec_title(row.title) and _is_current(row, today)}
    ec_name = ""
    if len(holders) == 1:
        person = roster.people[holders.pop()]
        ec_name = ", ".join(part for part in (person["name"], person["callsign"]) if part)
    return {"section": section or "", "jurisdiction": "", "ec_name": ec_name}


# ========== THE REPORT ==========

async def build(db, team, zone, month, instant, header, edits):
    """One month's figures and everything behind them. header: the team's
    TeamReportHeader or None. edits: the month's TeamMonthlyReport.edits.
    The same number of queries whatever the size."""
    first, last = H.parse_period(month)
    activities = await H.load_activities(db, team.id, zone, first, last, instant)
    board_ids = [board_id for a in activities for board_id in a.board_ids]
    net_ids = [a.net_id for a in activities if a.net_id is not None]
    purposes = dict((await db.execute(
        select(TeamTagBoard.id, TeamTagBoard.purposes).where(TeamTagBoard.id.in_(board_ids)))).all())
    drills = set((await db.scalars(select(DrillPlan.net_id).where(DrillPlan.net_id.in_(net_ids)))).all())
    # Item 7: one per station per net, however often it rechecked or whatever
    # places and channels it was logged on (services/station_rows.py keys a
    # station by this same callsign form). Guests and non-members count: the
    # item is "the total number of check-ins".
    stations = {}
    for net_id, callsign in (await db.execute(
            select(CheckIn.net_id, CheckIn.callsign).where(CheckIn.net_id.in_(net_ids)))).all():
        stations.setdefault(net_id, set()).add((callsign or "").strip().upper())

    roster = await H.load_stage_roster(db, team.id, zone, instant)
    today = local_day(instant, zone)
    over = last < today
    # The last second of the month by the team's clock, or now while it is running.
    month_end = datetime.combine(last + timedelta(days=1), time(), ZoneInfo(zone)) - timedelta(seconds=1)
    members, unknown = members_at(roster, min(month_end, instant))

    placements = edits.get("placements", {})
    rows = []
    for activity in activities:
        found = recorded_purposes(activity, [p for board_id in activity.board_ids for p in purposes.get(board_id) or []])
        automatic, why = default_row(activity, found, activity.net_id in drills)
        moved = placements.get(activity.key)
        row = moved["row"] if moved else automatic
        team_people = [dict(p.person, minutes=p.minutes) for p in activity.team]
        guests = [dict(p.person, minutes=p.minutes) for p in activity.externals]
        rows.append(dict(
            key=activity.key, name=activity.name, date=activity.day.isoformat(),
            started_at=activity.started_at.astimezone(ZoneInfo(zone)).isoformat(), open=activity.open,
            net_id=activity.net_id, board_ids=activity.board_ids,
            row=row, net_session=activity.net_id is not None and row in SESSION_ROWS, default_row=automatic, why=why, moved=moved is not None,
            reason=(moved or {}).get("reason") or (why if not moved and automatic == OFF_ROW else None),
            minutes=sum(p["minutes"] for p in team_people), people=team_people, guests=guests,
            stations=sorted(stations.get(activity.net_id, ())),
            missing=activity.missing, unconfirmed=activity.unconfirmed, unresolved=activity.unresolved))

    # ---------- Items 4 to 15 ----------
    held = [a for a in rows if a["net_session"]]
    computed = {"members": len(members), "net_sessions": len(held), "nts_sessions": None,
                "net_participants": sum(len(a["stations"]) for a in held)}
    minutes = {}
    for row in CATEGORIES:
        counted = [a for a in rows if a["row"] == row]
        computed[f"count_{row}"] = len(counted)
        minutes[f"hours_{row}"] = sum(a["minutes"] for a in counted)
        computed[f"hours_{row}"] = one_decimal(minutes[f"hours_{row}"])
    typed = edits.get("values", {})
    values = {key: dict(computed=computed[key], typed=typed.get(key), minutes=minutes.get(key),
                        value=computed[key] if typed.get(key) is None else typed[key]) for key in VALUE_ITEMS}

    # ---------- The two blocks of text, drafted from the names ----------
    events = [a for a in rows if a["row"] in CATEGORIES]
    drafted_texts = {
        "activity_details": "\n".join(
            f"{datetime.fromisoformat(a['date']):%b} {int(a['date'][8:])}: {a['name']} ({CATEGORIES[a['row']]})"
            for a in events),
        "comments": "; ".join(dict.fromkeys(a["name"] for a in events)),
    }
    texts = {key: _shown(drafted, edits.get("texts", {}).get(key)) for key, drafted in drafted_texts.items()}

    drafted_header = await _drafted_header(db, team.id, roster, today)
    header_values = {key: _shown(drafted, getattr(header, key, None)) for key, drafted in drafted_header.items()}

    entries = {(a["key"], issue["membership_id"], issue["reason"])
               for a in rows for issue in (*a["missing"], *a["unconfirmed"], *a["unresolved"])}
    return dict(
        month=month, categories=dict(CATEGORIES), first_day=first.isoformat(), last_day=last.isoformat(), timezone=zone, team_name=team.name,
        as_of=instant.astimezone(ZoneInfo(zone)).isoformat(), over=over, mapping_version=MAPPING_VERSION,
        header=header_values, values=values, texts=texts, activities=rows, members=members,
        unknown_members=unknown, attention_count=len(entries) + len(unknown))


def fingerprint(content):
    """Changes when anything on the page does, so a month is never submitted
    with figures its sender has not seen."""
    kept = {key: value for key, value in content.items() if key != "as_of"}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()


def changed(snapshot, live):
    """The items whose counted figure has changed since submitting. The typed
    values are frozen with the submission, so only the records can differ."""
    out = []
    for key, (item, label) in VALUE_ITEMS.items():
        was, now = snapshot["values"][key]["computed"], live["values"][key]["computed"]
        if was != now:
            out.append(dict(key=key, item=item, label=label, was=was, now=now))
    ids = lambda content: [row["membership_id"] for row in content["unknown_members"]]  # noqa: E731
    if ids(snapshot) != ids(live):
        out.append(dict(key="unknown_members", item="4", label="Members whose standing is not known",
                        was=len(snapshot["unknown_members"]), now=len(live["unknown_members"])))
    for key, label in TEXT_ITEMS.items():
        if snapshot["texts"][key]["drafted"] != live["texts"][key]["drafted"]:
            out.append(dict(key=key, item="", label=label, was=None, now=None))
    return out


# ========== CSV ==========

CSV_COLUMNS = ("Month", "Row", "Item", "Label", "Value", "Counted by ECTLogger", "Date", "Activity", "Activity ID",
               "Member ID", "Name", "Callsign", "Minutes", "Note")


def csv_rows(content, submitted):
    """One row per item in the form's order, then one per record behind it."""
    month = content["month"]

    def line(kind, item, label, value="", computed="", activity=None, person=None, minutes="", note=""):
        about = [activity["date"], activity["name"], activity["key"]] if activity else ["", "", ""]
        who = [person["membership_id"], person["name"], person["callsign"]] if person else ["", "", ""]
        return [month, kind, item, label, value, computed, *about, *who, minutes, note]

    def figure(key):
        item, label = VALUE_ITEMS[key]
        entry = content["values"][key]
        value = "" if entry["value"] is None else entry["value"]
        computed = "" if entry["computed"] is None else entry["computed"]
        return line("Item", item, label, value, computed, note="Typed in" if entry["typed"] is not None else "")

    status = "Submitted" if submitted else "Not submitted"
    yield line("Item", "1", "Section", content["header"]["section"]["value"])
    yield line("Item", "2", "Month", month, note=f"{status}. {content['mapping_version']}")
    yield line("Item", "3", "Jurisdiction", content["header"]["jurisdiction"]["value"])
    yield line("Item", "", "Emergency Coordinator", content["header"]["ec_name"]["value"])
    for key in ("members", "net_sessions", "nts_sessions", "net_participants"):
        yield figure(key)
    yield line("Item", "", TEXT_ITEMS["activity_details"], content["texts"]["activity_details"]["value"])
    for row in CATEGORIES:
        yield figure(f"count_{row}")
        yield figure(f"hours_{row}")
    yield line("Item", "", TEXT_ITEMS["comments"], content["texts"]["comments"]["value"])

    for member in content["members"]:
        yield line("Record", "4", "Member", person=member, note=member["stage"].capitalize())
    for member in content["unknown_members"]:
        yield line("Record", "4", "Not counted", person=member, note=member["message"])
    for activity in content["activities"]:
        if activity["net_session"]:
            yield line("Record", "5", "Net session", activity=activity)
            for callsign in activity["stations"]:
                yield line("Record", "7", "Station", activity=activity,
                           person=dict(membership_id="", name="", callsign=callsign))
        if activity["row"] == OFF_ROW:
            yield line("Record", "", "Left off the report", activity=activity, note=activity["reason"] or "")
        elif activity["row"] != NET_ROW:
            row, label = activity["row"], CATEGORIES[activity["row"]]
            if not activity["people"]:
                yield line("Record", row, label, activity=activity, minutes=0)
            for person in activity["people"]:
                yield line("Record", row, label, activity=activity, person=person, minutes=person["minutes"])
            for guest in activity["guests"]:
                yield line("Record", row, label, activity=activity, person=guest,
                           note=f"External guest, {guest['minutes']} minutes, not in person-hours")
        for issue in (*activity["missing"], *activity["unresolved"]):
            yield line("Record", "", "Time not counted", activity=activity, person=issue, note=issue["message"])
