"""The team's printed binder (app/teams/binder.py).

Pinned:
- a leader's copy to hand out reads what a plain teammate reads, field for
  field, on every endpoint the binder uses
- reading as a teammate only takes away: never for an outsider, never a write
- a new library page is in the binder until someone leaves it out
- each member sees only their own copies
Synthetic data only.
"""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import (
    TeamAgencyContact, TeamAsset, TeamBinder, TeamHistory, TeamLibraryItem, TeamLocation, TeamMemberProfile, TeamMembership,
    TeamServedAgency, UserRole,
)
from tests.test_teams_custom_fields import build, call

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
PART = {"key": "roster", "title": "Roster and contacts", "digest": "0a1b"}
# Everything frontend/src/services/teamBinder.ts reads for a handout copy.
READS = ("roster", "library", "agencies", "locations", "radio-plans", "assets", "coverage")


async def stocked(db, owner):
    """A team whose every record holds something only its leaders read."""
    team, target, users, _ = await build(db, owner)
    mine = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id, TeamMembership.user_id == owner.id))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == mine.id))
    if profile is None:
        profile = TeamMemberProfile(membership_id=mine.id)
        db.add(profile)
    profile.phone_cell, profile.share_with_team = "207-555-0199-secret", False
    agency = TeamServedAgency(team_id=team.id, name="Example EMA", kind="emergency_management", notes="agency-secret", created_at=NOW)
    pages = {name: TeamLibraryItem(team_id=team.id, kind="page", title=name, category="procedure", body=f"{name} body", created_at=NOW,
                                   status=status, visibility=seen)
             for name, status, seen in (("Plan", "adopted", "members"), ("staff-secret", "adopted", "staff"), ("draft-secret", "draft", "members"))}
    db.add_all([agency, *pages.values(),
                TeamLocation(team_id=team.id, name="Shelter", location_type="shelter", is_supported=True, address="address-secret", created_at=NOW),
                TeamLocation(team_id=team.id, name="unstaffed-secret", location_type="shelter", is_supported=False, created_at=NOW),
                TeamAsset(team_id=team.id, name="Radio", category="radio", serial_number="serial-secret", notes="asset-secret",
                          condition="good", status="in_service", created_at=NOW)])
    await db.flush()
    db.add(TeamAgencyContact(agency_id=agency.id, name="Pat Example", phone="207-555-0188", notes="contact-secret", created_at=NOW))
    await db.commit()
    return team, users, pages


# ========== A COPY TO HAND OUT ==========

async def test_a_handout_reads_what_a_teammate_reads(client, db, owner):
    team, users, pages = await stocked(db, owner)
    paths = [f"/{team.id}/{name}" for name in READS] + [f"/{team.id}/library/{pages['Plan'].id}"]
    leaked = ""
    for path in paths:
        handout = await call(client, "GET", path, owner, params={"seen_by": "teammate"})
        teammate = await call(client, "GET", path, users["teammate"])
        assert handout.status_code == teammate.status_code == 200, path
        seen, own = handout.json(), teammate.json()
        if path.endswith("/roster"):
            # Everyone reads their own record; the copy has nobody's own.
            me = {(await db.scalar(select(TeamMembership.id).where(TeamMembership.team_id == team.id, TeamMembership.user_id == u.id)))
                  for u in (owner, users["teammate"])}
            seen, own = ([m for m in body["members"] if m["id"] not in me] for body in (seen, own))
        assert seen == own, path
        leaked += handout.text
        leaders = await call(client, "GET", path, owner)
        assert leaders.status_code == 200
    assert "-secret" not in leaked
    # The leader's own copy does hold them.
    assert "address-secret" in (await call(client, "GET", f"/{team.id}/locations", owner)).text
    for name in ("staff-secret", "draft-secret"):
        path = f"/{team.id}/library/{pages[name].id}"
        assert (await call(client, "GET", path, owner)).status_code == 200
        assert (await call(client, "GET", path, owner, params={"seen_by": "teammate"})).status_code == 404


async def test_reading_as_a_teammate_gives_an_outsider_nothing(client, db, owner):
    team, users, _ = await stocked(db, owner)
    for who in ("stranger", "section_lead", "support"):
        for name in READS:
            answer = await call(client, "GET", f"/{team.id}/{name}", users[who], params={"seen_by": "teammate"})
            assert answer.status_code == 404, (who, name)
    assert (await call(client, "GET", f"/{team.id}/roster", None, params={"seen_by": "teammate"})).status_code == 404


