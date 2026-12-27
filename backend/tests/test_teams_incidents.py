"""Incidents, their status boards and the reminders before their nets."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.models import (
    CheckIn, Incident, IncidentReminderSent, IncidentStatusReport, Net, NetRole, NetStatus, NetTemplate, StationStatus,
    Team, TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamSectionCounty, TeamTagBoard,
)
from app.teams import incident_reminders as R
from app.teams.deletion import purge_due_teams
from tests.test_section_check_ins import NOW, make_net, w  # noqa: F401  (the section, its counties and two nets)
from tests.test_teams_custom_fields import call

pytestmark = pytest.mark.asyncio
STORM = {"name": "December storm", "kind": "real", "agency": "State EMA", "agency_reference": "24-7"}


def iso(at):
    return at.isoformat()


@pytest_asyncio.fixture
async def i(client, db, w):  # noqa: F811
    made = await call(client, "POST", f"/{w.section}/incidents", w.lead, STORM)
    assert made.status_code == 201, made.text
    w.id = made.json()["id"]
    w.here, w.county = f"/{w.section}/incidents/{w.id}", f"/{w.team.id}/incidents/{w.id}"
    w.admin = w.users["team_admin"]
    return w


async def ok(client, method, path, user, body=None):
    response = await call(client, method, path, user, body)
    assert response.status_code in (200, 201), response.text
    return response.json()


async def attach(client, i, net, user=None, path=None):
    return await ok(client, "POST", (path or i.here) + "/links", user or i.lead, {"kind": "net", "id": net.id, "attached": True})


# ========== OPENING AND SEEING ONE ==========

async def test_open_change_close_reopen(client, i):
    page = await ok(client, "GET", i.here, i.lead)
    assert page["nets"] == [] and page["agency_reference"] == "24-7" and page["actions"]["manage"]
    closed = await ok(client, "PUT", i.here, i.lead, {**STORM, "version": page["version"], "closed": True})
    assert closed["closed_at"]
    assert (await call(client, "PUT", i.here, i.lead, {**STORM, "version": page["version"]})).status_code == 409
    refused = await call(client, "PUT", i.here + "/periods", i.lead, {"version": closed["version"], "periods": []})
    assert refused.status_code == 400
    again = await ok(client, "PUT", i.here, i.lead, {**STORM, "name": "Storm", "version": closed["version"]})
    assert again["closed_at"] is None and again["name"] == "Storm"


async def test_who_sees_and_who_manages(client, i):
    assert (await ok(client, "GET", f"/{i.team.id}/incidents", i.users["teammate"]))["incidents"][0]["name"] == STORM["name"]
    county = await ok(client, "GET", i.county, i.users["teammate"])
    assert county["actions"] == {"manage": False, "attach": False, "report_status": False}
    assert county["participation"] is None and county["reminders"] is None
    for user in (i.users["stranger"], None):
        assert (await call(client, "GET", i.here, user)).status_code in (401, 403, 404)
        assert (await call(client, "GET", i.county, user)).status_code in (401, 403, 404)
    # The county's lead takes part, but the incident is the section's.
    assert (await call(client, "PUT", i.county, i.admin, {**STORM, "version": 1})).status_code == 403
    assert (await call(client, "POST", f"/{i.team.id}/incidents", i.users["teammate"], STORM)).status_code == 403


async def test_a_countys_own_incident_is_not_its_sections(client, i):
    own = await ok(client, "POST", f"/{i.team.id}/incidents", i.admin, {"name": "Search", "kind": "drill"})
    assert own["participation"] is None and own["status"] is None
    assert (await call(client, "GET", f"/{i.section}/incidents/{own['id']}", i.lead)).status_code == 404
    assert "Search" not in str(await ok(client, "GET", f"/{i.section}/incidents", i.lead))


async def test_an_incident_closes_nothing(client, db, i):
    page = await attach(client, i, i.net)
    await ok(client, "PUT", i.here, i.lead, {**STORM, "version": page["version"], "closed": True})
    await db.refresh(i.net)
    assert i.net.status == NetStatus.ACTIVE


# ========== PERIODS AND NETS ==========

async def test_periods_and_the_net_in_each(client, db, i):
    page = await attach(client, i, i.net)
    start = i.net.started_at.replace(tzinfo=timezone.utc)
    periods = [{"starts_at": iso(start), "ends_at": iso(start + timedelta(hours=12))},
               {"starts_at": iso(start - timedelta(hours=12)), "ends_at": iso(start)}]
    page = await ok(client, "PUT", i.here + "/periods", i.lead, {"version": page["version"], "periods": periods})
    assert page["nets"][0]["period_id"] == page["periods"][1]["id"]  # on the boundary: the later one
    path, version = i.here + "/periods", page["version"]
    overlap = [{"starts_at": iso(start), "ends_at": iso(start + timedelta(hours=3))},
               {"starts_at": iso(start + timedelta(hours=2)), "ends_at": iso(start + timedelta(hours=4))}]
    assert (await call(client, "PUT", path, i.lead, {"version": version, "periods": overlap})).status_code == 422
    backwards = [{"starts_at": iso(start), "ends_at": iso(start)}]
    assert (await call(client, "PUT", path, i.lead, {"version": version, "periods": backwards})).status_code == 422
    # One with a report stays.
    kept = page["periods"][0]["id"]
    await ok(client, "POST", i.here + "/status", i.lead, {
        "period_id": kept, "county_id": i.york.id, "answers": [{"question": "EOC", "answer": "Open"}]})
    assert (await call(client, "PUT", path, i.lead, {"version": version, "periods": []})).status_code == 409


@pytest_asyncio.fixture
async def schedule(db, i):
    row = NetTemplate(name="Emergency net", owner_id=i.lead.id, team_id=i.section, schedule_type="ad_hoc", is_active=True)
    db.add(row)
    await db.commit()
    return row


async def test_a_days_nets_in_one_step(client, db, i, schedule):
    first = NOW + timedelta(hours=2)
    body = {"template_id": schedule.id, "starts": [iso(first + timedelta(hours=2 * n)) for n in range(4)]}
    page = await ok(client, "POST", i.here + "/nets", i.lead, body)
    assert [net["status"] for net in page["nets"]] == ["scheduled"] * 4
    made = (await db.scalars(select(Net).where(Net.incident_id == i.id))).all()
    assert all(net.template_id == schedule.id and net.team_id == i.section for net in made)
    assert not (await db.scalars(select(NetRole).where(NetRole.net_id.in_([net.id for net in made])))).all()
    assert len((await ok(client, "POST", i.here + "/nets", i.lead, body))["nets"]) == 4  # again: nothing new
    late = await call(client, "POST", i.here + "/nets", i.lead, {**body, "starts": [iso(NOW - timedelta(hours=1))]})
    assert late.status_code == 422
    # A county can't make nets from the section's schedule.
    assert (await call(client, "POST", i.county + "/nets", i.admin, body)).status_code == 422
    schedule.owner_id = i.admin.id
    await db.commit()
    assert (await call(client, "POST", i.here + "/nets", i.lead, body)).status_code == 403


async def test_a_net_with_no_time_yet(client, db, i):
    """A draft made by hand may have no start time. It attaches, and is listed last."""
    draft, planned = [Net(name=name, owner_id=i.lead.id, team_id=i.section, status=NetStatus.DRAFT, scheduled_start_time=at)
                      for name, at in (("Someday", None), ("Tonight", NOW + timedelta(hours=3)))]
    db.add_all([draft, planned])
    await db.commit()
    offered = (await ok(client, "GET", i.here + "/options", i.lead))["records"]
    assert next(row for row in offered if row["name"] == "Someday")["starts_at"] is None
    await attach(client, i, draft)
    page = await attach(client, i, planned)
    assert [(net["name"], net["period_id"]) for net in page["nets"]] == [("Tonight", None), ("Someday", None)]
    assert page["nets"][1]["starts_at"] is None


async def test_only_the_teams_own_records_attach(client, db, i):
    link = {"kind": "net", "id": i.plain.id, "attached": True}
    assert (await call(client, "POST", i.here + "/links", i.lead, link)).status_code == 404
    page = await attach(client, i, i.plain, i.admin, i.county)
    assert [net["name"] for net in page["nets"]] == ["County net"]
    other = await ok(client, "POST", f"/{i.team.id}/incidents", i.admin, {"name": "Other", "kind": "event"})
    taken = await call(client, "POST", f"/{i.team.id}/incidents/{other['id']}/links", i.admin, link)
    assert taken.status_code == 404
    off = await ok(client, "POST", i.county + "/links", i.admin, {**link, "attached": False})
    assert off["nets"] == []


async def test_a_county_keeps_its_records_from_the_section(client, db, i):
    board = TeamTagBoard(team_id=i.team.id, name="Shelter shift", opened_at=NOW, kind="activation")
    db.add(board)
    await db.commit()
    await attach(client, i, i.plain, i.admin, i.county)
    county = await ok(client, "POST", i.county + "/links", i.admin, {"kind": "activity", "id": board.id, "attached": True})
    assert [r["name"] for r in county["records"]] == ["Shelter shift"]
    section = await ok(client, "GET", i.here, i.lead)
    assert "Shelter shift" not in str(section)
    assert [net["name"] for net in section["nets"]] == ["County net"] and [t["name"] for t in section["teams"]] == ["County"]
    # The county team's choice not to share its nets.
    share = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == i.team.id, TeamPolicySetting.key == "section_share.net_participation"))
    share.value = "false"
    await db.commit()
    assert (await ok(client, "GET", i.here, i.lead))["nets"] == []
    assert [n["name"] for n in (await ok(client, "GET", i.county, i.admin))["nets"]] == ["County net"]


async def test_check_ins_by_county(client, db, i):
    await attach(client, i, i.net)
    for sign, county in (("KC1AAA", i.york), ("KC1BBB", i.pine)):
        db.add(CheckIn(net_id=i.net.id, callsign=sign, name="", location="", status=StationStatus.CHECKED_IN,
                       represents=county.name, represents_county_id=county.id, represents_as="agency"))
    await db.commit()
    section = await ok(client, "GET", i.here, i.lead)
    assert section["participation"]["check_ins"] == 2 and section["nets"][0]["check_ins"] == 2
    county = await ok(client, "GET", i.county, i.users["teammate"])
    assert county["own_check_ins"][0]["check_ins"][0]["callsign"] == "KC1BBB" and "KC1AAA" not in str(county)


# ========== STATUS BOARD ==========

def said(county, answer="Open", **more):
    return {"county_id": county.id, "answers": [{"question": "EOC", "answer": answer}], **more}


async def test_reports_are_added_never_changed(client, db, i):
    page = await ok(client, "POST", i.here + "/status", i.lead, said(i.york, reported_by="KC1AAA"))
    page = await ok(client, "POST", i.here + "/status", i.lead, said(i.york, "Closed"))
    counties = {c["name"]: c["reports"] for c in page["status"][0]["counties"]}
    assert [r["answers"][0]["answer"] for r in counties["York County"]] == ["Closed", "Open"]
    assert counties["Waldo County"] == []  # not heard
    raw = await db.scalar(select(func.min(IncidentStatusReport.id)))
    assert raw
    blank = await call(client, "POST", i.here + "/status", i.lead, said(i.york, ""))
    ahead = await call(client, "POST", i.here + "/status", i.lead, said(i.york, reported_at=iso(NOW + timedelta(hours=2))))
    assert blank.status_code == ahead.status_code == 422


async def test_who_enters_and_reads_a_status(client, db, i):
    await ok(client, "POST", i.here + "/status", i.lead, said(i.york, "Closed"))
    page = await ok(client, "POST", i.county + "/status", i.admin, said(i.pine))
    assert [c["name"] for c in page["status"][0]["counties"]] == ["Pine County"]
    assert page["own_county_id"] == i.pine.id
    assert (await call(client, "POST", i.county + "/status", i.admin, said(i.york))).status_code == 403
    assert (await call(client, "POST", i.county + "/status", i.users["teammate"], said(i.pine))).status_code == 403


async def test_net_control_on_the_section_enters_status(client, db, i):
    from tests.test_teams_custom_fields import _record
    await _record(db, SimpleNamespace(id=i.section), i.users["member"])
    await db.commit()
    user = i.users["member"]
    page = await ok(client, "GET", i.here, user)
    assert page["status"] is None and page["participation"] is None
    assert (await call(client, "POST", i.here + "/status", user, said(i.york))).status_code == 403
    db.add(NetRole(net_id=i.net.id, user_id=user.id, role="LOGGER", is_active=True))
    await db.commit()
    await attach(client, i, i.net)
    assert (await ok(client, "POST", i.here + "/status", user, said(i.york)))["status"]


async def test_questions_belong_to_the_section(client, i):
    path = f"/{i.section}/status-questions"
    start = await ok(client, "GET", path, i.lead)
    assert start["version"] == 0 and start["questions"][0]["question"] == "EOC"
    await ok(client, "POST", i.here + "/status", i.lead, said(i.york))
    new = await ok(client, "PUT", path, i.lead, {"version": 0, "questions": [{"question": "Roads", "choices": ["Clear", "Blocked"]}]})
    assert new["version"] == 1
    page = await ok(client, "GET", i.here, i.lead)
    assert page["questions"][0]["question"] == "Roads"
    york = next(c for c in page["status"][0]["counties"] if c["name"] == "York County")
    assert york["reports"][0]["answers"][0]["question"] == "EOC"
    assert (await call(client, "PUT", path, i.lead, {"version": 0, "questions": []})).status_code == 409
    assert (await ok(client, "PUT", path, i.lead, {"version": 1, "questions": []}))["version"] == 0
    assert (await call(client, "GET", path, i.admin)).status_code in (403, 404)


# ========== REMINDERS ==========

@pytest_asyncio.fixture
async def mail(monkeypatch):
    sent = []

    async def send(**kwargs):
        sent.append(kwargs)
        return True
    monkeypatch.setattr("app.email.incident_reminder.send_email", send)
    monkeypatch.setattr("app.config.settings.email_enabled", True)
    return sent


@pytest_asyncio.fixture
async def soon(client, db, i):
    """The section's net, ten minutes away, on the incident."""
    net = Net(name="1500 net", owner_id=i.lead.id, team_id=i.section, status=NetStatus.SCHEDULED, incident_id=i.id,
              scheduled_start_time=NOW + timedelta(minutes=10))
    db.add(net)
    await db.commit()
    await db.refresh(net)  # as the job reads it: SQLite gives times back with no zone
    return net


