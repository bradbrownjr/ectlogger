"""Capability imports preserve station combinations and tests."""
import pytest
from sqlalchemy import select

from app.models import TeamStationCombination, TeamStationConfig
from tests.test_teams_import import call, commit, upload
from tests.test_teams_import_equipment import roster
from tests.test_teams_import_gate import NS, reverse
from tests.test_teams_import_stations import add_items, preview as station_preview

pytestmark = pytest.mark.asyncio
HEADERS = "Station key,Band,Mode,Used for,Winlink path"


async def preview(client, team, user, rows):
    content = (HEADERS + "\n" + rows + "\n").encode() if isinstance(rows, str) else rows
    response = await upload(client, team, user, content, kind="capabilities")
    assert response.status_code == 201, response.text
    batch = response.json()
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", user,
                          {**batch["suggested_mapping"], "version": batch["version"], "update_policy": "update"})
    assert response.status_code == 200, response.text
    return response.json()


async def setup_station(client, team, user):
    await add_items(client, team, user)
    data = "example-001,station-001,Home,Home,,,,,,,,radio-001"
    return await commit(client, team, user, await station_preview(client, team, user, data))


async def test_example_create_repeat_and_reverse_multiple(client, db, roster):
    team, user, *_ = roster
    await setup_station(client, team, user)
    for example in (False, True):
        response = await call(client, "GET", f"/{team.id}/imports/template.csv", user,
                              params={"kind": "capabilities", "example": example})
        batch = await preview(client, team, user, response.content)
        assert batch["counts"] == ({"rows": 2, "create": 2} if example else {"rows": 0})
    created = await commit(client, team, user, batch)
    assert created["counts"] == {"rows": 2, "created": 2}
    assert (await commit(client, team, user, await preview(client, team, user, response.content)))["counts"] == {
        "rows": 2, "unchanged": 2}
    keys = await call(client, "GET", f"/{team.id}/imports/reference-keys.csv", user,
                      params={"kind": "capabilities", "namespace": NS})
    assert "station-001" in keys.text
    assert (await reverse(client, team, user, created["id"], created["version"]))["counts"]["reversal"] == {
        "reversed": 2, "kept": 0}
    assert list(await db.scalars(select(TeamStationCombination))) == []


async def test_unknown_station_invalid_path_and_hand_edit(client, db, roster):
    team, user, alex, _ = roster
    await setup_station(client, team, user)
    batch = await preview(client, team, user, "missing,2m,FM voice,Relay,\n"
                                            "station-001,2m,FM voice,Relay,RF to a gateway")
    assert batch["counts"] == {"rows": 2, "error": 2}
    batch = await preview(client, team, user, "station-001,2m,FM voice,Relay,")
    created = await commit(client, team, user, batch)
    station = await db.scalar(select(TeamStationConfig))
    response = await call(client, "PATCH", f"/{team.id}/members/{alex.id}/stations/{station.id}", user,
                          {"version": station.version, "name": "Changed"})
    assert response.status_code == 200
    assert (await reverse(client, team, user, created["id"], created["version"]))["counts"]["reversal"]["kept"] == 1


async def test_newer_capability_prevents_reversing_station_first(client, db, roster):
    team, user, *_ = roster
    station = await setup_station(client, team, user)
    capability = await commit(client, team, user, await preview(client, team, user,
                                                                 "station-001,2m,Winlink,Winlink client,Telnet (internet)"))
    response = await call(client, "POST", f"/{team.id}/imports/{station['id']}/reverse", user,
                          {"version": station["version"]})
    assert response.status_code == 409
    assert (await reverse(client, team, user, capability["id"], capability["version"]))["counts"]["reversal"]["reversed"] == 1


async def test_winlink_path_accepts_mode_or_use(client, db, roster):
    team, user, *_ = roster
    await setup_station(client, team, user)
    batch = await preview(client, team, user, "station-001,2m,Winlink,Relay,Telnet (internet)\n"
                                             "station-001,2m,Packet,Winlink client,RF to a gateway\n"
                                             "station-001,70cm,Packet,Winlink RMS gateway,RF peer-to-peer")
    assert batch["counts"] == {"rows": 3, "create": 3}
    assert (await commit(client, team, user, batch))["counts"] == {"rows": 3, "created": 3}
