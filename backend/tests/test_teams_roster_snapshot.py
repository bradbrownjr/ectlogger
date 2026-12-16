"""The roster and its exports, byte for byte, for every kind of viewer.

Written before the roster's loading was batched (M1 review finding 20) and
left unchanged after it: the batching must change how many queries run,
never what anyone is shown. The expected output is
tests/fixtures/teams/roster_snapshot.json. To write it again after an
intended change to what the roster shows, run this file with
TEAMS_SNAPSHOT_WRITE=1 and read the diff before keeping it.

The second test holds the roster read to a fixed number of SQL statements,
however many members the team has.
"""
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import event, select

from app.models import (
    TeamAppointment, TeamGrant, TeamMemberInvite, TeamMemberProfile, TeamMembership, TeamUnit,
    TeamUnitAssignment, User, UserRole,
)
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
SNAPSHOT = Path(__file__).parent / "fixtures" / "teams" / "roster_snapshot.json"
T0 = datetime(2025, 3, 1, 12, 0, tzinfo=timezone.utc)
PAST, ENDED, FUTURE = date(2020, 1, 1), date(2021, 6, 30), date(2099, 1, 1)


async def _user(db, n, **values):
    user = User(email=f"user{n}@example.test", callsign=f"KC1S{n}", name=f"Person {n}", is_active=True, **values)
    db.add(user)
    await db.flush()
    return user


async def _record(db, team, user=None, *, stage="active", units=(), titles=(), grants=(), invite=None, **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=T0,
                            stage_changed_at=T0, joined_on=PAST,
                            historical_disposition="transferred" if stage == "historical" else None,
                            historical_on=ENDED if stage == "historical" else None)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, **profile))
    for unit, primary, ends in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, is_primary=primary,
                                  starts_on=PAST, ends_on=ends, created_at=T0))
    for title, ends in titles:
        db.add(TeamAppointment(membership_id=member.id, title=title, appointed_by="Section Manager",
                               starts_on=PAST, ends_on=ends, created_at=T0))
    for kind, unit, descend in grants:
        db.add(TeamGrant(membership_id=member.id, kind=kind, unit_id=unit.id if unit else None,
                         include_descendants=descend, granted_at=T0))
    if invite:
        email, used = invite
        db.add(TeamMemberInvite(membership_id=member.id, email=email, token_hash=email.ljust(64, "x")[:64],
                                sent_at=T0, expires_at=datetime(2099, 1, 1, tzinfo=timezone.utc),
                                used_at=T0 if used else None))
    await db.flush()
    return member


async def build_team(db, owner):
    """A team with every stage, nested units, current and past titles and
    units, open and used invites, both sharing choices, and one record of
    each viewer kind. Returns {viewer kind: user or None}."""
    team = await create_team(db, owner, name="Example County")
    team.discoverable = True
    own = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == owner.id))
    own.stage_changed_at, own.joined_on, own.created_at = T0, PAST, T0
    north = TeamUnit(team_id=team.id, name="North", created_at=T0)
    db.add(north)
    await db.flush()
    town = TeamUnit(team_id=team.id, name="North Town", parent_id=north.id, level=1, created_at=T0)
    south = TeamUnit(team_id=team.id, name="South", created_at=T0)
    db.add_all([town, south])
    await db.flush()

    rm, um, tm = await _user(db, 1), await _user(db, 2), await _user(db, 3, gmrs_callsign="WRAB123")
    support = await _user(db, 4, role=UserRole.ADMIN, mfa_enabled=True)
    stranger = await _user(db, 5)
    await _record(db, team, rm, grants=[("roster_manager", None, False)], share_with_team=True,
                  phone_cell="207-555-0101", email_mode="account")
    await _record(db, team, um, units=[(north, True, None)], grants=[("roster_manager", north, True)],
                  titles=[("AEC", None)], email_mode="own", email="um-team@example.test")
    await _record(db, team, tm, stage="trainee", units=[(south, False, None)], share_with_team=False,
                  phone_cell="207-555-0103", email_mode="account", skills="HF, packet")
    # Records with no account, one of each stage, in and out of the unit manager's units.
    await _record(db, team, stage="active", units=[(town, True, None), (south, False, ENDED)],
                  titles=[("EC", None), ("Net manager", ENDED)], first_name="Alex", last_name="Rivera",
                  callsign="N1ALXA", email="alex@example.test", phone_cell="207-555-0110", phone_home="207-555-0111",
                  ok_to_text=True, ok_to_call=False, address="1 Elm Street", town="Alfred", county="York",
                  share_with_team=True, share_with_section=True, deployment="willing",
                  participation='["home", "field"]', background_check="approved", background_check_on=PAST,
                  staff_note="Prefers evenings", invite=("alex@example.test", False))
    await _record(db, team, stage="reserve", units=[(south, True, None)], first_name="Blair", callsign="KB1BLRX",
                  email="blair@example.test", share_with_team=True, deployment="conditional",
                  invite=("blair-old@example.test", True))
    await _record(db, team, stage="interested", first_name="Casey", email="casey@example.test")
    await _record(db, team, stage="external", first_name="Drew", last_name="Agency")
    await _record(db, team, stage="historical", units=[(north, True, None)], first_name="Erin", last_name="Former",
                  callsign="W1ERNA", email="erin@example.test", share_with_team=True, staff_note="Moved away")
    await db.commit()
    return team, {"team_admin": owner, "roster_manager": rm, "unit_manager": um, "teammate": tm,
                  "support_admin": support, "stranger": stranger, "guest": None}


