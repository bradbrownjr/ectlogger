"""A section addressing its counties' leaders (app/teams/county_leaders.py).

Pinned: which titles count; that the list follows the counties' rosters; that a
leader reads and answers the one deployment that names them and nothing else of
the section; that the section reads of them only what it already could; that a
link ended or sharing turned off stops all of it; that a county's agreement to
texts isn't the section's; and that one person is there, and told, once.
Synthetic data only.
"""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select, update

from app.models import (
    Team, TeamAppointment, TeamCalloutRecipient, TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamSectionCounty,
    TeamSectionLink, TeamUnit,
)
from app.teams import county_leaders as L
from app.teams import titles as T
from app.teams.callout_texts import sort_out
from tests.test_section_check_ins import NOW, w  # noqa: F401  (a section, Pine's team and two counties with none)
from tests.test_teams_agencies import _extra_user
from tests.test_teams_callout_emails import outbox  # noqa: F401
from tests.test_teams_custom_fields import _record, call

pytestmark = pytest.mark.asyncio
CELL, STAFF_NOTE, ASK = "207-555-0177", "Bad back", "Bring the go kit"
LEADERS = {"kind": "units", "groups": ["county_leaders"]}

EC = ("EC", "ec ", "Emergency Coordinator", "Emergency Coordinator (EC)", "County EC", "County Emergency Coordinator",
      "Acting EC", "EC, Cumberland", "ARES EC/CERT Comm Lead", "ARES Emergency Coordinator")
ASSISTANT = ("AEC", "Assistant Emergency Coordinator (AEC)", "AEC, Digital", "Asst. EC", "Deputy EC",
             "Alternate Emergency Coordinator")
NEITHER = ("DEC", "District Emergency Coordinator (DEC)", "SEC", "Section Emergency Coordinator (SEC)",
           "Assistant District Emergency Coordinator", "Assistant Section Emergency Coordinator (ASEC)", "OES",
           "Official Emergency Station", "Treasurer", "Executive Secretary", "Former EC", "EC Emeritus", "Net manager")


@pytest.mark.parametrize("title", EC + ASSISTANT + NEITHER + ("Backup leader",))
async def test_titles(title):
    assert T.is_ec_title(title) == (title in EC)
    assert T.is_county_leader_title(title) == (title not in NEITHER)


# ========== A SECTION WITH TWO COUNTY TEAMS ==========

async def titled(db, member, title, **dates):
    row = TeamAppointment(membership_id=member.id, title=title, created_at=NOW, **dates)
    db.add(row)
    await db.flush()
    return row


@pytest_asyncio.fixture
async def c(client, db, owner, w):  # noqa: F811
    """Pine: an EC with an account and an AEC with none. Oak: an EC with an account. York and Waldo: no team."""
    oak = Team(name="Oak County ARES", kind="team", programs="[]", discoverable=False, created_at=NOW, version=1)
    db.add(oak)
    await db.flush()
    db.add(TeamSectionLink(team_id=oak.id, section_team_id=w.section, status="active", requested_at=NOW))
    ec, oak_ec = await _extra_user(db, "pine-ec"), await _extra_user(db, "oak-ec")
    pine_row = await _record(db, w.team, ec, phone_cell=CELL, staff_note=STAFF_NOTE)
    aec_row = await _record(db, w.team, None, first_name="Avery", last_name="Paper", callsign="KC1AVE")
    oak_row = await _record(db, oak, oak_ec, first_name="Olive", last_name="Oak")
    await titled(db, pine_row, "Emergency Coordinator (EC)")
    await titled(db, aec_row, "AEC, Digital")
    await titled(db, oak_row, "EC")
    db.add(TeamUnit(team_id=w.section, name="Staff", level=1, created_at=NOW))
    await db.commit()
    w.client, w.db, w.oak, w.ec, w.oak_ec = client, db, oak, ec, oak_ec
    w.rows = SimpleNamespace(ec=pine_row, aec=aec_row, oak=oak_row)
    w.ids = {pine_row.id, aec_row.id, oak_row.id}
    return w


