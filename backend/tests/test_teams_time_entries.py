"""Teams: time members report themselves (app/teams/hours.py, routers/teams_hours.py)
and the reminder about a monthly report (app/teams/report_reminders.py). Synthetic data only."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import TeamHistory, TeamPolicySetting, TeamTimeEntry
from app.teams import report_reminders as R
from tests.test_teams_custom_fields import build, call
from tests.test_teams_hours import w  # noqa: F401 (a fixture)

pytestmark = pytest.mark.asyncio

VAN = {"what": "Cleaned the van", "purpose": "equipment_maintenance", "day": "2026-03-10"}


async def log(client, w, person, status=204, **fields):
    response = await call(client, "POST", f"/{w.team.id}/hours/entries", person.user, {**VAN, **fields})
    assert response.status_code == status, response.text
    return response


async def hours(client, w, user, period="2026-03"):
    response = await call(client, "GET", f"/{w.team.id}/hours?period={period}", user)
    assert response.status_code == 200, response.text
    return response.json()


async def test_it_counts_at_once_and_people_on_the_same_job_share_one_activity(client, db, w):
    # a: 90 minutes as a total, 20 travel. b: 09:00 to 10:30 the same day, typed in another case.
    a, b = await w.person("KC1AAA"), await w.person("KC1BBB")
    await db.commit()
    await log(client, w, a, minutes=90, travel_minutes=20)
    await log(client, w, b, what="cleaned  the VAN", start="09:00", end="10:30")
    await log(client, w, b, what="Updated the EMA computers", minutes=60)

    whole = await hours(client, w, w.lead)
    assert (whole["totals"]["minutes"], whole["totals"]["reported_minutes"], whole["totals"]["travel_minutes"]) == (240, 240, 20)
    van, computers = sorted(whole["activities"], key=lambda activity: -activity["totals"]["people"])
    assert van["name"] == "Cleaned the van" and van["totals"]["people"] == 2 and van["net_id"] is None and van["board_ids"] == []
    assert [(e["start"], e["end"], e["minutes"]) for e in van["entries"]] == [(None, None, 90), ("09:00:00", "10:30:00", 90)]
    # A teammate reads their own entries and nobody else's.
    own = await hours(client, w, a.user)
    assert [e["membership_id"] for activity in own["activities"] for e in activity["entries"]] == [a.id]
    assert own["actions"]["log_time"] and own["activities"][0]["entries"][0]["may_change"]

    # Form 2: one event each, by purpose, with everyone's hours.
    report = (await call(client, "GET", f"/{w.team.id}/monthly-report?month=2026-03", w.lead)).json()
    figures = {key: report["values"][key]["value"] for key in ("count_10", "hours_10")}
    assert figures == {"count_10": 2, "hours_10": 4.0}


async def test_a_minute_on_a_net_or_board_is_not_counted_again(client, db, w):
    # Net 19:00 to 20:00. Reported 18:30 to 20:30, so 60 of its 120 minutes are new.
    a = await w.person("KC1AAA")
    net = await w.net("03-10 19:00", "03-10 20:00")
    await w.check_in(net, a, "03-10 19:00")
    await db.commit()
    await log(client, w, a, start="18:30", end="20:30")
    person, = (await hours(client, w, w.lead))["people"]
    assert (person["net_minutes"], person["reported_minutes"], person["overlap_elsewhere_minutes"], person["minutes"]) == (60, 60, 60, 120)


async def test_an_entry_in_the_month_before_keeps_its_minutes(client, db, w):
    # 23:00 March 31 to 01:00, then 00:30 to 01:30 on April 1: April has 30 new minutes.
    a = await w.person("KC1AAA")
    await db.commit()
    await log(client, w, a, day="2026-03-31", start="23:00", end="01:00")
    await log(client, w, a, what="Loaded the trailer", day="2026-04-01", start="00:30", end="01:30")
    assert (await hours(client, w, w.lead, "2026-03"))["totals"]["minutes"] == 120
    assert (await hours(client, w, w.lead, "2026-04"))["totals"]["minutes"] == 30
    assert (await hours(client, w, w.lead, "2026"))["totals"]["minutes"] == 150


@pytest.mark.parametrize("fields", [
    {}, {"minutes": 0}, {"minutes": 1441}, {"start": "09:00"}, {"start": "09:00", "end": "09:00"},
    {"start": "09:00", "end": "10:00", "minutes": 60}, {"minutes": 60, "what": "  "}, {"minutes": 60, "purpose": "golf"},
    {"minutes": 60, "day": "2999-01-01"}, {"minutes": 60, "travel_minutes": -1}, {"minutes": 60, "day": "0206-03-10"}])
async def test_what_the_form_refuses(client, db, w, fields):
    a = await w.person("KC1AAA")
    await db.commit()
    await log(client, w, a, 422, **fields)


async def test_who_may_log_change_and_remove(client, db, w):
    a, b = await w.person("KC1AAA"), await w.person("KC1BBB")
    former = await w.person("KC1CCC", stage="historical")
    guest = await w.person("KC1DDD", stage="external")
    await db.commit()
    for outsider in (former, guest):
        await log(client, w, outsider, 404, minutes=30)  # an unlisted team
    await log(client, w, a, minutes=30)
    entry = await db.scalar(select(TeamTimeEntry))
    path = f"/{w.team.id}/hours/entries/{entry.id}"
    changed = {**VAN, "minutes": 45, "version": 1}
    # Another teammate can't tell it exists.
    assert (await call(client, "PUT", path, b.user, changed)).status_code == 404
    assert (await call(client, "DELETE", path + "?version=1", b.user)).status_code == 404
    assert (await call(client, "PUT", path, w.lead, changed)).status_code == 204
    assert (await call(client, "PUT", path, a.user, changed)).status_code == 409
    assert (await hours(client, w, w.lead))["totals"]["minutes"] == 45
    assert (await call(client, "DELETE", path + "?version=2", a.user)).status_code == 204
    assert (await hours(client, w, w.lead))["totals"]["minutes"] == 0
    actions = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("hours.%")).order_by(TeamHistory.id))).all()
    assert [row.action for row in actions] == ["hours.time_logged", "hours.time_changed", "hours.time_removed"]
    assert json.loads(actions[1].details)["was"]["minutes"] == 30


async def test_a_roster_manager_over_units_changes_their_own_people_only(client, db, owner):
    team, target, users, _ = await build(db, owner)
    entry = TeamTimeEntry(team_id=team.id, membership_id=target.id, what="Van", purpose="other", day=date(2026, 3, 10),
                          minutes=30, travel_minutes=0, created_at=datetime.now(timezone.utc))
    db.add(entry)
    await db.commit()
    path = f"/{team.id}/hours/entries/{entry.id}?version=1"
    assert (await call(client, "DELETE", path, users["unit_out"])).status_code == 404
    assert (await call(client, "DELETE", path, users["unit_in"])).status_code == 204


# ========== THE MONTHLY REPORT REMINDER ==========

APRIL_2 = datetime(2026, 4, 2, 15, tzinfo=timezone.utc)


@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)
    monkeypatch.setattr("app.email.team_report.send_email", fake_send)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    return sent


async def ares(db, w):
    w.team.programs = json.dumps(["ares"])
    await db.commit()


async def remind(db, w, at):
    """How many went out. The job rolls back what it doesn't use, so read the team again after it."""
    sent = await R.send_report_reminders(db, at)
    for row in (w.team, w.lead):
        await db.refresh(row)
    return sent.get(w.team.id, 0)