async def remind(client, i, minutes=15, groups=("active",), user=None, path=None, **more):
    return await ok(client, "PUT", (path or i.county) + "/reminders", user or i.admin,
                    {"version": 0, "minutes": minutes, "groups": list(groups), **more})


async def to(i, mail):
    names = {user.email: key for key, user in i.users.items()}
    return sorted(names[message["to_email"]] for message in mail)


async def set_group(db, i, key, stage="active", places="[]"):
    member = await db.scalar(select(TeamMembership).where(
        TeamMembership.team_id == i.team.id, TeamMembership.user_id == i.users[key].id))
    member.stage = stage
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    profile.participation = places


async def test_one_reminder_each_and_only_in_time(client, db, i, soon, mail):
    page = await remind(client, i)
    assert page["team_minutes"] == 15 and page["reminders"]["people"] > 1
    assert await R.send_due_reminders(db, NOW - timedelta(minutes=6)) == 0  # 16 minutes ahead
    sent = await R.send_due_reminders(db, NOW)
    assert sent == len(mail) == page["reminders"]["people"]
    assert "1500 net" in mail[0]["subject"] and f"/nets/{soon.id}" in mail[0]["html_content"]
    assert await R.send_due_reminders(db, NOW + timedelta(minutes=1)) == 0
    assert await db.scalar(select(func.count(IncidentReminderSent.id))) == sent


