"""Roster import (Teams M2-1): upload, mapping, preview, decisions, commit,
re-import, reversal and retention, through the API.

Synthetic data only: example.com addresses, 555-01xx numbers, invented
names and callsigns.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text

from app.models import (
    Team, TeamExternalKey, TeamGrant, TeamHistory, TeamImportBatch, TeamImportRow, TeamMemberInvite,
    TeamMemberProfile, TeamMembership, TeamPolicySetting, TeamUnit, TeamUnitAssignment, TeamUnitNumber, User,
    UserRole,
)
from app.teams import access as A
from app.teams.imports.csvfile import MAX_BYTES, parse_csv
from app.teams.imports.service import DRAFT_DAYS
from app.teams.retention import apply_retention
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
# Contact values used below; none may reach history, row messages or the log.
SECRETS = ("ada@example.com", "555-0101", "555-0102", "555-0103", "1 Elm Street", "bea@example.com",
           "cal@example.com", "555-0177")


# ========== HELPERS ==========

async def make_user(db, key, role=UserRole.USER, **extra):
    user = User(email=f"{key}@example.com", callsign=f"N0{key[:3].upper()}", name=f"{key.title()} Tester",
                role=role, is_active=True, **extra)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def make_team(db, owner, name="County"):
    team = await create_team(db, owner, name=name)
    team.discoverable = True
    await db.commit()
    return team


async def record(db, team, *, user=None, stage="active", **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage,
                            stage_changed_at=NOW, created_at=NOW)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own", **profile))
    await db.commit()
    return member


def csv_bytes(*lines, bom=False, newline="\r\n"):
    text = newline.join(lines) + newline
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")


async def call(client, method, path, user, body=None, **kwargs):
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, headers=auth_headers(user), **kwargs)


async def upload(client, team, user, data, name="roster.csv", **form):
    return await client.post(f"/api/teams/{team.id}/imports", headers=auth_headers(user),
                             files={"file": (name, data, "text/csv")}, data={"kind": "members", **form})


async def mapped(client, team, user, data, columns, **mapping):
    """Upload and save a mapping; returns the batch detail after mapping."""
    response = await upload(client, team, user, data)
    assert response.status_code == 201, response.text
    batch = response.json()
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", user,
                          {"version": batch["version"], "columns": columns, **mapping})
    assert response.status_code == 200, response.text
    return response.json()


async def rows_of(client, team, user, batch_id, outcome=None):
    params = {"limit": 200, **({"outcome": outcome} if outcome else {})}
    response = await call(client, "GET", f"/{team.id}/imports/{batch_id}/rows", user, params=params)
    assert response.status_code == 200, response.text
    return response.json()["rows"]


async def commit(client, team, user, batch):
    response = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", user,
                          {"version": batch["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def latest(client, team, user, batch_id):
    return (await call(client, "GET", f"/{team.id}/imports/{batch_id}", user)).json()


def items(row):
    return {item["field"]: item for item in row["items"]}


BASIC = {"First": "first_name", "Last": "last_name", "Call": "callsign", "Cell": "phone_cell", "Key": "key"}


# ========== READING THE FILE ==========

def test_csv_parsing_keeps_cells_as_written():
    data = csv_bytes(
        "Key,Name,Name,Notes,Cell",
        '007,"Doe, Ada","Ada ""Ace"" Doe","line one\nline two",0555-0101',
        ",,,,",
        '8,=SUM(A1:A2),+1,@cmd,-5',
        bom=True,
    )
    parsed = parse_csv(data)
    assert parsed.headers == ["Key", "Name", "Name (2)", "Notes", "Cell"]
    assert parsed.rows[0] == (2, ["007", "Doe, Ada", 'Ada "Ace" Doe', "line one\nline two", "0555-0101"])
    # The blank row 3 is skipped but counted, so row numbers are the file's own.
    assert parsed.rows[1] == (4, ["8", "=SUM(A1:A2)", "+1", "@cmd", "-5"])
    assert parse_csv(csv_bytes("A,B", "1,2", newline="\n")).rows == [(2, ["1", "2"])]
    assert parse_csv(csv_bytes("A,B", "1,2", newline="\r")).rows == [(2, ["1", "2"])]
    marked = parse_csv(csv_bytes("# ectlogger-teams-template members v1,", "A", "x"))
    assert marked.template_version == "members v1" and marked.headers == ["A"]


async def test_upload_limits_and_encoding(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    latin = "First,Last\r\nJos\xe9,Doe\r\n".encode("latin-1")
    response = await upload(client, team, owner, latin)
    assert response.status_code == 422 and response.json()["detail"] == "Save the file as CSV UTF-8 and try again."
    response = await upload(client, team, owner, b"A\r\n" + b"x" * (MAX_BYTES + 1))
    assert response.status_code == 413
    response = await upload(client, team, owner, csv_bytes("A", *(["x"] * 2001)))
    assert response.status_code == 422 and "2,000 rows" in response.json()["detail"]
    response = await upload(client, team, owner, csv_bytes(",".join(f"C{i}" for i in range(61)), "x"))
    assert response.status_code == 422 and "60 columns" in response.json()["detail"]
    response = await upload(client, team, owner, csv_bytes("A", "y" * 2001))
    assert response.status_code == 422 and "2,000 characters" in response.json()["detail"]
    response = await upload(client, team, owner, csv_bytes("# ectlogger-teams-template units v1", "A", "x"))
    assert response.status_code == 422

    response = await upload(client, team, owner, csv_bytes(
        "Key,First,Last,Cell,Notes", '0042,Ada,Doe,0555-0101,=HYPERLINK("x")', bom=True))
    assert response.status_code == 201, response.text
    batch = response.json()
    assert batch["status"] == "draft" and batch["counts"] == {"rows": 1, "unmapped": 1}
    assert batch["sample_rows"] == [{"row_number": 2, "cells": ["0042", "Ada", "Doe", "0555-0101", '=HYPERLINK("x")']}]
    assert batch["namespace"] == "Roster spreadsheet" and batch["mapping"] is None
    # Stored encrypted: the database holds no cell in plain text.
    stored = (await db.execute(text("SELECT raw FROM team_import_rows"))).scalar()
    assert stored.startswith("enc1:") and "Ada" not in stored


async def test_suggested_mapping_from_brads_headers(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    headers = ["LAST NAME", "FIRST NAME", "HAM CALL", "GMRS CALL", "EMA Call #", "ADDRESS", "Town", "COUNTY",
               "Home number", "Cell number", "OKAY TO TEXT?", "Okay to call?", "EMAIL", "STATUS", "Background",
               "Other team memberships", "Call Sign", "IS-100"]
    response = await upload(client, team, owner, csv_bytes(",".join(headers), ",".join("x" * len(headers))))
    suggested = response.json()["suggested_mapping"]["columns"]
    assert suggested == {
        "LAST NAME": "last_name", "FIRST NAME": "first_name", "HAM CALL": "callsign",
        "GMRS CALL": "gmrs_callsign", "EMA Call #": "unit_number", "ADDRESS": "address", "Town": "town",
        "COUNTY": "county", "Home number": "phone_home", "Cell number": "phone_cell",
        "OKAY TO TEXT?": "ok_to_text", "Okay to call?": "ok_to_call", "EMAIL": "email", "STATUS": "stage",
        "Background": "skills", "Other team memberships": "other_memberships",
    }
    # A second callsign heading and an unknown one are left to the importer.
    assert "Call Sign" not in suggested and "IS-100" not in suggested
    other = await upload(client, team, owner, csv_bytes("Ham Call Sign,EMA #,HOME PHONE,CELL PHONE", "a,1,b,c"))
    assert other.json()["suggested_mapping"]["columns"] == {
        "Ham Call Sign": "callsign", "EMA #": "unit_number", "HOME PHONE": "phone_home", "CELL PHONE": "phone_cell"}


# ========== VALUES ==========

async def test_stage_value_maps(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,STATUS,Date left", "Ann,Active,", "Bo,Reserve,", "Cy,ISS,", "Di,Silent Key,",
                     "Ed,SK,2024-05-01")
    columns = {"First": "first_name", "STATUS": "stage", "Date left": "historical_on"}
    batch = await mapped(client, team, owner, data, columns)
    # Required: with no value map every status is an error naming the column.
    rows = await rows_of(client, team, owner, batch["id"])
    assert {r["outcome"] for r in rows} == {"error"}
    assert rows[0]["messages"] == [{"column": "STATUS", "text": "Choose what this status means."}]
    needs = {v["value"]: v for v in batch["value_needs"][0]["values"]}
    assert needs["Active"]["suggestion"] == {"stage": "active"}
    assert needs["Reserve"]["suggestion"] == {"stage": "reserve"}
    assert needs["ISS"]["suggestion"] == {"stage": "active", "participation": ["home"]}
    assert needs["Silent Key"]["suggestion"] == {"stage": "historical", "historical_disposition": "silent_key"}
    assert needs["SK"]["suggestion"] == needs["Silent Key"]["suggestion"]

    maps = {"stage": {value: need["suggestion"] for value, need in needs.items()}}
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", owner,
                          {"version": batch["version"], "columns": columns, "value_maps": maps})
    assert response.status_code == 200, response.text
    batch = response.json()
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Ann"]["outcome"] == "create" and items(rows["Ann"])["stage"]["new"] == "active"
    assert items(rows["Bo"])["stage"]["new"] == "reserve"
    assert items(rows["Cy"])["participation"]["new"] == ["home"]
    # Silent Key with no date: the hand edit's own rule, never a guessed date.
    assert rows["Di"]["outcome"] == "error"
    assert rows["Ed"]["outcome"] == "create"
    assert items(rows["Ed"])["historical_disposition"]["new"] == "silent_key"
    result = await commit(client, team, owner, batch)
    assert result["counts"]["created"] == 4 and result["counts"]["error"] == 1 and result["reconciled"]
    stages = dict((await db.execute(select(TeamMemberProfile.first_name, TeamMembership.stage).join(
        TeamMembership, TeamMembership.id == TeamMemberProfile.membership_id).where(
        TeamMembership.team_id == team.id, TeamMemberProfile.first_name.is_not(None)))).all())
    assert stages == {"Ann": "active", "Bo": "reserve", "Cy": "active", "Ed": "historical"}
    cy = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Cy"))
    assert json.loads(cy.participation) == ["home"]


async def test_dates_are_never_guessed(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,Joined", "Ann,03/04/2020", "Bo,2021-07-09", "Cy,13/04/2020")
    columns = {"First": "first_name", "Joined": "joined_on"}
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Ann"]["messages"] == [{"column": "Joined", "text": "Choose the date format."}]
    # Valid only as D/M, but still not chosen: refused, never guessed.
    assert rows["Cy"]["outcome"] == "error"
    assert items(rows["Bo"])["joined_on"]["new"] == "2021-07-09"
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", owner,
                          {"version": batch["version"], "columns": columns, "date_format": "M/D/YYYY"})
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert items(rows["Ann"])["joined_on"]["new"] == "2020-03-04"
    assert rows["Cy"]["outcome"] == "error"  # month 13
    assert items(rows["Bo"])["joined_on"]["new"] == "2021-07-09"


async def test_yes_no_and_unknown_values(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,Text OK", "Ann,Y", "Bo,no", "Cy,maybe", "Di,X")
    columns = {"First": "first_name", "Text OK": "ok_to_text"}
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert items(rows["Ann"])["ok_to_text"]["new"] is True and items(rows["Di"])["ok_to_text"]["new"] is True
    assert items(rows["Bo"])["ok_to_text"]["new"] is False
    assert rows["Cy"]["outcome"] == "error"
    assert batch["value_needs"][0]["values"] == [
        {"value": "maybe", "rows": 1, "mapped": False, "maps_to": None, "suggestion": None}]
    # Mapped to blank: unknown, so nothing is set.
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", owner, {
        "version": batch["version"], "columns": columns, "value_maps": {"ok_to_text": {"maybe": None}}})
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Cy"]["outcome"] == "create" and "ok_to_text" not in items(rows["Cy"])


# ========== MATCHING AND POLICY ==========

async def test_reimport_is_idempotent_and_blanks_change_nothing(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("Key,First,Last,Call,Cell", "001,Ada,Doe,N0ADA,555-0101", "002,Bea,Roe,,555-0102")
    batch = await mapped(client, team, owner, data, BASIC)
    assert batch["counts"] == {"rows": 2, "create": 2}
    first = await commit(client, team, owner, batch)
    assert first["counts"] == {"rows": 2, "created": 2} and first["reconciled"]
    records = await db.scalar(select(func.count()).select_from(TeamMembership).where(TeamMembership.team_id == team.id))
    keys = (await db.execute(select(TeamExternalKey.key, TeamExternalKey.namespace))).all()
    assert sorted(keys) == [("001", "Roster spreadsheet"), ("002", "Roster spreadsheet")]

    for policy in ("fill_blanks", "update"):
        again = await mapped(client, team, owner, data, BASIC, update_policy=policy)
        assert again["counts"] == {"rows": 2, "unchanged": 2}, again["counts"]
        result = await commit(client, team, owner, again)
        assert result["counts"] == {"rows": 2, "unchanged": 2}
        # Blank cells: unknown, never erase.
        blanks = await mapped(client, team, owner, csv_bytes("Key,First,Last,Call,Cell", "001,,,,", "002,,,,"),
                              BASIC, update_policy=policy)
        assert blanks["counts"] == {"rows": 2, "unchanged": 2}
        await commit(client, team, owner, blanks)
    db.expunge_all()
    assert await db.scalar(select(func.count()).select_from(TeamMembership).where(
        TeamMembership.team_id == team.id)) == records
    ada = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Ada"))
    assert (ada.last_name, ada.callsign, ada.phone_cell, ada.version) == ("Doe", "N0ADA", "555-0101", 1)


async def test_fill_blanks_and_update_policies(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await record(db, team, first_name="Ada", last_name="Doe", phone_cell="555-0101")
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="001",
                           record_id=member.id, created_at=NOW))
    await db.commit()
    data = csv_bytes("Key,Cell,Town", "001,555-0102,Gorham")
    columns = {"Key": "key", "Cell": "phone_cell", "Town": "town"}
    batch = await mapped(client, team, owner, data, columns)
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert row["outcome"] == "update" and row["membership_id"] == member.id
    assert items(row)["phone_cell"] == {"field": "phone_cell", "label": "Cell phone", "current": "555-0101",
                                         "new": "555-0102", "action": "change", "applied": False}
    assert items(row)["town"]["action"] == "set" and items(row)["town"]["applied"]
    await commit(client, team, owner, batch)
    db.expunge_all()
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    assert (profile.phone_cell, profile.town) == ("555-0101", "Gorham")

    batch = await mapped(client, team, owner, data, columns, update_policy="update")
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert items(row)["phone_cell"]["applied"] and items(row)["town"]["action"] == "same"
    await commit(client, team, owner, batch)
    db.expunge_all()
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    assert profile.phone_cell == "555-0102"
    history = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "member.updated"))).all()
    assert [json.loads(h.details)["fields"] for h in history] == [["town"], ["phone_cell"]]
    assert all(json.loads(h.details)["how"] == "import" for h in history)


async def test_linked_record_keeps_account_identity_and_email(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    linked_user = await make_user(db, "lin")
    linked = await record(db, team, user=linked_user)
    data = csv_bytes("First,Last,Call,Email,Town", "Bea,Roe,N0XYZ,bea@example.com,Gorham")
    columns = {"First": "first_name", "Last": "last_name", "Call": "callsign", "Email": "email", "Town": "town"}
    batch = await mapped(client, team, owner, data, columns)
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{row['id']}", owner,
                          {"version": batch["version"], "decision": "accept", "match_membership_id": linked.id})
    assert response.status_code == 200, response.text
    row = response.json()["row"]
    assert row["outcome"] == "update"
    for name in ("first_name", "last_name", "callsign", "email"):
        assert items(row)[name]["action"] == "account" and not items(row)[name]["applied"]
    await commit(client, team, owner, {"id": batch["id"], "version": response.json()["version"]})
    db.expunge_all()
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == linked.id))
    assert (profile.first_name, profile.callsign, profile.email, profile.email_mode, profile.town) == (
        None, None, None, "account", "Gorham")
    assert (await db.get(User, linked_user.id)).email == "lin@example.com"


async def test_unit_numbers_keep_the_ledger(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    holder = await record(db, team, first_name="Hal")
    mine = await record(db, team, first_name="Ada")
    holder.unit_number = 401
    mine.unit_number = 402
    db.add_all([TeamUnitNumber(team_id=team.id, number=401, membership_id=holder.id, issued_at=NOW),
                TeamUnitNumber(team_id=team.id, number=402, membership_id=mine.id, issued_at=NOW),
                TeamUnitNumber(team_id=team.id, number=405, membership_id=None, issued_at=NOW)])
    for key, member in (("h", holder), ("a", mine)):
        db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key=key,
                               record_id=member.id, created_at=NOW))
    await db.commit()
    data = csv_bytes("Key,First,EMA #", "a,,402", "h,,401", "n1,Nell,401", "n2,Nia,405", "n3,Ned,410")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "EMA #": "unit_number"})
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert items(rows["a"])["unit_number"]["action"] == "same" and rows["a"]["outcome"] == "unchanged"
    assert rows["n1"]["outcome"] == "error"  # issued to another record
    assert rows["n2"]["outcome"] == "error"  # retired
    assert rows["n2"]["messages"] == [{"column": "EMA #", "text": "This unit number was issued before and is not reused."}]
    assert rows["n3"]["outcome"] == "create"
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 5, "unchanged": 2, "error": 2, "created": 1}
    issued = await db.scalar(select(TeamUnitNumber).where(TeamUnitNumber.number == 410))
    assert issued is not None and issued.issued_by_id == owner.id


async def test_suggestions_are_never_applied_on_their_own(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    by_call = await record(db, team, first_name="Ada", last_name="Doe", callsign="N0ADA")
    by_mail = await record(db, team, first_name="Bea", last_name="Roe", email="bea@example.com")
    twin1 = await record(db, team, first_name="Cal", last_name="Poe")
    twin2 = await record(db, team, first_name="Cal", last_name="Poe")
    data = csv_bytes("First,Last,Call,Email,Town", "Ada,Dee,n0ada,,Gorham", "B,R,,BEA@example.com,Gorham",
                     "Cal,Poe,,,Gorham", "Dot,Lee,,,Gorham")
    columns = {"First": "first_name", "Last": "last_name", "Call": "callsign", "Email": "email", "Town": "town"}
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Ada"]["outcome"] == "review" and rows["Ada"]["match_membership_id"] == by_call.id
    assert rows["Ada"]["suggestions"][0]["by"] == ["callsign"]
    assert rows["B"]["match_membership_id"] == by_mail.id
    assert rows["Cal"]["outcome"] == "review" and rows["Cal"]["match_membership_id"] is None
    assert {s["membership_id"] for s in rows["Cal"]["suggestions"]} == {twin1.id, twin2.id}
    assert rows["Dot"]["outcome"] == "create"

    # Committing a copy with nothing decided changes no existing record.
    response = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/rows/accept-suggested", owner,
                          {"version": batch["version"]})
    assert response.status_code == 200 and response.json()["accepted"] == 2
    version = response.json()["version"]
    rows = {r["cells"][0]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Ada"]["outcome"] == "update" and rows["Ada"]["decision"] == "accept"
    assert rows["Cal"]["outcome"] == "review" and rows["Cal"]["decision"] is None
    result = await commit(client, team, owner, {"id": batch["id"], "version": version})
    assert result["counts"] == {"rows": 4, "updated": 2, "review": 1, "created": 1} and result["reconciled"]
    db.expunge_all()
    towns = {m: await db.scalar(select(TeamMemberProfile.town).where(TeamMemberProfile.membership_id == m))
             for m in (by_call.id, by_mail.id, twin1.id, twin2.id)}
    assert towns == {by_call.id: "Gorham", by_mail.id: "Gorham", twin1.id: None, twin2.id: None}


async def test_name_only_and_duplicate_rows(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    await record(db, team, first_name="Ada", last_name="Doe", callsign="N0ADA")
    data = csv_bytes("Key,First,Last,Call", "k1,Ada,Doe,", "k1,Bo,Roe,", "k3,Cy,Poe,N0CY", "k4,Di,Lu,N0CY")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Last": "last_name",
                                                     "Call": "callsign"})
    rows = {r["cells"][1]: r for r in await rows_of(client, team, owner, batch["id"])}
    # Same key twice in one file: both wait for the file to be fixed.
    assert rows["Ada"]["outcome"] == rows["Bo"]["outcome"] == "error"
    assert {"column": "Key", "text": "Another row in this file has the same key."} in rows["Bo"]["messages"]
    # Two new rows with the same callsign are two new records: not a match.
    assert rows["Cy"]["outcome"] == rows["Di"]["outcome"] == "create"
    # Two rows accepted for one record both become errors.
    ada = await db.scalar(select(TeamMembership.id).join(TeamMemberProfile).where(TeamMemberProfile.first_name == "Ada"))
    version = batch["version"]
    for name in ("Cy", "Di"):
        response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows[name]['id']}", owner,
                              {"version": version, "decision": "accept", "match_membership_id": ada})
        version = response.json()["version"]
    rows = {r["cells"][1]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["Cy"]["outcome"] == rows["Di"]["outcome"] == "error"
    # Skipping one of them lets the other through.
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows['Cy']['id']}", owner,
                          {"version": version, "decision": "skip"})
    assert response.status_code == 200
    rows = {r["cells"][1]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert (rows["Cy"]["outcome"], rows["Di"]["outcome"]) == ("skip", "unchanged")  # fill_blanks: names differ, not changed
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows['Bo']['id']}", owner,
                          {"version": response.json()["version"], "decision": "skip"})
    rows = {r["cells"][1]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert (rows["Ada"]["outcome"], rows["Bo"]["outcome"]) == ("review", "skip")


async def test_concurrent_edit_becomes_a_conflict(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await record(db, team, first_name="Ada", last_name="Doe")
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="001",
                           record_id=member.id, created_at=NOW))
    await db.commit()
    batch = await mapped(client, team, owner, csv_bytes("Key,Town,Cell", "001,Gorham,555-0101", "002,,"),
                         {"Key": "key", "Town": "town", "Cell": "phone_cell"})
    # Someone edits the record by hand after the preview.
    response = await call(client, "PATCH", f"/{team.id}/members/{member.id}/profile", owner,
                          {"version": 1, "county": "York"})
    assert response.status_code == 200
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 2, "conflict": 1, "error": 1} and result["reconciled"]
    db.expunge_all()
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id))
    assert (profile.town, profile.phone_cell, profile.county) == (None, None, "York")
    rows = await rows_of(client, team, owner, batch["id"], outcome="conflict")
    assert rows[0]["messages"][0]["text"].startswith("The roster changed after the preview")
    # A committed batch cannot be committed again.
    again = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", owner, {"version": result["version"]})
    assert again.status_code == 409
    # The corrections file holds the two rows that did not apply, spreadsheet-safe.
    response = await call(client, "GET", f"/{team.id}/imports/{batch['id']}/corrections.csv", owner)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Problem,Key,Town,Cell" and len(lines) == 3
    assert lines[2].startswith("Enter a first or last name.,002")


async def test_partial_batch_commits_the_rest(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("First,Email,Town", "Ada,ada@example.com,Gorham", "Bo,not-an-email,=HYPERLINK(1)",
                     ",cal@example.com,Gorham", "Di,,=cmd", "Ed,,Saco")
    batch = await mapped(client, team, owner, data, {"First": "first_name", "Email": "email", "Town": "town"})
    rows = {r["row_number"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows[3]["messages"] == [{"column": "Email", "text": "Enter an email address of up to 255 characters."}]
    # The row with an error waits whole: its good cells are not applied either.
    assert rows[3]["outcome"] == "error" and rows[4]["outcome"] == "error"
    skip = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows[6]['id']}", owner,
                      {"version": batch["version"], "decision": "skip"})
    result = await commit(client, team, owner, {"id": batch["id"], "version": skip.json()["version"]})
    assert result["counts"] == {"rows": 5, "created": 2, "error": 2, "skipped": 1}
    assert result["reconciled"]
    names = set((await db.scalars(select(TeamMemberProfile.first_name).where(
        TeamMemberProfile.first_name.is_not(None)))).all())
    assert names == {"Ada", "Di"}
    di = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.first_name == "Di"))
    assert di.town == "=cmd"  # a formula-looking cell is stored as the text it is, never evaluated
    # ...and every CSV written back out is spreadsheet-safe.
    response = await call(client, "GET", f"/{team.id}/imports/{batch['id']}/corrections.csv", owner)
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[1] == "Email: Enter an email address of up to 255 characters.,Bo,not-an-email,'=HYPERLINK(1)"
    history = await db.scalar(select(TeamHistory).where(TeamHistory.action == "import.committed"))
    assert json.loads(history.details)["counts"] == result["counts"]


# ========== REVERSAL ==========

async def test_reverse_restores_untouched_and_keeps_later_edits(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "unit_number_start"))
    setting.value = json.dumps(400)
    existing = await record(db, team, first_name="Bea", last_name="Roe", town="Saco")
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="b",
                           record_id=existing.id, created_at=NOW))
    unit = TeamUnit(team_id=team.id, name="North", level=0, created_at=NOW)
    db.add(unit)
    await db.commit()
    data = csv_bytes("Key,First,Last,EMA #,Cell,Town,Unit,Title,Joined",
                     "a,Ada,Doe,407,555-0101,Gorham,North,AEC,2020-01-02",
                     "c,Cal,Poe,408,555-0103,,,,",
                     "b,,,409,555-0102,Gorham,North,EC,2019-05-06")
    columns = {"Key": "key", "First": "first_name", "Last": "last_name", "EMA #": "unit_number", "Cell": "phone_cell",
               "Town": "town", "Unit": "unit", "Title": "title", "Joined": "joined_on"}
    batch = await mapped(client, team, owner, data, columns, update_policy="update")
    committed = await commit(client, team, owner, batch)
    assert committed["counts"] == {"rows": 3, "created": 2, "updated": 1}
    ids = dict((await db.execute(select(TeamExternalKey.key, TeamExternalKey.record_id))).all())
    db.expunge_all()
    bea = await db.get(TeamMembership, existing.id)
    assert (bea.unit_number, bea.joined_on) == (409, date(2019, 5, 6))

    # After the import: Bea's cell phone is edited by hand, and Cal's record too.
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == existing.id))
    response = await call(client, "PATCH", f"/{team.id}/members/{existing.id}/profile", owner,
                          {"version": profile.version, "phone_cell": "555-0177"})
    assert response.status_code == 200
    cal = await db.get(TeamMembership, ids["c"])
    response = await call(client, "POST", f"/{team.id}/members/{cal.id}/confirm", owner, {"version": cal.version})
    assert response.status_code == 200

    response = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner,
                          {"version": committed["version"]})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "reversed" and result["counts"]["reversal"] == {"reversed": 1, "kept": 2}
    db.expunge_all()
    # Ada was untouched: removed, her key with her; 407 stays retired.
    assert await db.get(TeamMembership, ids["a"]) is None
    assert await db.scalar(select(TeamExternalKey).where(TeamExternalKey.key == "a")) is None
    retired = await db.scalar(select(TeamUnitNumber).where(TeamUnitNumber.number == 407))
    assert retired is not None and retired.membership_id is None
    assert await db.scalar(select(func.count()).select_from(TeamUnitAssignment).where(
        TeamUnitAssignment.membership_id == ids["a"])) == 0
    # Cal was confirmed since, so he stays, key and all.
    assert await db.get(TeamMembership, ids["c"]) is not None
    # Bea: every field the import set and nobody touched is back; her cell
    # phone, changed by hand, stays.
    bea = await db.get(TeamMembership, existing.id)
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == existing.id))
    assert (profile.town, profile.phone_cell, bea.unit_number, bea.joined_on) == ("Saco", "555-0177", None, None)
    assert await db.scalar(select(func.count()).select_from(TeamUnitAssignment).where(
        TeamUnitAssignment.membership_id == existing.id)) == 0
    assert await db.scalar(select(TeamUnitNumber.membership_id).where(TeamUnitNumber.number == 409)) == existing.id
    kept = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"], outcome="kept")}
    assert kept["b"]["messages"] == [{"column": "Cell phone", "text": "Changed after the import, so it was kept."}]
    history = await db.scalar(select(TeamHistory).where(TeamHistory.action == "import.reversed"))
    assert json.loads(history.details) == {"batch_id": batch["id"], "restored": 1, "conflicts": 2}

    again = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": result["version"]})
    assert again.status_code == 409


# ========== THE INVARIANT ==========

async def test_import_sends_nothing_and_grants_nothing(client, db, monkeypatch):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    linked_user = await make_user(db, "lin")
    linked = await record(db, team, user=linked_user)
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="lin",
                           record_id=linked.id, created_at=NOW))
    await db.commit()
    sent = []

    async def fake_send(*args, **kwargs):
        sent.append(args)

    for module in list(sys.modules.values()):
        if getattr(module, "__name__", "").startswith("app.") and hasattr(module, "send_email"):
            monkeypatch.setattr(module, "send_email", fake_send)
    team_row = await db.get(Team, team.id)
    access_before = await A.load_team_access(db, team_row, linked_user)
    grants_before = await db.scalar(select(func.count()).select_from(TeamGrant))

    data = csv_bytes("Key,First,Email,Title,Okay to text?", "lin,,,EC,Y", "new,Ada,ada@example.com,AEC,Y")
    batch = await mapped(client, team, owner, data, {"Key": "key", "First": "first_name", "Email": "email",
                                                     "Title": "title", "Okay to text?": "ok_to_text"})
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 2, "updated": 1, "created": 1}
    db.expunge_all()
    assert sent == []
    assert await db.scalar(select(func.count()).select_from(TeamMemberInvite)) == 0
    assert await db.scalar(select(func.count()).select_from(TeamGrant)) == grants_before
    ada = await db.scalar(select(TeamMembership).join(TeamMemberProfile).where(TeamMemberProfile.first_name == "Ada"))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == ada.id))
    assert ada.user_id is None and profile.email_mode == "own"
    assert (profile.share_with_team, profile.share_with_section) == (False, False)
    # An imported title is an appointment record, which confers nothing.
    assert await A.load_team_access(db, await db.get(Team, team.id), linked_user) == access_before


async def test_no_contact_value_in_history_messages_or_log(client, db, monkeypatch):
    from app.logger import Logger
    logged = []
    real = Logger._log

    def capture(self, level, category, message, ip=None):
        logged.append(f"{category} {message}")
        return real(self, level, category, message, ip)

    monkeypatch.setattr(Logger, "_log", capture)
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    data = csv_bytes("Key,First,Email,Cell,Street", "1,Ada,ada@example.com,555-0101,1 Elm Street",
                     "2,Bea,bea@example.com,bad-phone-555-0102-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx,",
                     "3,Cal,cal@example.com,555-0103,")
    columns = {"Key": "key", "First": "first_name", "Email": "email", "Cell": "phone_cell", "Street": "address"}
    batch = await mapped(client, team, owner, data, columns)
    committed = await commit(client, team, owner, batch)
    await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": committed["version"]})
    await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", owner, params={"namespace": "Roster spreadsheet"})
    db.expunge_all()
    history = " ".join(h.details or "" for h in (await db.scalars(select(TeamHistory))).all())
    messages = " ".join(r for r in (await db.scalars(select(TeamImportRow.messages))).all())
    for secret in SECRETS:
        assert secret not in history and secret not in messages and secret not in " ".join(logged)
    assert "Enter up to 40 characters." in messages


# ========== RETENTION AND READS ==========

async def test_retention_purges_import_sources(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("First,Cell", "Ada,555-0101"),
                         {"First": "first_name", "Cell": "phone_cell"})
    committed = await commit(client, team, owner, batch)
    draft = await upload(client, team, owner, csv_bytes("First", "Bea"))
    fresh = await upload(client, team, owner, csv_bytes("First", "Cal"))
    old = await db.get(TeamImportBatch, draft.json()["id"])
    old.created_at = NOW - timedelta(days=DRAFT_DAYS + 1)
    done = await db.get(TeamImportBatch, batch["id"])
    done.committed_at = NOW - timedelta(days=91)
    await db.commit()

    result = await apply_retention(db, NOW)
    assert result[team.id]["imports_purged"] == 2
    db.expunge_all()
    assert await db.get(TeamImportBatch, draft.json()["id"]) is None
    assert await db.get(TeamImportBatch, fresh.json()["id"]) is not None
    done = await db.get(TeamImportBatch, batch["id"])
    assert done.purged_at is not None and json.loads(done.counts) == committed["counts"]
    rows = (await db.scalars(select(TeamImportRow).where(TeamImportRow.batch_id == batch["id"]))).all()
    assert [(r.raw, r.changes, r.outcome) for r in rows] == [(None, None, "created")]
    response = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner,
                          {"version": done.version})
    assert response.status_code == 409 and response.json()["detail"] == "This import is too old to reverse."
    applied = await db.scalar(select(TeamHistory).where(TeamHistory.action == "retention.applied"))
    assert json.loads(applied.details)["imports_purged"] == 2
    listed = (await call(client, "GET", f"/{team.id}/imports", owner)).json()
    assert [b["id"] for b in listed] == [fresh.json()["id"], batch["id"]]
    assert listed[1]["purged"] is True and "cells" not in listed[1]


async def test_reference_keys_and_list(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await record(db, team, first_name="Ada", last_name="Doe", callsign="N0ADA")
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="007",
                           record_id=member.id, created_at=NOW))
    await db.commit()
    response = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", owner,
                          params={"namespace": "Roster spreadsheet"})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Key,First name,Last name,Callsign,Unit number"
    assert "007,Ada,Doe,N0ADA," in lines
    assert await db.scalar(select(TeamHistory).where(TeamHistory.action == "import.keys_exported")) is not None


async def test_who_may_import(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    manager_user = await make_user(db, "mgr")
    unit_user = await make_user(db, "unit")
    teammate_user = await make_user(db, "mate")
    site_admin = await make_user(db, "site", role=UserRole.ADMIN, mfa_enabled=True)
    unit = TeamUnit(team_id=team.id, name="North", level=0, created_at=NOW)
    db.add(unit)
    await db.commit()
    manager = await record(db, team, user=manager_user)
    scoped = await record(db, team, user=unit_user)
    await record(db, team, user=teammate_user)
    db.add_all([TeamGrant(membership_id=manager.id, kind="roster_manager", granted_at=NOW),
                TeamGrant(membership_id=scoped.id, kind="roster_manager", unit_id=unit.id, granted_at=NOW)])
    await db.commit()
    data = csv_bytes("First", "Ada")
    assert (await upload(client, team, manager_user, data)).status_code == 201
    for user in (unit_user, teammate_user, site_admin):
        assert (await upload(client, team, user, data)).status_code == 403
    # Support access reads the list, with no values; nothing else.
    listed = await call(client, "GET", f"/{team.id}/imports", site_admin)
    assert listed.status_code == 200 and listed.json()[0]["source_name"] == "roster.csv"
    batch_id = listed.json()[0]["id"]
    assert (await call(client, "GET", f"/{team.id}/imports/{batch_id}", site_admin)).status_code == 403
    assert (await call(client, "GET", f"/{team.id}/imports/{batch_id}/rows", site_admin)).status_code == 403
    # An archived team imports nothing.
    team_row = await db.get(Team, team.id)
    team_row.archived_at = NOW
    await db.commit()
    assert (await upload(client, team, owner, data)).status_code == 403


async def test_a_row_that_fails_part_way_leaves_nothing(client, db, monkeypatch):
    """Each accepted row commits in its own savepoint: a refusal after some
    of its writes undoes them, and the other rows still apply."""
    from fastapi import HTTPException
    from app.teams.imports import service

    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    first = await record(db, team, first_name="Ada", stage="trainee")
    second = await record(db, team, first_name="Bea", stage="trainee")
    first_id, second_id = first.id, second.id
    for key, member in (("a", first), ("b", second)):
        db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key=key,
                               record_id=member.id, created_at=NOW))
    await db.commit()
    real = service.add_appointment

    async def refuse_for_ada(db_, membership, values, actor, **kwargs):
        if membership.id == first_id:
            raise HTTPException(409, "Refused for this test.")
        return await real(db_, membership, values, actor, **kwargs)

    monkeypatch.setattr(service, "add_appointment", refuse_for_ada)
    batch = await mapped(client, team, owner, csv_bytes("Key,STATUS,EMA #,Title,Town", "a,Active,501,AEC,Gorham",
                                                        "b,Active,502,AEC,Saco"),
                         {"Key": "key", "STATUS": "stage", "EMA #": "unit_number", "Title": "title", "Town": "town"},
                         update_policy="update", value_maps={"stage": {"Active": {"stage": "active"}}})
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 2, "conflict": 1, "updated": 1}
    db.expunge_all()
    ada, bea = await db.get(TeamMembership, first_id), await db.get(TeamMembership, second_id)
    assert (ada.stage, ada.unit_number) == ("trainee", None)
    assert (bea.stage, bea.unit_number) == ("active", 502)
    assert await db.scalar(select(TeamUnitNumber).where(TeamUnitNumber.number == 501)) is None
    assert await db.scalar(select(TeamMemberProfile.town).where(TeamMemberProfile.membership_id == first_id)) is None
    assert await db.scalar(select(func.count()).select_from(TeamHistory).where(
        TeamHistory.membership_id == first_id, TeamHistory.action != "team.created")) == 0
    rows = await rows_of(client, team, owner, batch["id"], outcome="conflict")
    assert rows[0]["messages"] == [{"column": "", "text": "Refused for this test."}]


async def test_last_administrator_is_kept(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    mine = await db.scalar(select(TeamMembership).where(TeamMembership.user_id == owner.id))
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="me",
                           record_id=mine.id, created_at=NOW))
    await db.commit()
    batch = await mapped(client, team, owner, csv_bytes("Key,STATUS,Left", "me,Gone,2026-01-02"),
                         {"Key": "key", "STATUS": "stage", "Left": "historical_on"}, update_policy="update",
                         value_maps={"stage": {"Gone": {"stage": "historical", "historical_disposition": "left"}}})
    assert (await rows_of(client, team, owner, batch["id"]))[0]["outcome"] == "update"
    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 1, "conflict": 1}
    db.expunge_all()
    assert (await db.get(TeamMembership, mine.id)).stage == "active"


async def test_a_key_protected_by_the_key_download_matches_when_imported_back(client, db):
    # reference-keys.csv writes a key starting "-" as "'-12" (spreadsheet-safe);
    # importing that file back matches the record holding "-12".
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    member = await record(db, team, first_name="Ada", last_name="Doe")
    db.add(TeamExternalKey(team_id=team.id, namespace="Roster spreadsheet", kind="member", key="-12",
                           record_id=member.id, created_at=NOW))
    await db.commit()
    exported = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", owner,
                          params={"namespace": "Roster spreadsheet"})
    assert "'-12,Ada,Doe,," in exported.content.decode("utf-8-sig").splitlines()
    batch = await mapped(client, team, owner, csv_bytes("Key,First", "'-12,Ada"), {"Key": "key", "First": "first_name"})
    (row,) = await rows_of(client, team, owner, batch["id"])
    assert row["key_value"] == "-12" and row["membership_id"] == member.id, row


async def test_import_reads_are_not_cached(client, db):
    # The detail and rows carry the file's own cells: no browser keeps a copy.
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("First", "Ada"), {"First": "first_name"})
    for path in (f"/{team.id}/imports", f"/{team.id}/imports/{batch['id']}", f"/{team.id}/imports/{batch['id']}/rows"):
        response = await call(client, "GET", path, owner)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store", path