async def ask(c, method, path, user, body=None, status=200):
    response = await call(c.client, method, path, user, body)
    assert response.status_code == status, (response.status_code, response.text)
    return response.json() if response.content and status < 300 else response.text


async def opened(c, status=201, user=None, team=None, **extra):
    return await ask(c, "POST", f"/{team or c.section}/callouts", user or c.lead, {
        "title": "Ice storm", "stage": "standby", "instructions": ASK, "exercise": False, "audience": LEADERS, **extra}, status)


async def offer(c):
    return (await ask(c, "GET", f"/{c.section}/callouts/options", c.lead))["county_leaders"]


async def no_sharing(c, team_id):
    keys = [f"section_share.{key}" for key in ("leadership", "member_list")]
    await c.db.execute(delete(TeamPolicySetting).where(TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_(keys)))
    c.db.add_all([TeamPolicySetting(team_id=team_id, key=key, value="false", default_value="true", version=1, changed_at=NOW)
                  for key in keys])


def on(page):
    return {row["membership_id"] for row in page["people"]}


# ========== WHO IS ON THE LIST ==========

async def test_the_list_and_who_it_leaves_out(c):
    found = await offer(c)
    assert set(found["membership_ids"]) == c.ids and found["counties"] == 2
    assert found["left_out"] == [{"name": "Waldo County", "reason": "no_team"}, {"name": "York County", "reason": "no_team"}]
    await no_sharing(c, c.oak.id)
    for row in (await c.db.scalars(select(TeamAppointment).where(TeamAppointment.membership_id != c.rows.oak.id))).all():
        await c.db.delete(row)
    await c.db.commit()
    found = await offer(c)
    assert found["membership_ids"] == [] and found["counties"] == 0
    assert {(row["name"], row["reason"]) for row in found["left_out"]} >= {
        ("Oak County ARES", "not_shared"), ("Pine County", "no_leader")}
    await opened(c, 422)


async def test_titles_that_are_not_current_do_not_count(c):
    today = datetime.now(timezone.utc).date()
    for dates in ({"ends_on": today}, {"starts_on": today + timedelta(days=1)}, {"pending_since": NOW}):
        row = await _record(c.db, c.oak, None, first_name="Not", last_name="Now")
        await titled(c.db, row, "AEC", **dates)
    former = await _record(c.db, c.oak, None, stage="historical")
    await titled(c.db, former, "AEC")
    dec = await _record(c.db, c.oak, None, first_name="Dee")
    await titled(c.db, dec, "District Emergency Coordinator (DEC)")
    await c.db.commit()
    assert set((await offer(c))["membership_ids"]) == c.ids
    # A new one is on it with nothing changed by the section.
    new = await _record(c.db, c.oak, None, first_name="New")
    await titled(c.db, new, "Asst. EC", starts_on=date(2025, 1, 1))
    await c.db.commit()
    assert set((await offer(c))["membership_ids"]) == c.ids | {new.id}


async def test_one_person_is_there_once(c):
    # Pine's EC also leads Oak, and Oak's EC is on the section's own team.
    both = await _record(c.db, c.oak, c.ec)
    await titled(c.db, both, "AEC")
    section = await c.db.get(Team, c.section)
    own = await _record(c.db, section, c.oak_ec)
    await c.db.commit()
    found = set((await offer(c))["membership_ids"])
    assert found == {c.rows.ec.id, c.rows.aec.id, own.id}
    page = await opened(c, audience={"kind": "units", "groups": ["county_leaders", "active"]})
    people = [row["membership_id"] for row in page["people"]]
    assert len(people) == len(set(people)) and set(people) >= found and both.id not in people and c.rows.oak.id not in people