async def _get(client, path, user):
    headers = auth_headers(user) if user is not None else {}
    response = await client.get("/api/teams" + path, headers=headers)
    return {"status": response.status_code,
            "body": response.json() if "json" in response.headers.get("content-type", "") else response.text}


async def capture(client, team, viewers):
    out = {}
    for kind, user in viewers.items():
        view = {"roster": await _get(client, f"/{team.id}/roster", user)}
        for export in ("directory", "staff"):
            preview = await _get(client, f"/{team.id}/roster/export/preview?kind={export}", user)
            view[f"{export}_preview"] = preview
            view[f"{export}_default"] = await _get(client, f"/{team.id}/roster/export.csv?kind={export}", user)
            if preview["status"] == 200:
                every = ",".join(col["key"] for col in preview["body"]["available"])
                view[f"{export}_all_columns"] = await _get(
                    client, f"/{team.id}/roster/export.csv?kind={export}&fields={every}", user)
        out[kind] = view
    return out


async def test_roster_and_exports_match_the_snapshot_for_every_viewer(client, db, owner):
    team, viewers = await build_team(db, owner)
    result = json.loads(json.dumps(await capture(client, team, viewers), sort_keys=True))
    if os.environ.get("TEAMS_SNAPSHOT_WRITE"):
        SNAPSHOT.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    expected = json.loads(SNAPSHOT.read_text())
    for kind in expected:
        for view in expected[kind]:
            assert result[kind][view] == expected[kind][view], (kind, view)
    assert result.keys() == expected.keys()


# The most statements GET /roster may run for a 50-member team, whoever reads it.
ROSTER_STATEMENT_LIMIT = 15


async def test_the_roster_runs_a_fixed_number_of_queries(client, db, engine, owner):
    team = await create_team(db, owner, name="Big team")
    unit = TeamUnit(team_id=team.id, name="North", created_at=T0)
    db.add(unit)
    await db.flush()
    for n in range(49):
        user = await _user(db, 100 + n) if n % 2 else None
        await _record(db, team, user, units=[(unit, True, None)], titles=[("Member", None)],
                      first_name=f"M{n}", invite=(f"m{n}@example.test", False) if not user else None)
    await db.commit()

    statements = []

    def count(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    try:
        response = await client.get(f"/api/teams/{team.id}/roster", headers=auth_headers(owner))
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", count)
    assert response.status_code == 200 and len(response.json()["members"]) == 50
    print(f"\nGET /roster, 50 members: {len(statements)} SQL statements")
    assert len(statements) <= ROSTER_STATEMENT_LIMIT, len(statements)
