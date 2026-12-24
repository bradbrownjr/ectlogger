"""A section's monthly report, ARRL Form 4 (app/teams/section_report.py; roadmap M1C-9).

Pinned:
- only submitted or typed-in months are added up; a county that hasn't reported,
  or left a figure out, is named and never counted as zero
- a team's activities, people and times never reach its section
- a submitted month keeps its figures whatever the counties do next

November 2026 by hand. Pine (its team submitted): 20 members, 4 nets, no NTS
figure, 31 check-ins, 2 exercises 7.5 h. York (typed in): 11 members, 5 nets,
1 with NTS, 1 exercise 3.1 h. Waldo hasn't reported. Knox has no EC.
Members 31, nets 9, NTS 1 without Pine, exercises 3 and 10.6 h.
Synthetic data only.
"""
import csv
import io
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.models import (
    AuditEvent, TeamHistory, TeamMonthlySubmission, TeamSectionCounty, TeamSectionCountyReport, TeamSectionLink,
    TeamSectionReport, User,
)
from app.teams import section_report as R
from app.teams.monthly_report import HEADER_ITEMS, MAPPING_VERSION, TEXT_ITEMS, VALUE_ITEMS
from app.teams.service import create_team
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
MONTH = "2026-11"
Q = f"?month={MONTH}"
PRIVATE = "KC1PRIVATE at the hidden shelter"
PINE = {"members": 20, "net_sessions": 4, "net_participants": 31, "count_8": 2, "hours_8": 7.5}
YORK = {"members": 11, "net_sessions": 5, "nts_sessions": 1, "count_8": 1, "hours_8": 3.1}


def snapshot(values, ec="Pat Example, W1PINE", details="Nov 1: Night exercise (Exercises)", comments="Night exercise"):
    """What a team's submission stores, with the parts its section must never see."""
    text = lambda value: dict(drafted=value, typed=None, value=value)  # noqa: E731
    return dict(
        month=MONTH, header={**{key: text("") for key in HEADER_ITEMS}, "ec_name": text(ec)},
        values={key: dict(computed=values.get(key), typed=None, minutes=None, value=values.get(key)) for key in VALUE_ITEMS},
        texts=dict(zip(TEXT_ITEMS, (text(details), text(comments)))),
        activities=[dict(name=PRIVATE, people=[dict(name=PRIVATE)])], members=[dict(name=PRIVATE)], unknown_members=[])


def submission(team, values, **extra):
    return TeamMonthlySubmission(team_id=team.id, month=MONTH, submitted_at=NOW, submitted_by_label=PRIVATE,
                                 mapping_version=MAPPING_VERSION, snapshot=snapshot(values, **extra))


async def maine(client, db, owner):
    team, _, users, _ = await build(db, owner)
    sec = User(email="sec@example.com", callsign="W1SEC", name="Sec Example", is_active=True)
    db.add(sec)
    await db.flush()
    section = await create_team(db, sec, name="Example Section", kind="section")
    waldo = await create_team(db, users["stranger"], name="Waldo ARES")
    await db.flush()
    db.add_all([TeamSectionLink(team_id=one.id, section_team_id=section.id, status="active", requested_at=NOW) for one in (team, waldo)])
    counties = {name: TeamSectionCounty(section_team_id=section.id, name=name, fields="{}", version=1, vacant=name == "Knox",
                                        team_id=team.id if name == "Pine" else None) for name in ("Pine", "York", "Knox")}
    db.add_all([*counties.values(), submission(team, PINE)])
    await db.commit()
    return team, waldo, section, sec, users, counties


async def read(client, section, user, query=Q):
    response = await call(client, "GET", f"/{section.id}/section-report{query}", user)
    assert response.status_code == 200, response.text
    assert PRIVATE not in response.text
    return response.json()


async def enter(client, section, user, county, values=YORK, version=0, **extra):
    who = {"county_id": county.id} if isinstance(county, TeamSectionCounty) else {"team_id": county.id}
    return await call(client, "PUT", f"/{section.id}/section-report/counties{Q}", user,
                      {**who, "version": version, "values": values, "reporter": "Sam, W1YORK", **extra})


async def submit(client, section, user, page):
    return await call(client, "POST", f"/{section.id}/section-report/submit{Q}", user,
                      {"fingerprint": page["fingerprint"], "confirmed_missing": len(page["missing"])})