async def test_reading_as_a_teammate_never_writes_and_never_sticks(client, db, owner):
    team, _, _ = await stocked(db, owner)
    body = {"version": 0, "sections": ["roster"], "left_out": []}
    assert (await call(client, "PUT", f"/{team.id}/binder", owner, body, params={"seen_by": "teammate"})).status_code == 400
    assert (await call(client, "GET", f"/{team.id}/binder", owner, params={"seen_by": "teammate"})).json()["may_change"] is False
    assert (await call(client, "GET", f"/{team.id}/binder", owner)).json()["may_change"] is True


# ========== WHAT GOES IN IT ==========

async def test_the_choice_is_kept_and_a_new_page_goes_in(client, db, owner):
    team, users, pages = await stocked(db, owner)
    fresh = (await call(client, "GET", f"/{team.id}/binder", users["teammate"])).json()
    assert (fresh["sections"], fresh["version"], fresh["may_change"], fresh["may_print"], fresh["leader"]) == (None, 0, False, True, False)
    key = f"library:{pages['Plan'].id}"
    saved = await call(client, "PUT", f"/{team.id}/binder", owner,
                       {"version": 0, "sections": ["roster", "library", "roster"], "left_out": [key, "library:99999", "radio_plan:1"]})
    assert saved.status_code == 200
    # A page that isn't this team's is dropped.
    assert (saved.json()["sections"], saved.json()["left_out"], saved.json()["version"]) == (["roster", "library"], [key], 1)
    assert (await call(client, "PUT", f"/{team.id}/binder", owner, {"version": 0, "sections": ["roster"], "left_out": []})).status_code == 409
    # A page made later with the same id is a different page, and is in.
    row = await db.scalar(select(TeamBinder))
    pages["Plan"].created_at = row.updated_at + timedelta(minutes=1)
    await db.commit()
    assert (await call(client, "GET", f"/{team.id}/binder", owner)).json()["left_out"] == []


@pytest.mark.parametrize("body", [
    {"sections": []}, {"sections": ["passwords"]}, {"left_out": ["library:0"]}, {"left_out": ["roster:1"]}, {"left_out": ["library:x"]},
])
async def test_what_is_refused(client, db, owner, body):
    team, _, _ = await stocked(db, owner)
    sent = {"version": 0, "sections": ["roster"], "left_out": [], **body}
    assert (await call(client, "PUT", f"/{team.id}/binder", owner, sent)).status_code == 422


# ========== THE COPIES ==========

async def test_each_member_keeps_their_newest_copy_of_each_kind(client, db, owner):
    team, users, _ = await stocked(db, owner)
    path = f"/{team.id}/binder/copies"
    assert (await call(client, "POST", path, owner, {"kind": "own", "parts": [PART]})).status_code == 201
    await call(client, "POST", path, owner, {"kind": "team", "parts": [PART]})
    newest = {**PART, "digest": "ffff"}
    copies = (await call(client, "POST", path, owner, {"kind": "own", "parts": [newest]})).json()["copies"]
    assert [(copy["kind"], copy["parts"]) for copy in copies] == [("own", [newest]), ("team", [PART])]
    assert (await call(client, "GET", f"/{team.id}/binder", users["teammate"])).json()["copies"] == []
    await call(client, "POST", path, users["teammate"], {"kind": "own", "parts": [PART]})
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "binder.made").order_by(TeamHistory.id))).all()
    # Which copies hold a leader's view, and never what was in them.
    assert [json.loads(row.details) for row in rows] == [
        {"leader_copy": True, "parts": 1}, {"leader_copy": False, "parts": 1}, {"leader_copy": True, "parts": 1}, {"leader_copy": False, "parts": 1}]


async def test_support_reads_the_page_and_prints_nothing(client, db, owner):
    team, users, _ = await stocked(db, owner)
    page = await call(client, "GET", f"/{team.id}/binder", users["support"])
    assert page.status_code == 200 and page.json()["may_print"] is False
    assert (await call(client, "POST", f"/{team.id}/binder/copies", users["support"], {"kind": "own", "parts": [PART]})).status_code == 403
