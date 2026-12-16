"""Station imports through the team import API."""
import csv
import io

import pytest
from sqlalchemy import select

from app.models import TeamStationConfig, TeamStationEquipment
from tests.test_teams_import import call, commit, rows_of, upload
from tests.test_teams_import_equipment import roster, preview as equipment_preview
from tests.test_teams_import_gate import NS, reverse

pytestmark = pytest.mark.asyncio
HEADERS = "Member key,Station key,Name,Station type,Bands,Modes,Most power (W),Power sources,Backup hours,Antenna,Notes,Equipment"


async def preview(client, team, user, rows, kind="stations"):
    content = (HEADERS + "\n" + rows + "\n").encode() if isinstance(rows, str) else rows
    response = await upload(client, team, user, content, kind=kind)
    assert response.status_code == 201, response.text
    batch = response.json()
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", user,
                          {**batch["suggested_mapping"], "version": batch["version"], "update_policy": "update"})
    assert response.status_code == 200, response.text
    return response.json()


async def add_items(client, team, user):
    data = ("example-001,radio-001,Radio,Portable,,,,\n"
            "example-001,battery-001,Battery,Backup,,,,\n"
            "example-002,other-001,Radio,Other,,,,")
    await commit(client, team, user, await equipment_preview(client, team, user, data))


async def test_create_reimport_update_replace_and_reverse(client, db, roster):
    team, user, alex, _ = roster
    await add_items(client, team, user)
    row = "example-001,station-001,Home,Home,2m; 70cm,FM voice,50,Grid; Battery,8,Wire,,radio-001"
    batch = await preview(client, team, user, row)
    created = await commit(client, team, user, batch)
    assert created["counts"] == {"rows": 1, "created": 1}
    assert (await commit(client, team, user, await preview(client, team, user, row)))["counts"] == {
        "rows": 1, "unchanged": 1}
    station = await db.scalar(select(TeamStationConfig))
    first = await db.scalar(select(TeamStationEquipment.equipment_id))
    update = await preview(client, team, user, "example-001,station-001,Updated,,,,,,,,,battery-001")
    assert update["counts"] == {"rows": 1, "update": 1}
    changed = await commit(client, team, user, update)
    await db.refresh(station)
    assert station.name == "Updated" and station.antenna == "Wire"
    assert await db.scalar(select(TeamStationEquipment.equipment_id)) != first
    assert (await reverse(client, team, user, changed["id"], changed["version"]))["counts"]["reversal"]["reversed"] == 1
    assert await db.scalar(select(TeamStationEquipment.equipment_id)) == first
    assert (await reverse(client, team, user, created["id"], created["version"]))["counts"]["reversal"]["kept"] == 1


async def test_missing_dependencies_and_hand_edit(client, db, roster):
    team, user, alex, _ = roster
    await add_items(client, team, user)
    bad = await preview(client, team, user,
        "missing,s1,Home,Home,,,,,,,,\n"
        "example-001,s2,Home,Home,,,,,,,,missing\n"
        "example-001,s3,Home,Home,,,,,,,,other-001")
    assert bad["counts"] == {"rows": 3, "error": 3}
    batch = await preview(client, team, user, "example-001,s4,Home,Home,,,,,,,,")
    created = await commit(client, team, user, batch)
    station = await db.scalar(select(TeamStationConfig))
    response = await call(client, "PATCH", f"/{team.id}/members/{alex.id}/stations/{station.id}", user,
                          {"version": station.version, "name": "Edited"})
    assert response.status_code == 200, response.text
    assert (await reverse(client, team, user, created["id"], created["version"]))["counts"]["reversal"]["kept"] == 1


async def test_station_template_example_and_reference_keys(client, db, roster):
    team, user, *_ = roster
    await add_items(client, team, user)
    for example in (False, True):
        response = await call(client, "GET", f"/{team.id}/imports/template.csv", user,
                              params={"kind": "stations", "example": example})
        batch = await preview(client, team, user, response.content)
        assert batch["counts"] == ({"rows": 1, "create": 1} if example else {"rows": 0})
    await commit(client, team, user, batch)
    result = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", user,
                        params={"kind": "stations", "namespace": NS})
    rows = list(csv.reader(io.StringIO(result.content.decode("utf-8-sig"))))
    assert rows[1][:3] == ["example-001", "station-001", "Home"]


async def test_station_reverse_created_and_item_key_change_after_preview(client, db, roster):
    from app.models import TeamExternalKey

    team, user, *_ = roster
    await add_items(client, team, user)
    draft = await preview(client, team, user, "example-001,s1,Home,Home,,,,,,,,radio-001")
    key = await db.scalar(select(TeamExternalKey).where(TeamExternalKey.kind == "equipment",
                                                        TeamExternalKey.key == "radio-001"))
    other = await db.scalar(select(TeamExternalKey).where(TeamExternalKey.kind == "equipment",
                                                          TeamExternalKey.key == "battery-001"))
    key.record_id = other.record_id
    await db.commit()
    assert (await commit(client, team, user, draft))["counts"] == {"rows": 1, "conflict": 1}
    created = await commit(client, team, user, await preview(
        client, team, user, "example-001,s2,Home,Home,,,,,,,,battery-001"))
    assert (await reverse(client, team, user, created["id"], created["version"]))["counts"]["reversal"] == {
        "reversed": 1, "kept": 0}
    assert await db.scalar(select(TeamStationConfig)) is None


async def test_missing_item_keys_are_in_encrypted_source_and_in_review(client, db, roster):
    from sqlalchemy import text

    team, user, *_ = roster
    await add_items(client, team, user)
    batch = await preview(client, team, user,
                          "example-001,s1,Home,Home,,,,,,,,radio-001; missing; other-001")
    row = (await rows_of(client, team, user, batch["id"]))[0]
    assert [(issue["key"], issue["kind"]) for issue in row["dependency_errors"]] == [
        ("missing", "item"), ("other-001", "item_other")]
    stored = (await db.execute(text("SELECT raw, messages FROM team_import_rows WHERE id = :id"),
                               {"id": row["id"]})).one()
    assert stored.raw.startswith("enc1:") and "other-001" not in stored.raw
    assert "missing" not in stored.messages and "other-001" not in stored.messages
    await commit(client, team, user, batch)
    assert (await rows_of(client, team, user, batch["id"]))[0]["dependency_errors"] == row["dependency_errors"]


async def test_dependency_details_survive_commit_if_key_is_added_after_preview(client, db, roster):
    team, user, *_ = roster
    draft = await preview(client, team, user, "example-001,s1,Home,Home,,,,,,,,later")
    row = (await rows_of(client, team, user, draft["id"]))[0]
    assert row["dependency_errors"][0]["key"] == "later"
    await commit(client, team, user, await equipment_preview(
        client, team, user, "example-001,later,Radio,Portable,,,,"))
    assert (await commit(client, team, user, draft))["counts"] == {"rows": 1, "error": 1}
    result = (await rows_of(client, team, user, draft["id"]))[0]
    assert result["dependency_errors"] == row["dependency_errors"]