async def test_the_lead_picks_kinds_of_member(client, db, i, soon, mail):
    for key, stage, places in (("roster_mgr", "active", '["field"]'), ("unit_in", "active", '["home"]'),
                               ("unit_out", "reserve", "[]"), ("teammate", "trainee", "[]"), ("member", "reserve", '["home","remote"]'),
                               ("team_admin", "active", '["home","field"]')):
        await set_group(db, i, key, stage, places)
    await db.commit()
    expected = {"active": ["roster_mgr", "team_admin"], "iss": ["member", "unit_in"], "reserve": ["unit_out"], "trainee": ["teammate"]}
    version = 0
    for group, people in expected.items():
        page = await remind(client, i, groups=[group], version=version)
        version = page["reminders"]["version"]
        found = await R.due(db, NOW)
        names = {user.id: key for key, user in i.users.items()}
        assert sorted(names[uid] for uid in found[0][2]) == people, group
    assert (await call(client, "PUT", i.county + "/reminders", i.admin, {"version": version, "minutes": 15})).status_code == 422
    assert (await call(client, "PUT", i.county + "/reminders", i.users["teammate"],
                       {"version": version, "minutes": 15, "groups": ["active"]})).status_code == 403


async def test_a_deployment_goes_to_the_same_kinds(client, db, i):
    await set_group(db, i, "unit_in", "active", '["home"]')
    await set_group(db, i, "unit_out", "reserve")
    await db.commit()
    made = await call(client, "POST", f"/{i.team.id}/callouts", i.admin, {
        "title": "Storm", "stage": "standby", "instructions": "Say if you can help.", "exercise": True,
        "audience": {"kind": "units", "groups": ["iss", "reserve"]}})
    assert made.status_code == 201, made.text
    revision = made.json()["revision"]
    assert revision["audience"]["count"] == 2 and revision["audience"]["groups"] == ["iss", "reserve"]
    assert revision["audience"]["units"] == ["Independent support stations", "Reserve members"]
    unit_lead = await call(client, "POST", f"/{i.team.id}/callouts", i.users["unit_in"], {
        "title": "Storm", "stage": "standby", "instructions": "x", "exercise": True,
        "audience": {"kind": "units", "groups": ["reserve"]}})
    assert unit_lead.status_code == 403


