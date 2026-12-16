"""Equipment CSVs through the same API used to review and commit roster imports."""
import csv
import io

import pytest
import pytest_asyncio
from sqlalchemy import select, text

from app.models import TeamExternalKey, TeamHistory, TeamMemberEquipment
from app.teams import access as A
from tests.test_teams_import import call, commit, make_team, make_user, mapped, rows_of, upload
from tests.test_teams_import_gate import NS, decide, keyed, reverse

pytestmark = pytest.mark.asyncio
HEADERS = "Member key,Item key,Category,Make and model,Serial number,Status,Out of service reason,Note"
SERIAL = "EX-PRIVATE-0001"


@pytest_asyncio.fixture
async def roster(db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    alex = await keyed(db, team, "example-001", first_name="Alex", callsign="W1PINE")
    priya = await keyed(db, team, "example-002", first_name="Priya", callsign="KC1HILL")
    return team, owner, alex, priya


async def preview(client, team, user, data, policy="update"):
    if isinstance(data, str):
        data = (HEADERS + "\n" + data + "\n").encode()
    response = await upload(client, team, user, data, kind="equipment")
    assert response.status_code == 201, response.text
    draft = response.json()
    response = await call(client, "PUT", f"/{team.id}/imports/{draft['id']}/mapping", user,
                          {**draft["suggested_mapping"], "version": draft["version"], "update_policy": policy})
    assert response.status_code == 200, response.text
    return response.json()


async def test_templates_keys_and_repeat(client, db, roster):
    team, user, alex, _ = roster
    for example in (False, True):
        response = await call(client, "GET", f"/{team.id}/imports/template.csv", user,
                              params={"kind": "equipment", "example": example})
        assert response.headers["cache-control"] == "no-store"
        assert response.content.decode("utf-8-sig").splitlines()[:2] == [
            "# ectlogger-teams-template equipment v1", HEADERS]
        draft = await preview(client, team, user, response.content)
        assert draft["template_version"] == "equipment v1"
        assert draft["suggested_mapping"]["key_column"] == "Item key"
        assert draft["counts"] == ({"rows": 2, "create": 2} if example else {"rows": 0})
    first = await commit(client, team, user, draft)
    assert first["counts"] == {"rows": 2, "created": 2}
    repeat = await preview(client, team, user, response.content)
    assert (await commit(client, team, user, repeat))["counts"] == {"rows": 2, "unchanged": 2}

    path = f"/{team.id}/members/{alex.id}/equipment"
    assert (await call(client, "POST", path, user, {"category": "mast", "make_model": "Spare mast"})).status_code == 201
    response = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", user,
                          params={"namespace": NS, "kind": "equipment"})
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows == [["Member key", "Item key", "Category", "Make and model"],
                    ["example-001", "radio-001", "Radio", "Example portable"],
                    ["example-002", "supply-001", "Power supply", "Example supply"],
                    ["example-001", "", "Mast", "Spare mast"]]


async def test_update_blank_cells_reverse_and_remove_keys(client, db, roster):
    team, user, alex, _ = roster
    create = await preview(client, team, user, f"example-001,0001,Radio,Portable,{SERIAL},,,Original\n"
                           "example-001,0002,Mast,Example mast,,,,")
    first = await commit(client, team, user, create)
    changed = "example-001,0001,,,EX-NEW,,,Changed"
    fill = await preview(client, team, user, changed, "fill_blanks")
    assert fill["counts"] == {"rows": 1, "unchanged": 1}
    update = await preview(client, team, user, changed)
    assert update["counts"] == {"rows": 1, "update": 1}
    second = await commit(client, team, user, update)
    item = await db.scalar(select(TeamMemberEquipment))
    assert (item.membership_id, item.make_model, item.serial, item.note) == (alex.id, "Portable", "EX-NEW", "Changed")
    early = await call(client, "POST", f"/{team.id}/imports/{first['id']}/reverse", user, {"version": first["version"]})
    assert early.status_code == 409
    result = await reverse(client, team, user, second["id"], second["version"])
    assert result["counts"]["reversal"] == {"kept": 0, "reversed": 1}
    await db.refresh(item)
    assert (item.serial, item.note) == (SERIAL, "Original")
    assert (await reverse(client, team, user, first["id"], first["version"]))["counts"]["reversal"] == {
        "kept": 1, "reversed": 1}
    assert list(await db.scalars(select(TeamMemberEquipment.id))) == [item.id]
    assert list(await db.scalars(select(TeamExternalKey.key).where(TeamExternalKey.kind == "equipment"))) == ["0001"]