async def test_the_month_by_hand(client, db, owner):
    _, _, section, sec, _, counties = await maine(client, db, owner)
    first = await read(client, section, sec)
    assert {c["name"]: c["status"] for c in first["counties"]} == {
        "Knox": "vacant", "Pine": "reported", "Waldo ARES": "waiting", "York": "no_report"}
    assert first["missing"] == ["Waldo ARES", "York"] and first["vacant"] == ["Knox"]
    assert first["totals"]["nts_sessions"] == {"value": None, "not_stated": ["Pine"]}

    response = await enter(client, section, sec, counties["York"], comments="Parade")
    assert response.status_code == 200, response.text
    page = response.json()
    totals = {key: value["value"] for key, value in page["totals"].items() if value["value"] is not None}
    assert totals == {"members": 31, "net_sessions": 9, "nts_sessions": 1, "net_participants": 31, "count_8": 3, "hours_8": 10.6}
    assert page["totals"]["nts_sessions"]["not_stated"] == ["Pine"] and page["totals"]["net_participants"]["not_stated"] == ["York"]
    assert page["totals"]["count_12"] == {"value": None, "not_stated": ["Pine", "York"]}
    assert page["missing"] == ["Waldo ARES"]
    assert (page["reporters"], page["reporter_callsigns"], page["no_callsign"]) == (2, ["W1PINE", "W1YORK"], [])
    assert page["texts"]["comments"]["value"] == "Pine: Night exercise\nYork: Parade"
    assert page["texts"]["activity_details"]["value"] == "Pine\nNov 1: Night exercise (Exercises)"


async def test_no_reports_is_blank_not_zero(client, db, owner):
    _, _, section, sec, *_ = await maine(client, db, owner)
    page = await read(client, section, sec, "?month=2026-10")
    assert all(total == {"value": None, "not_stated": []} for total in page["totals"].values()) and page["reporters"] == 0


async def test_a_reopened_or_unshared_month_leaves_the_totals(client, db, owner):
    team, _, section, sec, _, _ = await maine(client, db, owner)
    row = await db.scalar(select(TeamMonthlySubmission))
    row.reopened_at = NOW
    await db.commit()
    page = await read(client, section, sec)
    assert page["missing"][0] == "Pine" and page["totals"]["members"]["value"] is None
    row.reopened_at = None
    await db.commit()
    settings = (await call(client, "GET", f"/{team.id}/settings", owner)).json()
    version = next(s["version"] for s in settings if s["key"] == "section_share.monthly_report")
    own = f"/{team.id}/monthly-report?month=2026-10"
    assert (await call(client, "GET", own, owner)).json()["section_reads"] in ("Section", "Example Section")
    await call(client, "PUT", f"/{team.id}/settings/section_share.monthly_report", owner, {"value": False, "version": version})
    page = await read(client, section, sec)
    pine = next(c for c in page["counties"] if c["name"] == "Pine")
    assert pine["status"] == "not_shared" and pine["values"]["members"] is None and pine["reporter"] == ""
    assert "Night exercise" not in json.dumps(page) and "Pine" in page["missing"]
    assert (await call(client, "GET", own, owner)).json()["section_reads"] is None


async def test_the_teams_own_report_replaces_what_the_section_typed(client, db, owner):
    _, waldo, section, sec, _, _ = await maine(client, db, owner)
    # Waldo isn't on the list yet: typing its figures puts it there.
    page = (await enter(client, section, sec, waldo, {"members": 7})).json()
    county = next(c for c in page["counties"] if c["name"] == "Waldo ARES")
    assert county["status"] == "entered" and county["county_id"] and page["totals"]["members"]["value"] == 27
    db.add(submission(waldo, {"members": 9}, ec="No callsign given"))
    await db.commit()
    page = await read(client, section, sec)
    county = next(c for c in page["counties"] if c["name"] == "Waldo ARES")
    assert (county["status"], county["entry_version"]) == ("reported", 1)
    assert page["totals"]["members"]["value"] == 29
    assert (page["reporters"], page["no_callsign"]) == (2, ["Waldo ARES"])


