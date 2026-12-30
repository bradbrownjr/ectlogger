"""Which county a check-in is for on a section's net, and the totals from it."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import CheckIn, Net, NetStatus, StationStatus, Team, TeamSectionCounty, TeamSectionLink
from app.services import section_check_ins as C, section_participation as P
from tests.conftest import auth_headers
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc).replace(microsecond=0)


def make_net(owner, team_id, name="Section net", ago=1, status=NetStatus.ACTIVE, **more):
    return Net(name=name, owner_id=owner.id, team_id=team_id, status=status, started_at=NOW - timedelta(hours=ago), **more)


def _as_production(engine):
    """Requests here use production's session settings. The test client's own
    session saves pending changes before each query, which hid a page that
    came back without the last net just made."""
    factory = sessionmaker(engine, class_=AsyncSessionLocal.class_,
                           **{k: v for k, v in AsyncSessionLocal.kw.items() if k != "bind"})

    async def _get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db


@pytest_asyncio.fixture
async def w(db, owner, engine, client):
    _as_production(engine)
    team, member, users, _ = await build(db, owner)
    section_id = await db.scalar(select(TeamSectionLink.section_team_id).where(TeamSectionLink.team_id == team.id))
    pine = TeamSectionCounty(section_team_id=section_id, team_id=team.id, name="Pine County", fields="{}")
    york = TeamSectionCounty(section_team_id=section_id, name="York County", fields="{}")
    waldo = TeamSectionCounty(section_team_id=section_id, name="Waldo County", fields="{}")
    net = make_net(users["section_lead"], section_id)
    plain = make_net(users["section_lead"], team.id, "County net")
    db.add_all([pine, york, waldo, net, plain])
    await db.commit()
    await db.refresh(net)  # as a request reads it: SQLite gives times back with no zone
    return SimpleNamespace(team=team, users=users, lead=users["section_lead"], section=section_id, pine=pine, york=york,
                           waldo=waldo, net=net, plain=plain)


async def check_in(client, w, callsign, net=None, user=None, **fields):
    response = await client.post(f"/api/check-ins/nets/{(net or w.net).id}/check-ins", headers=auth_headers(user or w.lead),
                                 json={"callsign": callsign, "name": "Op", "location": "Town", **fields})
    assert response.status_code in (200, 201), response.text
    return response.json()


async def add(db, net, callsign, minutes=0, **fields):
    db.add(CheckIn(net_id=net.id, callsign=callsign, name="", location="", status=StationStatus.CHECKED_IN,
                   checked_in_at=net.started_at + timedelta(minutes=minutes), **fields))


# ========== RECORDING ==========

async def test_a_county_is_linked_and_named(client, w):
    row = await check_in(client, w, "KC1AAA", represents_county_id=w.york.id, represents_remote=True)
    assert (row["represents"], row["represents_as"], row["represents_remote"]) == ("York County", "agency", True)
    typed = await check_in(client, w, "KC1BBB", represents="york county", represents_as="member")
    assert typed["represents_county_id"] == w.york.id and typed["represents"] == "York County"
    other = await check_in(client, w, "KC1CCC", represents="Red Cross")
    assert other["represents_county_id"] is None and other["represents"] == "Red Cross"


async def test_the_last_answer_is_used_when_nothing_is_said(client, db, w):
    later = make_net(w.lead, w.section, "Next week")
    db.add(later)
    await db.commit()
    await check_in(client, w, "KC1AAA", represents_county_id=w.york.id, represents_as="member", represents_remote=True)
    again = await check_in(client, w, "KC1AAA", net=later)
    assert (again["represents"], again["represents_as"], again["represents_remote"]) == ("York County", "member", True)
    fresh = await check_in(client, w, "KC1ZZZ", net=later)
    assert fresh["represents_as"] is None


async def test_any_other_net_stores_nothing(client, w):
    row = await check_in(client, w, "KC1AAA", net=w.plain, represents="York County", represents_as="agency")
    assert row["represents"] is None and row["represents_as"] is None
    choices = await client.get(f"/api/check-ins/nets/{w.plain.id}/section-choices", headers=auth_headers(w.lead))
    assert choices.status_code == 200 and choices.json() is None
    shown = await client.get(f"/api/nets/{w.plain.id}", headers=auth_headers(w.lead))
    assert shown.json()["section_net"] is False


async def test_the_form_gets_names_and_the_last_answer(client, w):
    await check_in(client, w, "KC1AAA", represents_county_id=w.york.id)
    path = f"/api/check-ins/nets/{w.net.id}/section-choices"
    found = (await client.get(path + "?callsign=kc1aaa", headers=auth_headers(w.users["stranger"]))).json()
    assert [c["name"] for c in found["counties"]] == ["Pine County", "Waldo County", "York County"]
    assert found["last"]["represents"] == "York County"
    assert (await client.get(path)).status_code in (401, 403)
    assert (await client.get(f"/api/nets/{w.net.id}")).json()["section_net"] is True


async def test_a_county_of_another_section_is_refused(client, db, w):
    other = TeamSectionCounty(section_team_id=w.team.id, name="Elsewhere", fields="{}")
    db.add(other)
    await db.commit()
    response = await client.post(f"/api/check-ins/nets/{w.net.id}/check-ins", headers=auth_headers(w.lead),
                                 json={"callsign": "KC1AAA", "name": "Op", "location": "", "represents_county_id": other.id})
    assert response.status_code == 400


async def test_an_edit_changes_only_what_it_sends(client, w):
    row = await check_in(client, w, "KC1AAA", represents_county_id=w.york.id, represents_as="member", represents_remote=True)
    path = f"/api/check-ins/check-ins/{row['id']}"
    named = (await client.put(path, headers=auth_headers(w.lead), json={"name": "Pat"})).json()
    assert named["represents"] == "York County"
    moved = (await client.put(path, headers=auth_headers(w.lead), json={"represents_county_id": w.pine.id})).json()
    assert (moved["represents"], moved["represents_as"], moved["represents_remote"]) == ("Pine County", "member", True)
    cleared = (await client.put(path, headers=auth_headers(w.lead), json={
        "represents": None, "represents_county_id": None, "represents_as": "iss"})).json()
    assert cleared["represents"] is None and cleared["represents_as"] == "iss"


async def test_csv_goes_out_and_comes_back(client, db, w):
    await check_in(client, w, "KC1AAA", represents_county_id=w.york.id, represents_as="member", represents_remote=True)
    await check_in(client, w, "KC1BBB")
    out = await client.get(f"/api/nets/{w.net.id}/export/csv", headers=auth_headers(w.lead))
    head, *rows = out.text.lstrip("\ufeff").splitlines()
    assert head.endswith("Checking In For,Checking In As,Remote")
    assert rows[0].endswith("York County,Team member,Yes") and rows[1].endswith(",,")
    plain = await client.get(f"/api/nets/{w.plain.id}/export/csv", headers=auth_headers(w.lead))
    assert "Checking In For" not in plain.text
    assert C.from_csv("York County", "Team member", "Yes") == {
        "represents": "York County", "represents_as": "member", "represents_remote": True}
    assert C.from_csv("", "", "") == {}


# ========== TOTALS ==========

@pytest_asyncio.fixture
async def held(db, w):
    """Two nets. KC1AAA for York on both, twice on the first; KC1BBB changed its answer."""
    second = make_net(w.lead, w.section, "Second net", ago=0.5, status=NetStatus.CLOSED)
    old = make_net(w.lead, w.section, "Old net", ago=24 * 40, status=NetStatus.CLOSED)
    planned = Net(name="Planned", owner_id=w.lead.id, team_id=w.section, status=NetStatus.SCHEDULED)
    db.add_all([second, old, planned])
    await db.flush()
    york = dict(represents="York County", represents_county_id=w.york.id, represents_as="agency")
    await add(db, w.net, "KC1AAA", 1, **york)
    await add(db, w.net, "kc1aaa", 9, is_recheck=True, **york)
    await add(db, w.net, "KC1BBB", 2, **york)
    await add(db, w.net, "KC1BBB", 8, is_recheck=True, represents="County", represents_as="member", represents_remote=True)
    await add(db, w.net, "KC1CCC", 3, represents="Red Cross", represents_as="agency")
    await add(db, w.net, "KC1DDD", 4, represents_as="iss")
    await add(db, w.net, "KC1EEE", 5)
    await add(db, second, "KC1AAA", 1, **york)
    await add(db, old, "KC1OLD", 1, **york)
    await db.commit()
    return SimpleNamespace(second=second, old=old)


async def test_counts(client, w, held):
    data = (await call(client, "GET", f"/{w.section}/net-check-ins", w.lead)).json()
    assert [net["name"] for net in data["nets"]] == ["Section net", "Second net"]
    assert (data["check_ins"], data["stations"], data["rechecks"]) == (6, 5, 2)
    assert (data["counties_heard"], data["counties"]) == (2, 3)
    lines = {line["name"]: line for line in data["lines"]}
    assert list(lines) == ["Pine County", "Waldo County", "York County", "Red Cross", "Independent support station", "General"]
    assert (lines["York County"]["check_ins"], lines["York County"]["nets"], lines["York County"]["rechecks"]) == (2, 2, 1)
    assert lines["York County"]["stations"] == ["KC1AAA"]
    # Its last answer named the county's linked team, so it counts for the county.
    assert lines["Pine County"]["stations"] == ["KC1BBB"] and lines["Pine County"]["remote"] == 1
    assert lines["Pine County"]["kinds"]["member"] == 1
    assert lines["Waldo County"]["check_ins"] == 0
    assert sum(line["check_ins"] for line in data["lines"]) == data["check_ins"]
    assert sum(net["check_ins"] for net in data["nets"]) == data["check_ins"]


async def test_picked_nets_and_days(client, w, held):
    path = f"/{w.section}/net-check-ins"
    one = (await call(client, "GET", f"{path}?net_id={held.second.id}", w.lead)).json()
    assert one["check_ins"] == 1 and len(one["nets"]) == 1 and len(one["available"]) == 2
    first = (NOW - timedelta(days=60)).date()
    longer = (await call(client, "GET", f"{path}?first={first}", w.lead)).json()
    assert longer["check_ins"] == 7
    assert (await call(client, "GET", f"{path}?first=2026-02-01&last=2026-01-01", w.lead)).status_code == 422


async def test_text_and_spreadsheet(client, w, held):
    text = await call(client, "GET", f"/{w.section}/net-check-ins.txt", w.lead)
    assert text.status_code == 200 and text.text.isascii()
    assert "York County: 2 (KC1AAA)" in text.text and "No check-ins: Waldo County" in text.text
    assert "Counties heard: 2 of 3" in text.text
    # The totals by kind, and -R after a station that was remote.
    totals = (await call(client, "GET", f"/{w.section}/net-check-ins", w.lead)).json()
    member = sum(line["kinds"]["member"] for line in totals["lines"])
    assert f"  Team member: {member}\r\n" in text.text and "KC1BBB-R" in text.text and "KC1AAA-R" not in text.text
    assert "-R: remote on at least one of these nets." in text.text
    sheet = (await call(client, "GET", f"/{w.section}/net-check-ins.csv", w.lead)).text
    assert "Red Cross,1,1,1,0,0,1,0,0,0,KC1CCC" in sheet


async def test_who_reads_the_totals(client, w, held):
    for viewer, status in (("section_lead", 200), ("support", 200), ("team_admin", 404), ("member", 404), ("stranger", 404)):
        response = await call(client, "GET", f"/{w.section}/net-check-ins", w.users[viewer])
        assert response.status_code == status or (status == 404 and response.status_code == 403), viewer
    assert (await call(client, "GET", f"/{w.team.id}/net-check-ins", w.users["team_admin"])).status_code in (403, 404)


async def test_a_county_reads_its_own(client, w, held):
    data = (await call(client, "GET", f"/{w.team.id}/section-net-check-ins", w.users["teammate"])).json()
    assert data["section_name"] == "Section"
    assert [[c["callsign"] for c in net["check_ins"]] for net in data["nets"]] == [["KC1BBB"], []]
    assert "KC1AAA" not in str(data)
    assert (await call(client, "GET", f"/{w.team.id}/section-net-check-ins", w.users["stranger"])).status_code in (403, 404)


async def test_a_demo_net_never_counts(client, db, w, held):
    w.net.is_demo = True
    await db.commit()
    data = (await call(client, "GET", f"/{w.section}/net-check-ins", w.lead)).json()
    assert data["check_ins"] == 1


async def test_a_team_off_the_list_is_a_line_of_its_own(db, w):
    await db.delete(w.pine)
    await db.flush()
    from app.teams.county_sheets import county_teams
    await add(db, w.net, "KC1BBB", 2, represents="County", represents_as="member")
    await db.commit()
    data = await P.tally(db, await county_teams(db, await db.get(Team, w.section)), [w.net])
    assert [(line["name"], line["check_ins"]) for line in data["lines"]] == [("County", 1), ("Waldo County", 0), ("York County", 0)]
