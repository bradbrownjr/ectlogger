"""The members import template and example file (Teams M2-5), through the
API. The point is the round trip: the example file uploads, maps itself, and
imports with no manual mapping, so a template can't drift from the import.

Also holds the field guide's drift check: every column the import can fill
has a row in the guide's Columns table.

Synthetic data only: example.com addresses, 555-01xx numbers, callsigns with
a four-letter suffix.
"""
import csv
import io
import json
import re
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import Team, TeamCustomField, TeamGrant, TeamMembership, TeamUnit, UserRole
from app.teams.imports.targets import TARGETS
from app.teams.training_catalog import COURSES
from tests.conftest import auth_headers
from tests.test_teams_import import NOW, call, commit, make_team, make_user, record, rows_of, upload

pytestmark = pytest.mark.asyncio
GUIDE = Path(__file__).resolve().parents[2] / "docs/team-leads/importing-your-roster-spreadsheet.md"
MARKER = "# ectlogger-teams-template members v1"
# The guide's one row for the training columns (a column per built-in course, offered once the
# team has chosen its training; targets.py "TRAINING"). It names a real course code.
TRAINING_ROW = "A course code, such as IS-100"


# ========== HELPERS ==========

async def download(client, team, user, example=False):
    return await client.get(f"/api/teams/{team.id}/imports/template.csv", params={"example": str(example).lower()},
                            headers=auth_headers(user))


def read_csv(response):
    """(marker line, heading row, data rows) of a downloaded template."""
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))
    return rows[0], rows[1], rows[2:]


def catalog_labels():
    """The headings a template carries for the built-in targets, in order."""
    return ["Source key"] + [t.label for t in TARGETS.values() if t.kind not in ("ignore", "key")]


async def add_fields(db, team):
    """One active team field of every kind, and an archived one."""
    choices = json.dumps([{"code": "north", "label": "North side"}, {"code": "south", "label": "South side"}])
    for order, (key, label, kind, extra) in enumerate((
            ("vest_color", "Vest colour", "text", {}),
            ("side", "Side of town", "choice", {"choices": choices}),
            ("trained", "Weather trained", "yes_no", {}),
            ("trained_on", "Weather trained on", "date", {}),
            ("hours", "Hours given", "number", {}),
            ("old", "Retired field", "text", {"archived_at": NOW}))):
        db.add(TeamCustomField(team_id=team.id, key=key, label=label, kind=kind, sort_order=order,
                               created_at=NOW, **extra))
    await db.commit()


# ========== THE DOWNLOADS ==========

async def test_blank_template_is_the_marker_and_the_headings(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    response = await download(client, team, owner)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].endswith('county-members-template.csv"')
    # Python's csv module writes CRLF; the file has a byte order mark for Excel.
    assert response.content.startswith(b"\xef\xbb\xbf" + MARKER.encode() + b"\r\n")
    marker, headings, data = read_csv(response)
    assert marker == [MARKER]
    assert headings == catalog_labels()
    assert "Do not import" not in headings and headings[0] == "Source key"
    assert data == []


async def test_team_fields_appear_only_while_active(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    other = await make_team(db, owner, name="Elsewhere")
    await add_fields(db, team)
    _, headings, _ = read_csv(await download(client, team, owner))
    assert headings == catalog_labels() + ["Vest colour", "Side of town", "Weather trained", "Weather trained on",
                                           "Hours given"]
    assert read_csv(await download(client, other, owner))[1] == catalog_labels()


async def test_only_whole_team_roster_staff_download(client, db):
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
    for example in (False, True):
        assert (await download(client, team, manager_user, example)).status_code == 200
        for user in (unit_user, teammate_user, site_admin):
            assert (await download(client, team, user, example)).status_code == 403
    team_row = await db.get(Team, team.id)
    team_row.archived_at = NOW
    await db.commit()
    assert (await download(client, team, owner)).status_code == 403


# ========== THE ROUND TRIP ==========

async def import_example(client, db, owner, team):
    """Upload the example file and take the page's own suggestions: the
    column choices, the key column, and each status value's suggested meaning
    (what the Values step fills in). Returns the batch after mapping."""
    response = await download(client, team, owner, example=True)
    assert response.status_code == 200
    assert response.headers["content-disposition"].endswith('county-members-example.csv"')
    marker, headings, data = read_csv(response)
    assert marker == [MARKER] and len(data) == 3 and all(len(row) == len(headings) for row in data)
    uploaded = await upload(client, team, owner, response.content, name="example.csv")
    assert uploaded.status_code == 201, uploaded.text
    batch = uploaded.json()
    assert batch["template_version"] == "members v1"
    assert batch["headers"] == headings

    # Every column is suggested to its own target, with no manual mapping.
    suggested = batch["suggested_mapping"]
    labels = {t["key"]: t["label"] for t in batch["targets"]}
    assert {header: labels[target] for header, target in suggested["columns"].items()} == {h: h for h in headings}
    assert len(set(suggested["columns"].values())) == len(headings)
    assert suggested["key_column"] == "Source key"

    # The Columns step saves the suggestion as it is. Then only the status column
    # asks what its values mean, and the Values step fills in each suggestion.
    body = {"version": batch["version"], "columns": suggested["columns"], "key_column": suggested["key_column"],
            "date_format": suggested["date_format"], "update_policy": suggested["update_policy"]}
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", owner, {**body, "value_maps": {}})
    assert response.status_code == 200, response.text
    saved = response.json()
    asking = [need for need in saved["value_needs"] if need["values"]]
    assert [need["target"] for need in asking] == ["stage"], asking
    value_maps = {"stage": {need["value"]: need["suggestion"] for need in asking[0]["values"]}}
    assert all(meaning is not None for meaning in value_maps["stage"].values())
    response = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", owner,
                          {**body, "version": saved["version"], "value_maps": value_maps})
    assert response.status_code == 200, response.text
    return response.json()