async def test_only_a_section_has_the_choice(c):
    admin = c.users["team_admin"]
    refused = await opened(c, 422, admin, c.team.id)
    assert "Only a section team" in refused
    assert (await ask(c, "GET", f"/{c.team.id}/callouts/options", admin))["county_leaders"] is None
    member = await _extra_user(c.db, "section-member")
    await _record(c.db, await c.db.get(Team, c.section), member)
    await c.db.commit()
    await opened(c, 403, member)


# ========== WHAT EACH OF THEM SEES ==========

async def test_what_the_section_reads_of_a_leader(c):
    page = await opened(c)
    assert on(page) == c.ids and page["revision"]["audience"]["units"] == ["County leaders"]
    ec = next(row for row in page["people"] if row["membership_id"] == c.rows.ec.id)
    assert ec["county"] == c.team.name and ec["phones"] is None and ec["may_record"]
    assert CELL not in str(page) and STAFF_NOTE not in str(page)
    await c.db.execute(update(TeamMemberProfile).where(TeamMemberProfile.membership_id == c.rows.ec.id)
                       .values(share_with_section=True))
    await c.db.commit()
    page = await ask(c, "GET", f"/{c.section}/callouts/{page['id']}", c.lead)
    ec = next(row for row in page["people"] if row["membership_id"] == c.rows.ec.id)
    assert ec["phones"] == [{"kind": "cell", "number": CELL}] and STAFF_NOTE not in str(page)
    # The section writes down a call it made, without a word of it reaching the leader as a note.
    path = f"/{c.section}/callouts/{page['id']}"
    page = await ask(c, "POST", f"{path}/people/{c.rows.aec.id}/attempts", c.lead, {
        "revision": 1, "channel": "phone", "reached": True, "note": "Call back at six", "answer": {"answer": "available"}})
    assert page["counts"]["available"] == 1 and page["counts"]["reached"] == 1


async def test_a_leader_reads_and_answers_only_what_names_them(c):
    page = await opened(c)
    other = await opened(c, audience={"kind": "team"}, title="Section staff only")
    path = f"/{c.section}/callouts/{page['id']}"
    mine = await ask(c, "GET", path, c.ec)
    assert mine["section"] and mine["revision"]["instructions"] == ASK and mine["actions"]["answer"] and mine["included"]
    assert mine["people"] is None and mine["counts"] is None and mine["revision"]["audience"] is None
    assert mine["activity"] is None and mine["net"] is None
    assert "Avery" not in str(mine) and "Olive" not in str(mine)
    done = await ask(c, "POST", path + "/answer", c.ec, {"revision": 1, "answer": "available", "note": "After 6"})
    assert done["my_answers"][0]["answer"] == "available" and done["people"] is None
    lead = await ask(c, "GET", path, c.lead)
    assert lead["counts"]["available"] == 1 and lead["counts"]["no_answer"] == 2 and lead["section"] is None
    # Nothing else of the section's.
    assert (await call(c.client, "GET", f"/{c.section}/callouts/{other['id']}", c.ec)).status_code in (403, 404)
    for rest in ("callouts", "callouts/options", "roster", "incidents"):
        assert (await call(c.client, "GET", f"/{c.section}/{rest}", c.ec)).status_code in (403, 404), rest
    for rest, body in (("/revisions", {"title": "x", "stage": "closed", "instructions": "x", "version": 1}),
                       (f"/people/{c.rows.oak.id}/answers", {"revision": 1, "channel": "phone", "answer": "available"}),
                       ("/people", {"version": 1, "membership_ids": [c.rows.oak.id]}), ("/printed", None)):
        assert (await call(c.client, "POST", path + rest, c.ec, body)).status_code in (403, 404), rest
    # Nobody else of the county, not its administrators, and no stranger.
    for who in ("teammate", "team_admin", "stranger"):
        assert (await call(c.client, "GET", path, c.users[who])).status_code in (403, 404), who
    assert (await call(c.client, "GET", path, None)).status_code in (401, 403, 404)
    # The id of a section's deployment, asked for as the county's own.
    await ask(c, "GET", f"/{c.team.id}/callouts/{page['id']}", c.ec, status=404)