async def test_a_persons_own_choice_wins(client, db, i, soon, mail):
    await remind(client, i, minutes=5)
    mine = await ok(client, "PUT", i.county + "/my-reminder", i.users["teammate"], {"minutes": 30})
    assert mine["own_minutes"] == 30 and mine["team_minutes"] == 5
    await R.send_due_reminders(db, NOW)
    assert await to(i, mail) == ["teammate"]
    await ok(client, "PUT", i.county + "/my-reminder", i.users["member"], {"minutes": 0})
    await R.send_due_reminders(db, NOW + timedelta(minutes=6))
    people = await to(i, mail)
    assert "member" not in people and people.count("teammate") == 1 and "team_admin" in people
    due = await client.get("/api/teams/nets-due")
    assert due.status_code == 200 and due.json() == []


async def test_profile_switches(client, db, i, soon, mail):
    i.users["teammate"].notify_team_deployments = False
    i.users["member"].email_notifications = False
    await db.commit()
    await remind(client, i)
    await R.send_due_reminders(db, NOW)
    assert not {"teammate", "member"} & set(await to(i, mail))
    # Asked for by the person: the team deployments switch isn't about it.
    mail.clear()
    await ok(client, "PUT", i.county + "/my-reminder", i.users["teammate"], {"minutes": 15})
    await R.send_due_reminders(db, NOW)
    assert await to(i, mail) == ["teammate"]


