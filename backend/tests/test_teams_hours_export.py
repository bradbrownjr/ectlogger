"""Teams M4-3a: the hours page's periods, actions and CSV (routers/teams_hours.py).

What counts is tested in test_teams_hours.py. The world is its own: synthetic
data, times in America/New_York.
"""
import csv
import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models import TeamHistory
from app.teams import hours as H
from tests.test_teams_custom_fields import build, call
from tests.test_teams_hours import ZONE, World, use_zone, w  # noqa: F401 (w is a fixture)

pytestmark = pytest.mark.asyncio


def today():
    return datetime.now(ZoneInfo(ZONE)).date()


def table(response):
    assert response.status_code == 200, response.text
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


async def test_csv_rows_match_the_report(client, db, w):
    # Net 19:00 to 20:30 (90) under a board 19:30 to 21:00 (90) of its own: the
    # board keeps the shared hour, so the net has 30 (0.50 h) and the board 90
    # (1.50 h), with 60 already counted. The guest has 50 minutes (0.83 h) on
    # the net. The third person never tagged out of the board.
    a = await w.person("KC1AAAA")
    guest = await w.person("KC1GGGG", stage="external")
    open_visit = await w.person("=KC1X")
    net = await w.net("03-10 19:00", "03-10 20:30")
    board = await w.board("03-10 19:30", "03-10 21:00")
    await w.check_in(net, a, "03-10 19:00")
    await w.check_in(net, guest, "03-10 19:00", "03-10 19:50")
    await w.visit(board, a, "03-10 19:30", "03-10 21:00", travel_minutes=25)
    await w.visit(board, open_visit, "03-10 19:30")
    await db.commit()

    response = await call(client, "GET", f"/{w.team.id}/hours.csv?period=2026-03", w.lead)
    assert response.headers["content-type"].startswith("text/csv")
    assert re.search(r'filename="county-hours-2026-03-\d{4}-\d\d-\d\d\.csv"', response.headers["content-disposition"])
    rows = table(response)
    figures = ("Activity ID", "Member ID", "Member type", "Counted", "Source", "Minutes", "Hours",
               "Already counted minutes", "Travel minutes")
    assert [tuple(row[name] for name in figures) for row in rows] == [
        (f"net-{net.id}", str(a.id), "Team", "Yes", "Net", "30", "0.50", "60", "0"),
        (f"net-{net.id}", str(guest.id), "External guest", "Yes", "Net", "50", "0.83", "0", "0"),
        (f"board-{board.id}", str(a.id), "Team", "Yes", "Tag board", "90", "1.50", "0", "25"),
        (f"board-{board.id}", str(open_visit.id), "", "No", "Tag board", "", "", "", ""),
    ]
    assert rows[0]["Date"] == "2026-03-10" and rows[0]["Net ID"] == str(net.id) and rows[2]["Tag board IDs"] == str(board.id)
    assert rows[3]["Reason"] == H.MISSING["still_tagged_in"]
    # A callsign that reads as a formula is stored as text.
    assert rows[3]["Callsign"] == "'=KC1X"
    # The Team rows add up to the page's total.
    report = (await call(client, "GET", f"/{w.team.id}/hours?period=2026-03", w.lead)).json()
    assert sum(int(row["Minutes"]) for row in rows if row["Member type"] == "Team") == report["totals"]["minutes"] == 120

    entry, = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "roster.hours_exported"))).all()
    assert json.loads(entry.details) == {"period": "2026-03", "rows": 4}
    assert entry.actor_user_id == w.lead.id


async def test_export_and_page_follow_one_rule(client, db, owner):
    # build() gives the roster manager, a unit's manager, a member, a site admin
    # in admin mode, section leadership and a stranger.
    team, _, users, _ = await build(db, owner)
    hours, file = f"/{team.id}/hours", f"/{team.id}/hours.csv"
    await db.commit()

    # Whoever the page says may export, can. Everyone else is refused the file.
    staff = ("team_admin", "roster_mgr", "unit_in", "unit_out")
    for name in staff:
        body = (await call(client, "GET", hours, users[name])).json()
        assert body["actions"] == {"export_csv": True, "monthly_report": True, "log_time": True} and body["whole_team"], name
        assert (await call(client, "GET", file, users[name])).status_code == 200, name
    body = (await call(client, "GET", hours, users["member"])).json()
    assert body["actions"] == {"export_csv": False, "monthly_report": False, "log_time": True}
    for name in ("member", "teammate", "support", "section_lead", "stranger"):
        assert (await call(client, "GET", file, users[name])).status_code == 403, name
    assert (await call(client, "GET", file, None)).status_code == 403
    # A refused download is not history.
    written = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "roster.hours_exported"))).all()
    assert len(written) == len(staff)

    # The team page's action is the same rule as the page itself.
    for user in [*users.values(), None]:
        page = await call(client, "GET", f"/{team.id}", user)
        assert page.status_code == 200
        assert page.json()["actions"]["see_hours"] == ((await call(client, "GET", hours, user)).status_code == 200)

    team.discoverable = False
    await db.commit()
    assert (await call(client, "GET", file, users["stranger"])).status_code == 404


async def test_every_listed_person_has_a_record_the_viewer_may_open(client, db, w):
    # The page links names to records without asking again.
    a, b = await w.person("KC1AAAA"), await w.person("KC1BBBB")
    guest = await w.person("KC1GGGG", stage="external")
    net = await w.net("03-10 19:00", "03-10 20:00")
    for person in (a, b, guest):
        await w.check_in(net, person, "03-10 19:00")
    await db.commit()
    path = f"/{w.team.id}/hours?period=2026-03"
    for user in (w.lead, a.user):
        body = (await call(client, "GET", path, user)).json()
        listed = {row["membership_id"] for row in [*body["people"], *body.get("externals", [])]}
        assert listed == ({a.id, b.id, guest.id} if user is w.lead else {a.id})
        for member_id in listed:
            assert (await call(client, "GET", f"/{w.team.id}/members/{member_id}", user)).status_code == 200


async def test_relative_periods_use_the_team_day(client, db, w):
    await db.commit()
    month = today().replace(day=1)
    for query, expected in (("", month.strftime("%Y-%m")), ("?period=", month.strftime("%Y-%m")),
                            ("?period=last-month", (month - timedelta(days=1)).strftime("%Y-%m")),
                            ("?period=this-year", str(today().year))):
        body = (await call(client, "GET", f"/{w.team.id}/hours{query}", w.lead)).json()
        assert (body["period"], body["team_name"]) == (expected, "County"), query
        assert (await call(client, "GET", f"/{w.team.id}/hours.csv{query}", w.lead)).status_code == 200
    for path in ("hours", "hours.csv"):
        assert (await call(client, "GET", f"/{w.team.id}/{path}?period=next-month", w.lead)).status_code == 422


def test_record_reasons_in_the_app_are_server_reasons():
    source = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "utils" / "teamHours.ts").read_text()
    names = re.findall(r"'([a-z_]+)'", re.search(r"RECORD_REASONS: readonly string\[\] = \[(.*?)\]", source).group(1))
    assert names and set(names) <= set(H.UNRESOLVED)