async def test_it_is_listed_on_the_countys_own_page(c):
    page = await opened(c)
    listed = (await ask(c, "GET", f"/{c.team.id}/callouts", c.ec))["from_section"]
    assert [(row["id"], row["section"]["id"], row["included"], row["counts"]) for row in listed] == [
        (page["id"], c.section, True, None)]
    for who in ("teammate", "team_admin"):
        assert (await ask(c, "GET", f"/{c.team.id}/callouts", c.users[who]))["from_section"] == []
    # Taken off it: the last version that named them, and no answering.
    changed = await ask(c, "POST", f"/{c.section}/callouts/{page['id']}/revisions", c.lead, {
        "title": "Changed", "stage": "standby", "instructions": "Newer words", "version": page["version"],
        "audience": {"kind": "team"}})
    assert c.rows.ec.id not in on(changed)
    old = await ask(c, "GET", f"/{c.section}/callouts/{page['id']}", c.ec)
    assert old["revision"]["title"] == "Ice storm" and "Newer" not in str(old) and not old["actions"]["answer"]
    await ask(c, "POST", f"/{c.section}/callouts/{page['id']}/answer", c.ec, {"revision": 2, "answer": "available"}, 403)


# ========== WHEN THE SECTION MAY NO LONGER NAME THEM ==========

async def unlink(c):
    await c.db.execute(update(TeamSectionLink).where(TeamSectionLink.team_id == c.team.id).values(status="ended", ended_at=NOW))


async def stop_sharing(c):
    await no_sharing(c, c.team.id)


async def leave(c):
    await c.db.execute(update(TeamMembership).where(TeamMembership.id == c.rows.ec.id).values(
        stage="historical", historical_disposition="left", historical_on=date(2026, 1, 1)))


async def archive(c):
    await c.db.execute(update(Team).where(Team.id == c.team.id).values(archived_at=NOW))


@pytest.mark.parametrize("ends", [unlink, stop_sharing, leave, archive])
async def test_it_stops_when_the_county_stops(c, ends, outbox):  # noqa: F811
    await c.db.execute(update(TeamMemberProfile).where(TeamMemberProfile.membership_id == c.rows.ec.id)
                       .values(share_with_section=True))
    page = await opened(c)
    path = f"/{c.section}/callouts/{page['id']}"
    await ask(c, "POST", path + "/answer", c.ec, {"revision": 1, "answer": "available"})
    assert c.ec.email in {mail["to"] for mail in outbox}
    outbox.clear()
    await ends(c)
    await c.db.commit()
    assert (await call(c.client, "GET", path, c.ec)).status_code in (403, 404)
    assert (await call(c.client, "POST", path + "/answer", c.ec, {"revision": 1, "answer": "unavailable"})).status_code in (403, 404)
    assert (await ask(c, "GET", f"/{c.team.id}/callouts", c.ec, status=403 if ends is leave else 200)
            if ends is leave else (await ask(c, "GET", f"/{c.team.id}/callouts", c.ec))["from_section"] == [])
    after = await ask(c, "POST", path + "/revisions", c.lead, {
        "title": "Ice storm", "stage": "activated", "instructions": ASK, "version": page["version"]})
    ec = next(row for row in after["people"] if row["membership_id"] == c.rows.ec.id)
    # The section keeps who it was and what they said, and no way to call them.
    assert ec["left_team"] and ec["answers"] and ec["phones"] is None and CELL not in str(after)
    assert after["counts"]["left_team"] >= 1
    assert c.ec.email not in {mail["to"] for mail in outbox} and c.oak_ec.email in {mail["to"] for mail in outbox}


async def test_a_countys_people_cannot_be_added_by_id(c):
    page = await opened(c, audience={"kind": "team"})
    for mid in (c.rows.ec.id, c.rows.aec.id):
        await ask(c, "POST", f"/{c.section}/callouts/{page['id']}/people", c.lead,
                  {"version": page["version"], "membership_ids": [mid]}, 422)
        await opened(c, 422, audience={"kind": "people", "membership_ids": [mid]})


