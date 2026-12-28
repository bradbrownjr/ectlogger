"""M1C-G gate: what a linked section's leader can read of a county team, probed
through the API (TEAM-MANAGEMENT-NOTES.md sections 5.22, 7 and 8).

test_teams_gate.py gives every route to people outside team B, with the section's
request still waiting. Here the link is active, so the section's leader holds the
one kind of access that crosses teams, and every route is tried again. READS is
the whole list of what opens; a route that starts to open fails here.
"""
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from app.models import (
    Team, TeamAppointment, TeamCountySheet, TeamGrant, TeamLocation, TeamMemberProfile, TeamMemberTag,
    TeamMembership, TeamPlannedActivity, TeamPolicySetting, TeamSectionLink, TeamServedAgency, TeamTagBoard,
)
from app.teams.service import create_team
from sqlalchemy import select, update
from tests import test_teams_gate as gate
from tests.test_teams_section_report import submission

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
MONTH = (NOW.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
DATES = {"start": NOW.isoformat(), "end": (NOW + timedelta(days=30)).isoformat()}
B = "/api/teams/{team_id}"

# Every GET on team B that the link opens.
READS = {
    B + "/county-sheet",     # section_share.county_sheet, and the EOCs' radio
    B + "/section-share",    # leadership, member list, meeting attendance
}
# Open to anyone signed in on a listed team. The leader gets the same answer they do.
ANYONE = {B + part for part in ("/attention", "/library", "/linked", "/me", "/radio-plans/channels")}
# And every change: applying to join, as anyone signed in may on a listed team, and taking that back.
WRITES = {B + "/applications", B + "/applications/mine/withdraw"}
# What each share carries, by a marker planted in world(). Read with that share on, gone with it off.
MARKERS = {
    "leadership": "Leader Lee",
    "member_list": "Member Mo",
    "county_sheet": "county-link-b-secret",
    "eoc_radio": "Team B EOC",
    "monthly_report": "form2-details-marker",
    "meeting_attendance": "Rep Remy",
    "capabilities": '"member_status":"shared"',
    "exercises": gate.exercise_gate_cases.NAME,
}
CALENDAR = "Shared plan marker"
# Never in anything a section reads, whatever is shared.
NEVER = (*(s for s in gate.SECRETS if s not in ("county-link-b-secret", "county-link-s-secret", "county-report-s-secret",
                                                gate.meeting_attendance_gate_cases.SECRET,
                                                gate.exercise_gate_cases.NAME)),
         "kept-back@example.com", "207-555-0177", "Unshared plan marker", "Imported EC")


async def _person(db, w, team, first, last, callsign, title=None, **profile):
    member = await gate._membership(db, team, first_name=first, last_name=last, callsign=callsign, **profile)
    if title:
        db.add(TeamAppointment(membership_id=member.id, title=title, created_at=NOW))
    return member


async def world(client, db):
    """The gate's world with everything seeded, team B linked to section S, and
    one marker for each thing a team may share."""
    w = await gate.build(db)
    await gate.seed_tag_board(db, w)
    await gate.seed_roster_template(db, w)
    await gate.seed_tag_device(db, w)
    for cases in (gate.guide_gate_cases, gate.radio_plan_gate_cases, gate.callout_gate_cases, gate.coverage_gate_cases,
                  gate.county_gate_cases, gate.procedure_gate_cases, gate.exercise_gate_cases, gate.incident_gate_cases,
                  gate.announcement_gate_cases):
        await cases.seed(db, w, gate.NOW)
    await gate.sweep_gate_cases.seed(client, db, w)
    await gate.meeting_attendance_gate_cases.seed(db, w)
    await gate.seed_maintenance(db, w)
    b, s = await db.get(Team, w.B), await db.get(Team, w.S)
    link = await db.get(TeamSectionLink, w.ids["link"])
    link.status, link.accepted_at = "active", NOW - timedelta(days=60)

    # One leader who agreed to share contact details with the section, one who didn't, and a member.
    await _person(db, w, b, "Leader", "Lee", "N1LEE", "EC", email="agreed@example.com", share_with_section=True)
    await _person(db, w, b, "Quiet", "Quinn", "N1QUI", "AEC", email="kept-back@example.com", phone_cell="207-555-0177")
    await _person(db, w, b, "Member", "Mo", "N1MOE")
    await _person(db, w, b, "Rep", "Remy", "N1REP", "Assistant EC")
    signed_in = await _person(db, w, s, "Rep", "At meeting", "N1REP")
    board = TeamTagBoard(team_id=w.S, name="Section meeting", opened_at=NOW - timedelta(days=2), kind="meeting",
                         closed_at=NOW - timedelta(days=2), is_meeting=True)
    db.add(board)
    await db.flush()
    db.add(TeamMemberTag(board_id=board.id, membership_id=signed_in.id, ordinal=1, state="out",
                         in_at=NOW - timedelta(days=2), out_at=NOW - timedelta(days=2)))

    # An EOC the team supports, one it doesn't, and a shelter: only the first may cross.
    line = [dict(band="2m", mode="Packet", function=None, path=None, tested_on=None, result=None)]
    eoc = await db.get(TeamLocation, w.ids["location"])
    eoc.radio_capabilities, eoc.backup_power = json.dumps(line), "fixed"
    hidden = await db.get(TeamLocation, w.ids["unstaffed_location"])
    hidden.location_type, hidden.radio_capabilities = "eoc", json.dumps(line)

    for name, shown in (("Shared plan marker", True), ("Unshared plan marker", False)):
        db.add(TeamPlannedActivity(
            team_id=w.B, regular_on=NOW.date(), kind="meeting", name=name, starts_at=NOW + timedelta(days=5),
            ends_at=NOW + timedelta(days=5, hours=2), place_text="planned-place-b-secret",
            details="planned-details-b-secret", created_at=NOW, on_section_calendar=shown))
    sent = submission(b, {"members": 9})
    sent.month = MONTH
    sent.snapshot = json.loads(json.dumps(sent.snapshot))
    sent.snapshot["texts"]["activity_details"]["value"] = "form2-details-marker"
    db.add(sent)

    other = await gate._user(db, "t_admin")
    w.uid["t_admin"] = other.id
    w.T = (await create_team(db, other, name="Section T", kind="section")).id
    await db.commit()
    return w


async def section_reads(client, w, actor="s_admin", section=None):
    """{name: text} of everything a section's leader has to read about its counties."""
    section = section or w.S
    headers = gate._headers(w.uid[actor])
    s, b = f"/api/teams/{section}", f"/api/teams/{w.B}"
    asks = {
        "share": (b + "/section-share", {}), "sheet": (b + "/county-sheet", {}),
        "counties": (s + "/counties", {}), "workbook": (s + "/counties/workbook", {}),
        "report": (s + "/section-report", {"month": MONTH}), "report csv": (s + "/section-report.csv", {"month": MONTH}),
        "attendance": (s + "/meeting-attendance", {}), "attendance csv": (s + "/meeting-attendance.csv", {}),
        "capabilities": (s + "/capabilities", {}), "capabilities csv": (s + "/capabilities.csv", {}),
        "exercises": (s + "/exercises", {}), "exercises csv": (s + "/exercises.csv", {}),
        "search": (s + "/capabilities", {"q": '{"modes":["Packet"]}'}),
        "calendar": (s + "/calendar", DATES), "calendar file": (s + "/calendar/download.ics", DATES),
    }
    out = {}
    for name, (url, params) in asks.items():
        response = await client.get(url, headers=headers, params=params)
        assert response.status_code in (200, 403, 404), (name, response.status_code, response.text[:200])
        assert response.status_code == 200 or name in ("share", "sheet"), (name, response.text[:200])
        out[name] = "" if response.status_code != 200 else _text(response)
    issued = await client.post(s + "/calendar/feed", headers=headers)
    assert issued.status_code == 200, issued.text
    feed = await client.get("/api/" + issued.json()["url"].split("/api/", 1)[1])
    assert feed.status_code == 200
    out["calendar feed"] = _text(feed)
    return out


def _text(response):
    if response.content[:2] != b"PK":
        # iCalendar folds long lines (RFC 5545 section 3.1).
        return response.text.replace("\r\n ", "")
    with zipfile.ZipFile(io.BytesIO(response.content)) as book:
        return "\n".join(book.read(name).decode("utf-8", "replace") for name in book.namelist())


def places(reads, marker):
    return {name for name, text in reads.items() if marker in text}


async def _set_share(db, w, key, value):
    changed = await db.execute(update(TeamPolicySetting).where(
        TeamPolicySetting.team_id == w.B, TeamPolicySetting.key == f"section_share.{key}").values(value=json.dumps(value)))
    assert changed.rowcount == 1, key
    await db.commit()


async def test_linked_leader_opens_only_the_shared_routes(client, db):
    w = await world(client, db)
    opened, wrote, probed = set(), set(), 0
    before = await gate.fingerprint(db)
    for (method, path), case in sorted(gate.CASES.items(), key=lambda item: item[0]):
        params = case.params(w)
        if case.token or params.get("team_id") != w.B:
            continue
        body = await case.body(db, w) if case.body else None
        response = await gate._call(client, method, gate._url(path, params, case.query), w.uid["s_admin"], body, case.multipart)
        probed += 1
        found = [s for s in NEVER if s in _text(response)]
        assert not found, (method, path, found)
        if gate._ok(response):
            (opened if method == "GET" else wrote).add(path)
    assert probed > 150
    # The team's own page differs only in the two buttons the link gives.
    assert opened == READS | ANYONE | {B}
    for path in ANYONE | READS:
        url = gate._url(path, {"team_id": w.B})
        leader, stranger = [await client.get(url, headers=gate._headers(w.uid[who])) for who in ("s_admin", "stranger")]
        assert (stranger.status_code == 200 and stranger.text == leader.text) if path in ANYONE else stranger.status_code == 403
    assert wrote == WRITES
    after = await gate.fingerprint(db)
    assert {table for table in before if before[table] != after[table]} == {"team_applications"}


async def test_each_share_can_be_turned_off_by_itself(client, db):
    w = await world(client, db)
    everything = await section_reads(client, w)
    for name, text in everything.items():
        assert not [s for s in NEVER if s in text], (name, [s for s in NEVER if s in text])
    shown = {key: places(everything, marker) for key, marker in MARKERS.items()}
    # Each marker is read somewhere, or its absence below would mean nothing.
    assert all(shown.values()), shown
    assert places(everything, CALENDAR) == {"calendar", "calendar file", "calendar feed"}
    # Contact details follow each person's own choice, not the team's.
    assert places(everything, "agreed@example.com") and not places(everything, "kept-back@example.com")

    for key, marker in MARKERS.items():
        await _set_share(db, w, key, False)
        reads = await section_reads(client, w)
        left = places(reads, marker)
        assert left <= STILL_THERE.get(key, set()), (key, left)
        # Turning one off takes nothing else away.
        for other, other_marker in MARKERS.items():
            if other != key:
                assert places(reads, other_marker), (key, "also hid", other)
        await _set_share(db, w, key, True)


# A leader is on the member list too, and a representative is a leader.
STILL_THERE = {"leadership": {"share"}, "member_list": set(), "meeting_attendance": {"share", "sheet", "counties", "workbook"}}


@pytest.mark.parametrize("ending", ["ended", "pending", "archived"])
async def test_nothing_crosses_without_an_active_link(client, db, ending):
    w = await world(client, db)
    if ending == "archived":
        await db.execute(update(Team).where(Team.id == w.B).values(archived_at=NOW))
    else:
        await db.execute(update(TeamSectionLink).where(TeamSectionLink.id == w.ids["link"]).values(status=ending))
    await db.commit()
    reads = await section_reads(client, w)
    for marker in (*MARKERS.values(), CALENDAR, "agreed@example.com", *NEVER):
        assert not places(reads, marker), (marker, places(reads, marker))


async def test_another_sections_leader_reads_nothing(client, db):
    w = await world(client, db)
    reads = await section_reads(client, w, "t_admin", w.T)
    for marker in (*MARKERS.values(), CALENDAR, "agreed@example.com", *NEVER):
        assert not places(reads, marker), (marker, places(reads, marker))
    for path in ("/counties", "/counties/workbook", "/section-report", "/section-report.csv", "/meeting-attendance",
                 "/meeting-attendance.csv", "/capabilities", "/capabilities.csv", "/exercises", "/exercises.csv"):
        response = await client.get(f"/api/teams/{w.S}{path}", headers=gate._headers(w.uid["t_admin"]))
        assert response.status_code in (403, 404), (path, response.status_code)


async def test_only_the_sections_leaders_hold_the_access(client, db):
    """A plain member of the section team, and a leader whose grant was taken back, read none of it."""
    w = await world(client, db)
    member = await gate._user(db, "s_member")
    w.uid["s_member"] = member.id
    await gate._membership(db, await db.get(Team, w.S), member)
    await db.commit()

    async def refused(actor):
        for path in (f"{w.B}/section-share", f"{w.B}/county-sheet", f"{w.S}/counties", f"{w.S}/counties/workbook",
                     f"{w.S}/section-report", f"{w.S}/section-report.csv", f"{w.S}/meeting-attendance",
                     f"{w.S}/meeting-attendance.csv", f"{w.S}/capabilities", f"{w.S}/capabilities.csv",
                     f"{w.S}/exercises.csv"):
            response = await client.get(f"/api/teams/{path}", headers=gate._headers(w.uid[actor]))
            assert response.status_code in (403, 404), (actor, path, response.status_code)

    await refused("s_member")
    leader = await db.scalar(select(TeamMembership.id).where(
        TeamMembership.team_id == w.S, TeamMembership.user_id == w.uid["s_admin"]))
    await db.execute(update(TeamGrant).where(TeamGrant.membership_id == leader).values(revoked_at=NOW))
    await db.commit()
    await refused("s_admin")