async def test_reminded_weekly_until_the_month_is_marked(client, db, w, outbox):
    await ares(db, w)
    # Nothing recorded and never used: no email.
    assert await remind(db, w, APRIL_2) == 0 and outbox == []
    a = await w.person("KC1AAA")
    await db.commit()
    await log(client, w, a, minutes=60)
    assert await remind(db, w, APRIL_2) == 1
    mail, = outbox
    assert mail["to_email"] == w.lead.email and "March 2026" in mail["subject"]
    assert f"/teams/{w.team.id}/report?month=2026-03" in mail["html_content"]
    assert await remind(db, w, APRIL_2 + timedelta(days=6)) == 0
    assert await remind(db, w, APRIL_2 + timedelta(days=7)) == 1

    path = f"/{w.team.id}/monthly-report"
    live = (await call(client, "GET", path + "?month=2026-03", w.lead)).json()
    done = await call(client, "POST", path + "/submit?month=2026-03", w.lead, {
        "fingerprint": live["fingerprint"], "confirmed_attention": live["attention_count"]})
    assert done.status_code == 200, done.text
    assert await remind(db, w, APRIL_2 + timedelta(days=14)) == 0
    # April, the day it is over. The team has used the report, so an empty month is due one too.
    assert await remind(db, w, datetime(2026, 5, 1, 15, tzinfo=timezone.utc)) == 1


@pytest.mark.parametrize("why", ["not_ares", "turned_off", "archived", "opted_out", "email_off"])
async def test_when_no_reminder_is_sent(client, db, w, outbox, monkeypatch, why):
    await ares(db, w)
    a = await w.person("KC1AAA")
    await db.commit()
    await log(client, w, a, minutes=60)
    if why == "not_ares":
        w.team.programs = json.dumps(["cert"])
    elif why == "archived":
        w.team.archived_at = APRIL_2
    elif why == "opted_out":
        w.lead.email_notifications = False
    elif why == "email_off":
        monkeypatch.setattr("app.config.settings.email_enabled", False)
    else:
        row = await db.scalar(select(TeamPolicySetting).where(
            TeamPolicySetting.team_id == w.team.id, TeamPolicySetting.key == "report.reminders"))
        row.value = "false"
    await db.commit()
    assert await remind(db, w, APRIL_2) == 0 and outbox == []
    assert w.team.report_reminded_at is None


async def test_a_mistyped_year_is_refused_with_a_message(client, db, w):
    a = await w.person("KC1AAA")
    await db.commit()
    await log(client, w, a, status=422, day="9999-12-31", start="20:00", end="01:00")
    for start, end in (("0001-01-01T00:00:00+05:00", "0001-01-01T01:00:00+05:00"), ("9999-12-31T22:00:00-05:00", "9999-12-31T23:00:00-05:00")):
        times = {"kind": "drill", "name": "Drill", "starts_at": start, "ends_at": end}
        for path, extra in (("planned-activities", {}), ("tag-boards/meetings", {"channel": "in_person"})):
            assert (await call(client, "POST", f"/{w.team.id}/{path}", w.lead, {**times, **extra})).status_code == 422