async def test_example_file_imports_with_no_manual_mapping(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    team_id = team.id
    await add_fields(db, team)
    db.add(TeamUnit(team_id=team.id, name="North District", level=0, created_at=NOW))
    await db.commit()
    before = await db.scalar(select(func.count()).select_from(TeamMembership).where(TeamMembership.team_id == team_id))

    batch = await import_example(client, db, owner, team)
    assert batch["counts"] == {"rows": 3, "create": 3}
    rows = await rows_of(client, team, owner, batch["id"])
    assert [row["outcome"] for row in rows] == ["create"] * 3
    assert all(row["messages"] == [] for row in rows)

    result = await commit(client, team, owner, batch)
    assert result["counts"] == {"rows": 3, "created": 3} and result["reconciled"] is True
    after = await db.scalar(select(func.count()).select_from(TeamMembership).where(TeamMembership.team_id == team_id))
    assert after - before == 3
    stages = set((await db.scalars(select(TeamMembership.stage).where(TeamMembership.team_id == team_id))).all())
    assert {"active", "trainee", "historical"} <= stages


async def test_example_file_imports_on_a_team_with_no_units_or_fields(client, db):
    owner = await make_user(db, "owner")
    team = await make_team(db, owner)
    batch = await import_example(client, db, owner, team)
    rows = await rows_of(client, team, owner, batch["id"])
    assert [row["outcome"] for row in rows] == ["create"] * 3 and all(row["messages"] == [] for row in rows)
    assert (await commit(client, team, owner, batch))["counts"] == {"rows": 3, "created": 3}


# ========== THE FIELD GUIDE ==========

def guide_columns_table():
    text = GUIDE.read_text()
    section = text.split("## Columns", 1)[1].split("\n## ", 1)[0]
    return [line for line in section.splitlines() if line.startswith("|")]


def test_the_guide_has_a_row_for_every_column():
    """A column the import can fill is documented, with its label as the
    app shows it, so the guide can't fall behind the catalog."""
    rows = guide_columns_table()
    first_cells = {re.sub(r"[*`]", "", line.split("|")[1]).strip() for line in rows}
    missing = [t.label for t in TARGETS.values() if t.kind != "ignore" and t.label not in first_cells]
    assert not missing, f"Add these to the Columns table in {GUIDE.name}: {missing}"
    # Every guide row is a real column (a renamed or removed target leaves no stale row).
    assert TRAINING_ROW in first_cells, f"Add the training row to the Columns table in {GUIDE.name}"
    assert any(course.code == "IS-100" for course in COURSES)
    known = {t.label for t in TARGETS.values()} | {TRAINING_ROW}
    stale = [cell for cell in first_cells if cell not in known and cell not in ("Column", "---", "") and not set(cell) <= set("-: ")]
    assert not stale, f"These guide rows name no column: {stale}"


def test_the_guide_names_every_accepted_value():
    """The values the guide lists for a choice column are the ones the app accepts."""
    from app.teams.imports.targets import label_for
    text = "\n".join(guide_columns_table())
    for target in TARGETS.values():
        for code in target.choices:
            assert label_for(target, code) in text, f"{target.label}: the guide lacks {label_for(target, code)}"


@pytest.mark.parametrize("kind, heading", [("assets", "Team equipment and kits"), ("sweeps", "Antenna sweeps")])
async def test_equipment_guide_columns(kind, heading):
    from app.teams.imports import assets, sweeps

    guide = GUIDE.with_name("importing-equipment-and-stations.md")
    section = guide.read_text().split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]
    table = section.split("### Columns", 1)[1].split("\n### ", 1)[0]
    rows = [line for line in table.splitlines() if line.startswith("|")]
    labels = {re.sub(r"[*`]", "", line.split("|")[1]).strip() for line in rows[2:]}
    targets = {"assets": assets, "sweeps": sweeps}[kind].TARGETS
    assert labels == {target.label for target in targets.values() if target.kind != "ignore"}