async def test_submitting_keeps_the_month(client, db, owner):
    team, waldo, section, sec, _, counties = await maine(client, db, owner)
    path = f"/{section.id}/section-report"
    page = await read(client, section, sec)
    wrong = await call(client, "POST", f"{path}/submit{Q}", sec, {"fingerprint": page["fingerprint"], "confirmed_missing": 0})
    assert wrong.status_code == 409 and "2 counties" in wrong.json()["detail"]
    await enter(client, section, sec, counties["York"])
    assert (await submit(client, section, sec, page)).status_code == 409  # it changed since
    page = await read(client, section, sec)
    done = (await submit(client, section, sec, page)).json()
    assert done["submitted"]["by"] and done["changed"] == [] and not done["actions"]["edit"]
    # Now the counties move on: Pine reopens, Waldo reports.
    (await db.scalar(select(TeamMonthlySubmission).where(TeamMonthlySubmission.team_id == team.id))).reopened_at = NOW
    db.add(submission(waldo, {"members": 9}))
    await db.commit()
    after = await read(client, section, sec)
    assert after["totals"]["members"]["value"] == 31 and after["missing"] == ["Waldo ARES"]
    assert after["changed"] == [{"name": "Pine", "what": "removed"}, {"name": "Waldo ARES", "what": "added"}]
    for method, url, body in (("PATCH", path + Q, {"version": 1, "positions": 3}),
                              ("DELETE", f"{path}/counties/{counties['York'].id}{Q}&version=1", None)):
        assert (await call(client, method, url, sec, body)).status_code == 409
    assert (await enter(client, section, sec, counties["York"], version=1)).status_code == 409
    again = (await call(client, "POST", f"{path}/reopen{Q}", sec)).json()
    assert again["submitted"] is None and again["totals"]["members"]["value"] == 20
    assert (await call(client, "POST", f"{path}/reopen{Q}", sec)).status_code == 409
    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.action.like("section_report.%")).order_by(TeamHistory.id))).all()
    assert actions == ["section_report.county_entered", "section_report.submitted", "section_report.reopened"]
    logged = (await db.scalars(select(AuditEvent.action).where(AuditEvent.action.like("team.section_report%")))).all()
    assert sorted(logged) == ["team.section_report_reopened", "team.section_report_submitted"]


async def test_a_listed_county_that_gets_a_team_is_the_same_county(client, db, owner):
    _, waldo, section, sec, _, _ = await maine(client, db, owner)
    db.add(submission(waldo, {"members": 9}))
    await db.commit()
    await submit(client, section, sec, await read(client, section, sec))
    db.add(TeamSectionCounty(section_team_id=section.id, name="Waldo", fields="{}", version=1, vacant=False, team_id=waldo.id))
    await db.commit()
    assert (await read(client, section, sec))["changed"] == []


async def test_the_sections_own_lines(client, db, owner):
    _, _, section, sec, _, _ = await maine(client, db, owner)
    path = f"/{section.id}/section-report"
    saved = (await call(client, "PATCH", path + Q, sec, {"version": 0, "positions": 14, "dec_callsigns": "w1dec, W1PINE", "comments": "Mine"})).json()
    assert (saved["positions"], saved["positions_carried"], saved["version"]) == (14, False, 1)
    # An EC who is also a DEC is one person.
    assert (saved["reporters"], saved["reporter_callsigns"]) == (2, ["W1PINE", "W1DEC"])
    assert saved["texts"]["comments"] == {"drafted": "Pine: Night exercise", "typed": "Mine", "value": "Mine"}
    assert (await call(client, "PATCH", path + Q, sec, {"version": 0, "positions": 1})).status_code == 409
    back = (await call(client, "PATCH", path + Q, sec, {"version": 1, "comments": None})).json()
    assert back["texts"]["comments"]["value"] == "Pine: Night exercise" and back["positions"] == 14
    later = await read(client, section, sec, "?month=2026-12")
    assert (later["positions"], later["positions_carried"], later["dec_callsigns"]) == (14, True, "")
    assert (await read(client, section, sec, "?month=2026-10"))["positions"] is None