# ========== EMAIL, TEXTS, REMINDERS, DOWNLOAD ==========

async def test_each_is_emailed_once_and_their_switch_counts(c, outbox):  # noqa: F811
    c.oak_ec.notify_team_deployments = False
    await c.db.commit()
    await opened(c)
    assert [mail["to"] for mail in outbox] == [c.ec.email]
    assert f"/teams/{c.section}/deployments/" in outbox[0]["html"] and ASK not in outbox[0]["html"]


async def test_agreeing_to_a_countys_texts_is_not_agreeing_to_the_sections(c):
    from app.models import TextConsent, TextNumber
    from app.services import texting as X
    key = X.number_key("+12075550177")
    c.db.add_all([TextNumber(user_id=c.ec.id, number="+12075550177", number_key=key, confirmed_at=NOW, created_at=NOW),
                  TextConsent(user_id=c.ec.id, team_id=c.team.id, number_key=key, notice_version="1", notice_text="ok", agreed_at=NOW)])
    await c.db.execute(update(Team).values(texting_enabled=True))
    await c.db.commit()
    member = await c.db.get(TeamMembership, c.rows.ec.id)
    texts, without = await sort_out(c.db, c.section, [member])
    assert texts == [] and without == [(member, "not_signed_up")]
    assert len((await sort_out(c.db, c.team.id, [member]))[0]) == 1  # their own county may


async def test_net_reminders_reach_the_leaders(c):
    from app.models import Net, NetStatus
    from app.teams import incident_reminders as R
    made = await ask(c, "POST", f"/{c.section}/incidents", c.lead, {"name": "Storm", "kind": "real"}, 201)
    net = Net(name="MECN", owner_id=c.lead.id, team_id=c.section, incident_id=made["id"], status=NetStatus.SCHEDULED,
              scheduled_start_time=datetime.now(timezone.utc) + timedelta(minutes=8))
    c.db.add(net)
    await c.db.commit()
    body = {"version": 1, "minutes": 10, "groups": ["county_leaders"], "unit_ids": []}
    page = await ask(c, "PUT", f"/{c.section}/incidents/{made['id']}/reminders", c.lead, body)
    assert page["reminders"]["people"] == 2  # those with an account
    assert set((await R.due(c.db, datetime.now(timezone.utc)))[0][2]) == {c.ec.id, c.oak_ec.id}
    # Their own choice still wins, and a county team has no such group.
    await ask(c, "PUT", f"/{c.team.id}/incidents/{made['id']}/my-reminder", c.ec, {"minutes": 0})
    assert set((await R.due(c.db, datetime.now(timezone.utc)))[0][2]) == {c.oak_ec.id}
    await ask(c, "PUT", f"/{c.team.id}/incidents/{made['id']}/reminders", c.users["team_admin"], {**body, "version": 0}, 422)
    options = await ask(c, "GET", f"/{c.section}/incidents/{made['id']}/options", c.lead)
    assert options["county_leaders"]["counties"] == 2


async def test_a_members_download_has_what_they_told_the_section(c):
    from app.teams.callouts import own_download
    page = await opened(c)
    await ask(c, "POST", f"/{c.section}/callouts/{page['id']}/answer", c.ec, {"revision": 1, "answer": "available"})
    rows = await own_download(c.db, c.team.id, c.rows.ec.id)
    assert [(row["callout"], row["answer"]) for row in rows] == [("Ice storm", "available")]


async def test_a_section_that_does_not_choose_it_is_as_it_was(c):
    page = await opened(c, audience={"kind": "team"})
    assert not on(page) & c.ids and all(row["county"] is None for row in page["people"])
    assert await c.db.scalar(select(func.count(TeamCalloutRecipient.id)).where(
        TeamCalloutRecipient.membership_id.in_(c.ids))) == 0
    assert await c.db.scalar(select(func.count(TeamSectionCounty.id))) == 3
    assert L.GROUP == "county_leaders"