async def test_nothing_once_closed_started_or_cancelled(client, db, i, soon, mail):
    page = await remind(client, i)
    for change in ({"status": NetStatus.ACTIVE}, {"status": NetStatus.CANCELLED}):
        for name, value in change.items():
            setattr(soon, name, value)
        await db.commit()
        assert await R.due(db, NOW) == []
    soon.status = NetStatus.LOBBY
    await db.commit()
    assert await R.due(db, NOW)
    section = await ok(client, "GET", i.here, i.lead)
    await ok(client, "PUT", i.here, i.lead, {**STORM, "version": section["version"], "closed": True})
    assert await R.due(db, NOW) == [] and page


async def test_no_reminder_about_another_countys_net(client, db, i, mail):
    from app.teams.service import create_team
    from app.models import TeamSectionLink
    other = await create_team(db, i.users["stranger"], name="Other County")
    db.add(TeamSectionLink(team_id=other.id, section_team_id=i.section, status="active", requested_at=NOW, accepted_at=NOW))
    db.add(Net(name="Theirs", owner_id=i.users["stranger"].id, team_id=other.id, status=NetStatus.SCHEDULED, incident_id=i.id,
               scheduled_start_time=NOW + timedelta(minutes=10)))
    await db.commit()
    await remind(client, i)
    assert await R.due(db, NOW) == []
    assert "Theirs" not in str(await ok(client, "GET", i.county, i.admin))
    assert "Theirs" in str(await ok(client, "GET", i.here, i.lead))


async def test_the_notice_in_the_app(client, db, i, mail):
    db.add(Net(name="Soon", owner_id=i.lead.id, team_id=i.section, status=NetStatus.SCHEDULED, incident_id=i.id,
               scheduled_start_time=datetime.now(timezone.utc) + timedelta(minutes=9)))
    await db.commit()
    path = "/nets-due"
    assert (await call(client, "GET", path, i.users["teammate"])).json() == []
    await remind(client, i, minutes=10)
    assert [n["name"] for n in (await call(client, "GET", path, i.users["teammate"])).json()] == ["Soon"]
    assert (await call(client, "GET", path, i.users["stranger"])).json() == []


# ========== DELETING ==========

async def test_deleting_the_team_keeps_its_nets(client, db, i):
    await attach(client, i, i.net)
    await ok(client, "POST", i.here + "/status", i.lead, said(i.york))
    section = await db.get(Team, i.section)
    section.archived_at, section.delete_after = NOW, NOW - timedelta(days=1)
    await db.commit()
    assert await purge_due_teams(db, NOW + timedelta(minutes=1)) == [i.section]
    assert await db.scalar(select(func.count(Incident.id))) == 0
    net = await db.scalar(select(Net).where(Net.id == i.net.id).execution_options(populate_existing=True))
    assert net is not None and net.incident_id is None