async def test_typing_in_a_county(client, db, owner):
    _, waldo, section, sec, users, counties = await maine(client, db, owner)
    york = counties["York"]
    for values in ({}, {"members": None}, {"members": 1.5}, {"members": -1}, {"nonsense": 1}):
        assert (await enter(client, section, sec, york, values)).status_code == 422, values
    assert (await enter(client, section, sec, york)).status_code == 200
    assert (await enter(client, section, sec, york)).status_code == 409  # an old copy never replaces another
    path = f"/{section.id}/section-report/counties"
    both = {"county_id": york.id, "team_id": waldo.id, "version": 1, "values": {"members": 1}}
    assert (await call(client, "PUT", path + Q, sec, both)).status_code == 422
    unlinked = await create_team(db, users["member"], name="Not linked")
    await db.commit()
    assert (await enter(client, section, sec, unlinked)).status_code == 404
    assert (await call(client, "DELETE", f"{path}/{york.id}{Q}&version=2", sec)).status_code == 409
    assert "York" in (await call(client, "DELETE", f"{path}/{york.id}{Q}&version=1", sec)).json()["missing"]
    assert (await call(client, "DELETE", f"{path}/{york.id}{Q}&version=1", sec)).status_code == 404


async def test_removing_a_county_says_what_goes_with_it(client, db, owner):
    _, _, section, sec, _, counties = await maine(client, db, owner)
    york = counties["York"]
    await enter(client, section, sec, york)
    rows = (await call(client, "GET", f"/{section.id}/counties", sec)).json()["counties"]
    assert {row["name"]: row["typed_months"] for row in rows}["York"] == 1
    assert (await call(client, "DELETE", f"/{section.id}/counties/{york.id}?version=1", sec)).status_code == 204
    assert await db.scalar(select(func.count(TeamSectionCountyReport.id))) == 0


async def test_who_reads_and_writes(client, db, owner):
    team, _, section, sec, users, counties = await maine(client, db, owner)
    path = f"/{section.id}/section-report"
    for user in (owner, users["member"], users["stranger"], None):
        for method, url, body in (("GET", path + Q, None), ("GET", path + ".csv" + Q, None), ("PATCH", path + Q, {"version": 0, "positions": 1}),
                                  ("POST", f"{path}/reopen{Q}", None)):
            assert (await call(client, method, url, user, body)).status_code in (401, 403, 404), (method, url)
        assert (await enter(client, section, user, counties["York"])).status_code in (401, 403, 404)
    # A county team has no section report, even for its own administrator.
    assert (await call(client, "GET", f"/{team.id}/section-report{Q}", owner)).status_code == 403
    assert await db.scalar(select(func.count(TeamSectionReport.id))) == 0
    (await db.scalar(select(TeamSectionLink).where(TeamSectionLink.team_id == team.id, TeamSectionLink.section_team_id == section.id))).status = "ended"
    await db.commit()
    assert "W1PINE" not in json.dumps(await read(client, section, sec))


async def test_a_month_that_isnt_over_cant_be_submitted(client, db, owner):
    _, _, section, sec, *_ = await maine(client, db, owner)
    month = f"{NOW:%Y-%m}"
    page = await read(client, section, sec, f"?month={month}")
    assert not page["over"] and not page["actions"]["submit"]
    body = {"fingerprint": page["fingerprint"], "confirmed_missing": len(page["missing"])}
    assert (await call(client, "POST", f"/{section.id}/section-report/submit?month={month}", sec, body)).status_code == 409


async def test_the_csv(client, db, owner):
    _, _, section, sec, _, counties = await maine(client, db, owner)
    await enter(client, section, sec, counties["York"], comments="=1+1")
    response = await call(client, "GET", f"/{section.id}/section-report.csv{Q}", sec)
    assert response.headers["cache-control"] == "no-store" and PRIVATE not in response.text
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0] == ["Item", "", "Knox", "Pine", "Waldo ARES", "York", "Total"]
    assert rows[1][2:] == ["No EC", "Reported", "Not submitted yet", "Entered by the section", "Not submitted, incomplete"]
    members = next(row for row in rows if row[0] == "4")
    assert members[2:] == ["", "20", "", "11", "31"]
    assert rows[-1][5] == "'=1+1" and len({len(row) for row in rows}) == 1


@pytest.mark.parametrize("text, expected", [
    ("Pat Example, W1PINE", ["W1PINE"]), ("kc1jmh and N1ABC, KC1JMH", ["KC1JMH", "N1ABC"]), ("VE1XYZ/P", ["VE1XYZ"]),
    ("2E0ABC", ["2E0ABC"]), ("Pat Example", []), ("", []), (None, []), ("Area 51 lead, 207-555-0101", []),
])
async def test_callsigns_in_text(text, expected):
    assert R.callsigns_in(text) == expected