async def test_dependencies_and_restricted_serial(client, db, roster):
    team, user, *_ = roster
    draft = await preview(client, team, user, f"example-001,one,Radio,Portable,{SERIAL},,,\n"
                                              f"missing,two,Radio,Spare,{SERIAL},,,")
    good, bad = await rows_of(client, team, user, draft["id"])
    assert next(i for i in good["items"] if i["field"] == "serial")["new"] == SERIAL
    assert bad["outcome"] == "error" and bad["messages"][0]["column"] == "Member key"
    assert SERIAL not in str(bad["messages"])
    for raw, changes in await db.execute(text("SELECT raw, changes FROM team_import_rows")):
        assert all(s.startswith("enc1:") and SERIAL not in s for s in (raw, changes))
    result = await commit(client, team, user, draft)
    assert result["counts"] == {"rows": 2, "created": 1, "error": 1}
    correction = await call(client, "GET", f"/{team.id}/imports/{draft['id']}/corrections.csv", user)
    assert correction.headers["cache-control"] == "no-store" and SERIAL in correction.text
    outsider = await make_user(db, "outsider")
    for suffix in ("rows", "corrections.csv"):
        assert (await call(client, "GET", f"/{team.id}/imports/{draft['id']}/{suffix}", outsider)).status_code == 403
    raw = await db.scalar(text("SELECT serial FROM team_member_equipment"))
    assert raw.startswith("enc1:") and SERIAL not in raw
    assert all(SERIAL not in (s or "") for s in await db.scalars(select(TeamHistory.details)))
    mismatch = await preview(client, team, user, "example-002,one,Radio,Portable,,,,")
    assert mismatch["counts"] == {"rows": 1, "error": 1}


async def test_member_write_rule_and_decision(client, db, roster, monkeypatch):
    team, user, alex, priya = roster
    # A current whole-team importer can write every member. Narrow the
    # existing equipment rule to exercise the per-member check independently.
    rule = A.may_change_member_equipment
    monkeypatch.setattr(A, "may_change_member_equipment",
                        lambda access, target: target.membership_id != priya.id and rule(access, target))
    draft = await preview(client, team, user, "example-001,a,Radio,Portable,,,,\nexample-002,b,Radio,Spare,,,,")
    first, blocked = await rows_of(client, team, user, draft["id"])
    assert blocked["outcome"] == "skip" and blocked["messages"]
    draft["version"] = await decide(client, team, user, draft["id"], first["id"], draft["version"], "skip")
    assert (await commit(client, team, user, draft))["counts"] == {"rows": 2, "skipped": 2}
    assert await db.scalar(select(TeamMemberEquipment.id)) is None


async def test_hand_edit_conflicts_at_commit_and_reverse(client, db, roster):
    team, user, alex, _ = roster
    draft = await preview(client, team, user, "example-001,a,Radio,Portable,,,,")
    created = await commit(client, team, user, draft)
    update = await preview(client, team, user, "example-001,a,,,,,,Imported note")
    changed = await commit(client, team, user, update)
    stale = await preview(client, team, user, "example-001,a,,,,,,Replacement")
    item = await db.scalar(select(TeamMemberEquipment))
    response = await call(client, "PATCH", f"/{team.id}/members/{alex.id}/equipment/{item.id}", user,
                          {"version": item.version, "note": "Hand edit"})
    assert response.status_code == 200
    assert (await commit(client, team, user, stale))["counts"] == {"rows": 1, "conflict": 1}
    for batch in (changed, created):
        assert (await reverse(client, team, user, batch["id"], batch["version"]))["counts"]["reversal"]["kept"] == 1
    await db.refresh(item)
    assert item.note == "Hand edit"


async def test_reverse_equipment_before_the_members_it_uses(client, db):
    user = await make_user(db, "owner")
    team = await make_team(db, user)
    people = await mapped(client, team, user, b"Member key,First name\n001,Alex\n",
                          {"Member key": "key", "First name": "first_name"})
    people = await commit(client, team, user, people)
    equipment = await commit(client, team, user, await preview(client, team, user, "001,01,Radio,Portable,,,,"))
    path = f"/{team.id}/imports/{people['id']}/reverse"
    assert (await call(client, "POST", path, user, {"version": people["version"]})).status_code == 409
    assert (await reverse(client, team, user, equipment["id"], equipment["version"]))["counts"]["reversal"]["reversed"] == 1
    assert (await reverse(client, team, user, people["id"], people["version"]))["counts"]["reversal"]["reversed"] == 1


async def test_status_change_clears_reason_in_preview_and_on_commit(client, db, roster):
    team, user, *_ = roster
    first = await preview(client, team, user, "example-001,radio,Radio,Portable,,Out of service,Needs repair,")
    await commit(client, team, user, first)
    update = await preview(client, team, user, "example-001,radio,,,,In service,,")
    assert update["counts"] == {"rows": 1, "update": 1}
    row = (await rows_of(client, team, user, update["id"]))[0]
    reason = next(item for item in row["items"] if item["field"] == "out_of_service_reason")
    assert reason["current"] == "Needs repair" and reason["new"] is None and reason["applied"]
    assert (await commit(client, team, user, update))["counts"] == {"rows": 1, "updated": 1}
    item = await db.scalar(select(TeamMemberEquipment))
    assert (item.status, item.out_of_service_reason) == ("in_service", None)
