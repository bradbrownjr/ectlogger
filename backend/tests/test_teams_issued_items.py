"""Issued items (TEAM-ROSTER-DATA-POINTS.md sections 2 to 4): the ID badge,
uniform shirt, vest, helmet, door access and kit a team issued a member.

Who reads them is access.may_see_issued_items over the record's own groups:
roster staff over the record and a support admin read them with notes, the
member reads their own without notes, and nobody else (teammates, staff
outside the record's units, section leadership with any share setting,
strangers) reads them at all. These tests check that on the member page,
the section share, exports, the own-record download and the import; the
kind and field rules; that an issue date is never filled in; versions; the
history holding no value; and account deletion.

Synthetic data only: example.com addresses, invented callsigns.
"""
import itertools
from datetime import date

import pytest
from sqlalchemy import select, text

from app.models import AuditEvent, TeamHistory, TeamIssuedItem, TeamMembership, TeamPolicySetting
from app.teams import access as A
from app.teams.policy import REGISTER
from tests.conftest import auth_headers
from tests.test_teams_custom_fields import NOW, _csv_rows, _record, build, call, csv_bytes, mapped, rows_of

pytestmark = pytest.mark.asyncio
NUMBER, NOTE = "BADGE-7731", "Kept the spare key in the lockbox"


async def world(db, owner):
    """The custom-fields world (a county team, a target record in North, one
    account per kind of viewer) with two items on the target: a badge with a
    number and a note, and a shirt."""
    team, target, users, _ = await build(db, owner)
    badge = TeamIssuedItem(membership_id=target.id, kind="id_badge", number=NUMBER, note=NOTE,
                           issued_on=date(2026, 3, 4), created_at=NOW, version=1)
    shirt = TeamIssuedItem(membership_id=target.id, kind="uniform_shirt", size="L", created_at=NOW, version=1)
    db.add_all([badge, shirt])
    await db.commit()
    return team, target, users, badge.id, shirt.id


def items_of(response):
    return response.json().get("issued_items")


# ========== WHO READS ==========
# viewer: (reads the items, reads the note), or None for no record at all (404).
MEMBER_PAGE = {
    "team_admin": (True, True),
    "roster_mgr": (True, True),
    "unit_in": (True, True),
    "support": (True, True),
    "member": (True, False),
    "unit_out": (False, False),  # finds the record, but it is outside their units
    "teammate": (False, False),
    "section_lead": None,
    "stranger": None,
    "guest": None,
}


@pytest.mark.parametrize("viewer", sorted(MEMBER_PAGE))
async def test_member_page_access_matrix(client, db, owner, viewer):
    team, target, users, _, _ = await world(db, owner)
    response = await call(client, "GET", f"/{team.id}/members/{target.id}", users.get(viewer))
    expected = MEMBER_PAGE[viewer]
    if expected is None:
        assert response.status_code == 404
        assert NUMBER not in response.text
        return
    assert response.status_code == 200, response.text
    reads, notes = expected
    items = items_of(response)
    if not reads:
        assert items is None and NUMBER not in response.text and NOTE not in response.text
        return
    assert [i["kind"] for i in items] == ["id_badge", "uniform_shirt"]
    assert items[0]["number"] == NUMBER and items[1]["size"] == "L"
    assert items[1]["issued_on"] is None  # unknown stays unknown
    assert ("note" in items[0]) is notes and (NOTE in response.text) is notes
    # Only staff over the record change them.
    assert response.json()["actions"]["issued_items"] is (viewer in ("team_admin", "roster_mgr", "unit_in"))
    if viewer == "support":
        events = (await db.scalars(select(AuditEvent.action))).all()
        assert events, "a support read of the record is logged"


async def test_section_leadership_never_reads_items_with_any_share_setting(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200
    assert NUMBER not in share.text and NOTE not in share.text and "issued" not in share.text
    access = await A.load_team_access(db, team, users["section_lead"])
    keys = [k for k in REGISTER if k.startswith("section_share.")]
    for values in itertools.product((True, False), repeat=len(keys)):
        settings = dict(zip(keys, values))
        for consent in (True, False):
            t = A.MemberTarget(membership_id=target.id, stage="active", is_leader=True,
                               share_with_team=consent, share_with_section=consent)
            groups = A.member_read_groups(access, t, settings)
            assert A.RESTRICTED not in groups
            assert not A.may_see_issued_items(access, t)


async def test_hidden_directory_teammate_and_stranger_read_nothing(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "roster_visible_to_members"))
    setting.value = "false"
    await db.commit()
    for viewer in ("teammate", "stranger"):
        response = await call(client, "GET", f"/{team.id}/members/{target.id}", users[viewer])
        assert response.status_code == 404 and NUMBER not in response.text


# ========== WHO CHANGES ==========

@pytest.mark.parametrize("viewer,allowed", [
    ("team_admin", True), ("roster_mgr", True), ("unit_in", True), ("unit_out", False), ("member", False),
    ("teammate", False), ("support", False), ("section_lead", False), ("stranger", False), ("guest", False),
])
async def test_who_may_add_an_item(client, db, owner, viewer, allowed):
    team, target, users, _, _ = await world(db, owner)
    version = (await db.get(TeamMembership, target.id)).version
    response = await call(client, "POST", f"/{team.id}/members/{target.id}/issued-items", users.get(viewer),
                          {"version": version, "kind": "vest", "size": "XL"})
    count = len((await db.scalars(select(TeamIssuedItem.id).where(TeamIssuedItem.membership_id == target.id))).all())
    if allowed:
        assert response.status_code == 201, response.text
        assert count == 3
    else:
        assert response.status_code in (401, 403, 404)
        assert count == 2


# ========== KINDS AND FIELD RULES ==========

@pytest.mark.parametrize("body,problem", [
    ({"kind": "other"}, "Enter what the item is."),
    ({"kind": "other", "name": "   "}, "Enter what the item is."),
    ({"kind": "id_badge", "size": "L"}, "A size goes with a shirt, vest or helmet only."),
    ({"kind": "uniform_shirt", "number": "12"}, "A number goes with an ID badge or door access only."),
    ({"kind": "kit", "issued_on": "2026-03-04", "returned_on": "2026-03-01"}, "The return date is before the issue date."),
    ({"kind": "helmet", "issued_on": "2999-01-01"}, "The date can't be in the future."),
])
async def test_field_rules(client, db, owner, body, problem):
    team, target, users, _, _ = await world(db, owner)
    version = (await db.get(TeamMembership, target.id)).version
    response = await call(client, "POST", f"/{team.id}/members/{target.id}/issued-items", owner, {"version": version, **body})
    assert response.status_code == 422 and response.json()["detail"] == problem


async def test_unknown_kind_and_long_number_are_refused(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/issued-items"
    version = (await db.get(TeamMembership, target.id)).version
    assert (await call(client, "POST", path, owner, {"version": version, "kind": "door_code"})).status_code == 422
    long = await call(client, "POST", path, owner, {"version": version, "kind": "door_access", "number": "9" * 41})
    assert long.status_code == 422


async def test_add_edit_return_remove_with_versions(client, db, owner):
    team, target, users, badge_id, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/issued-items"
    version = (await db.get(TeamMembership, target.id)).version

    added = await call(client, "POST", path, owner, {"version": version, "kind": "door_access", "name": "EOC side door",
                                                     "number": "C-118"})
    assert added.status_code == 201, added.text
    item, version = added.json()["item"], added.json()["version"]
    # Never a default issue date: left out, it stays unknown.
    assert item["issued_on"] is None and item["returned_on"] is None
    # A stale record version is refused.
    stale = await call(client, "PATCH", f"{path}/{item['id']}", owner, {"version": version - 1, "size": None})
    assert stale.status_code == 409
    # The kind's rules apply to the item as a whole on an edit.
    other_kind = await call(client, "PATCH", f"{path}/{item['id']}", owner, {"version": version, "size": "M"})
    assert other_kind.status_code == 422
    edited = await call(client, "PATCH", f"{path}/{item['id']}", owner, {"version": version, "issued_on": "2026-02-01"})
    assert edited.status_code == 200 and edited.json()["item"]["issued_on"] == "2026-02-01"
    version = edited.json()["version"]
    returned = await call(client, "POST", f"{path}/{item['id']}/return", owner, {"version": version, "returned_on": "2026-06-01"})
    assert returned.status_code == 200 and returned.json()["item"]["returned_on"] == "2026-06-01"
    version = returned.json()["version"]
    again = await call(client, "POST", f"{path}/{item['id']}/return", owner, {"version": version, "returned_on": "2026-06-02"})
    assert again.status_code == 409
    # A returned item stays on the record.
    page = (await call(client, "GET", f"/{team.id}/members/{target.id}", owner)).json()
    assert any(i["id"] == item["id"] and i["returned_on"] == "2026-06-01" for i in page["issued_items"])
    removed = await call(client, "DELETE", f"{path}/{item['id']}", owner, {"version": page["version"]})
    assert removed.status_code == 200
    assert await db.scalar(select(TeamIssuedItem.id).where(TeamIssuedItem.id == item["id"])) is None
    # An item on another record is not found through this one.
    other = await _record(db, team, first_name="Bea", last_name="Example")
    await db.commit()
    elsewhere = await call(client, "DELETE", f"/{team.id}/members/{other.id}/issued-items/{badge_id}", owner,
                           {"version": other.version})
    assert elsewhere.status_code == 404


async def test_history_names_the_kind_only(client, db, owner):
    team, target, users, badge_id, _ = await world(db, owner)
    path = f"/{team.id}/members/{target.id}/issued-items"
    version = (await db.get(TeamMembership, target.id)).version
    added = await call(client, "POST", path, owner, {"version": version, "kind": "id_badge", "number": "N-55501",
                                                     "note": "Secret note text"})
    version = added.json()["version"]
    item_id = added.json()["item"]["id"]
    version = (await call(client, "PATCH", f"{path}/{item_id}", owner, {"version": version, "number": "N-55502"})).json()["version"]
    version = (await call(client, "POST", f"{path}/{item_id}/return", owner, {"version": version, "returned_on": "2026-06-01"})).json()["version"]
    assert (await call(client, "DELETE", f"{path}/{item_id}", owner, {"version": version})).status_code == 200
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.item_%"))
                             .order_by(TeamHistory.id))).all()
    assert [r.action for r in rows] == ["membership.item_issued", "membership.item_changed",
                                        "membership.item_returned", "membership.item_removed"]
    for row in rows:
        assert row.details is None or ("N-555" not in str(row.details) and "Secret" not in str(row.details))
    assert all("id_badge" in str(row.details) for row in rows)


async def test_number_and_note_are_encrypted_at_rest(db, owner):
    team, target, users, badge_id, _ = await world(db, owner)
    raw = (await db.execute(text("SELECT number, note FROM team_issued_items WHERE id = :id"), {"id": badge_id})).one()
    assert NUMBER not in raw[0] and NOTE not in raw[1]


# ========== EXPORTS AND THE OWN DOWNLOAD ==========

async def test_a_team_with_no_items_is_offered_no_item_columns(client, db, owner):
    team, target, users, _ = await build(db, owner)
    preview = await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)
    assert not any(c["group"] == "issued_items" for c in preview.json()["available"])


async def test_full_roster_export_columns(client, db, owner):
    team, target, users, badge_id, _ = await world(db, owner)
    db.add(TeamIssuedItem(membership_id=target.id, kind="door_access", name="EOC side door", issued_on=date(2025, 1, 2),
                          returned_on=date(2025, 6, 1), created_at=NOW, version=1))
    await db.commit()
    preview = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)).json()
    offered = {c["key"]: c["label"] for c in preview["available"] if c["group"] == "issued_items"}
    # One per kind the team recorded, off by default.
    assert offered == {"issued:id_badge": "ID badge", "issued:uniform_shirt": "Uniform shirt", "issued:door_access": "Door access"}
    assert not any(c["key"].startswith("issued:") for c in preview["columns"])
    fields = "name,issued:id_badge,issued:uniform_shirt,issued:door_access"
    rows = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields={fields}", owner))
    row = next(r for r in rows if r["Name"] == "Member")
    assert row["ID badge"] == f"No. {NUMBER}, issued 2026-03-04"
    assert row["Uniform shirt"] == "L, issue date unknown"
    assert row["Door access"] == ""  # returned: not out
    assert NOTE not in str(rows)
    # Never in the directory, whoever exports it.
    for viewer in ("team_admin", "teammate"):
        directory = await call(client, "GET", f"/{team.id}/roster/export/preview?kind=directory", users[viewer])
        assert not any(c["group"] == "issued_items" for c in directory.json()["available"])
        refused = await call(client, "GET", f"/{team.id}/roster/export.csv?kind=directory&fields=name,issued:id_badge", users[viewer])
        assert refused.status_code == 422
    # A unit manager outside the record's units gets no row for it.
    out = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields={fields}", users["unit_out"]))
    assert not any(r["Name"] == "Member" for r in out)


async def test_own_download_has_items_without_notes(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    response = await call(client, "GET", f"/{team.id}/me/export.json", users["member"])
    assert response.status_code == 200
    items = response.json()["issued_items"]
    assert [i["kind"] for i in items] == ["id_badge", "uniform_shirt"]
    assert all("note" not in i for i in items) and NOTE not in response.text


# ========== ACCOUNT DELETION ==========

async def test_account_deletion_clears_the_new_user_columns(db, owner):
    from app.teams.accounts import _clear_team_references, _team_user_columns
    columns = {(t.name, c.name) for t, c in _team_user_columns()}
    assert {("team_issued_items", "created_by_id"), ("team_issued_items", "updated_by_id")} <= columns
    team, target, users, badge_id, _ = await world(db, owner)
    item = await db.get(TeamIssuedItem, badge_id)
    item.created_by_id = item.updated_by_id = users["unit_in"].id
    await db.commit()
    await _clear_team_references(db, users["unit_in"].id)
    await db.commit()
    db.expire_all()
    item = await db.get(TeamIssuedItem, badge_id)
    assert item.created_by_id is None and item.updated_by_id is None


# ========== RETENTION ==========

async def test_removing_contact_details_keeps_items(client, db, owner):
    team, target, users, badge_id, _ = await world(db, owner)
    member = await db.get(TeamMembership, target.id)
    member.stage, member.historical_disposition, member.historical_on = "historical", "left", date(2024, 1, 1)
    await db.commit()
    cleared = await call(client, "POST", f"/{team.id}/members/{target.id}/clear-contact", owner, {"version": member.version})
    assert cleared.status_code == 200, cleared.text
    item = await db.get(TeamIssuedItem, badge_id)
    await db.refresh(item)
    assert item.number == NUMBER and item.note == NOTE


# ========== IMPORT ==========

async def items(db, membership_id):
    return (await db.scalars(select(TeamIssuedItem).where(TeamIssuedItem.membership_id == membership_id)
                             .order_by(TeamIssuedItem.id).execution_options(populate_existing=True))).all()


async def commit(client, team, owner, batch_id):
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch_id}", owner)).json()
    response = await call(client, "POST", f"/{team.id}/imports/{batch_id}/commit", owner, {"version": detail["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def reverse(client, team, owner, batch_id):
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch_id}", owner)).json()
    response = await call(client, "POST", f"/{team.id}/imports/{batch_id}/reverse", owner, {"version": detail["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def test_import_targets_and_aliases(client, db, owner):
    team, target, users, _ = await build(db, owner)
    # build() made team fields named "Shirt size" and "Door access": a team's
    # own field keeps its heading. A team without them gets the built-in ones.
    from app.teams.imports.targets import suggest_columns
    headers = ["Badge (received when?)", "Uniform Shirt (received and when?)", "Door access (Key holder?)",
               "Shirt size", "Badge number", "Vest issued", "Door access issued"]
    assert suggest_columns(headers) == {
        "Badge (received when?)": "badge_issued", "Uniform Shirt (received and when?)": "shirt_issued",
        "Door access (Key holder?)": "door_access", "Shirt size": "shirt_size", "Badge number": "badge_number",
        "Vest issued": "vest_issued", "Door access issued": "door_access_issued"}
    up = await client.post(f"/api/teams/{team.id}/imports", headers=auth_headers(owner),
                           files={"file": ("r.csv", csv_bytes(",".join(headers), "y,,,,,,"), "text/csv")},
                           data={"kind": "members"})
    detail = up.json()
    groups = {t["key"]: t["group"] for t in detail["targets"]}
    assert all(groups[k] == "issued_items" for k in ("badge_issued", "badge_number", "shirt_issued", "shirt_size",
                                                      "vest_issued", "door_access", "door_access_issued"))
    suggested = detail["suggested_mapping"]["columns"]
    assert suggested["Shirt size"] == "custom:shirt_size"
    assert suggested["Badge (received when?)"] == "badge_issued"


async def test_import_create_update_blank_and_reverse(client, db, owner):
    team, target, users, _ = await build(db, owner)
    hand = await _record(db, team, first_name="Bea", last_name="Example", callsign="KB1BEAX")
    hand_id = hand.id
    # Bea already has a shirt (M, no date) and a second, hand-added shirt.
    db.add_all([TeamIssuedItem(membership_id=hand_id, kind="uniform_shirt", size="M", created_at=NOW, version=1),
                TeamIssuedItem(membership_id=hand_id, kind="uniform_shirt", size="S", note="spare", created_at=NOW, version=1)])
    await db.commit()
    columns = {"Key": "key", "First": "first_name", "Last": "last_name", "Call": "callsign",
               "Badge (received when?)": "badge_issued", "Badge number": "badge_number",
               "Uniform Shirt (received and when?)": "shirt_issued", "Shirt size": "shirt_size",
               "Door access (Key holder?)": "door_access", "Vest issued": "vest_issued"}
    data = csv_bytes("Key,First,Last,Call,Badge (received when?),Badge number,Uniform Shirt (received and when?),Shirt size,"
                     "Door access (Key holder?),Vest issued",
                     "k1,Cal,Example,KB1CALX,2026-03-04,B-1,yes,L,Y,",
                     "k2,Bea,Example,KB1BEAX,,,2025-05-06,L,no,",
                     "k3,Dee,Example,KB1DEEX,,,,,,someday")
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["k1"]["outcome"] == "create"
    assert rows["k3"]["outcome"] == "error"
    assert rows["k3"]["messages"] == [{"column": "Vest issued", "text": "Enter a date like 2026-12-08, or yes."}]
    accepted = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows['k2']['id']}", owner,
                          {"version": batch["version"], "decision": "accept", "match_membership_id": hand_id})
    lines = {i["field"]: i for i in accepted.json()["row"]["items"]}
    # fill_blanks: the shirt's size differs (not changed), its date is set; door "no" changes nothing.
    assert lines["shirt_size"]["action"] == "change" and not lines["shirt_size"]["applied"]
    assert lines["shirt_issued"]["action"] == "set" and lines["shirt_issued"]["applied"]
    assert lines["door_access"]["action"] == "same" and not lines["door_access"]["applied"]
    assert "badge_issued" not in lines  # blank cells are unknown
    await commit(client, team, owner, batch["id"])

    created_id = next(r for r in await rows_of(client, team, owner, batch["id"]) if r["key_value"] == "k1")["membership_id"]
    made = {i.kind: i for i in await items(db, created_id)}
    assert set(made) == {"id_badge", "uniform_shirt", "door_access"}
    assert made["id_badge"].issued_on == date(2026, 3, 4) and made["id_badge"].number == "B-1"
    # "yes" and "Y": issued, the date unknown and never filled in.
    assert made["uniform_shirt"].issued_on is None and made["uniform_shirt"].size == "L"
    assert made["door_access"].issued_on is None
    bea = await items(db, hand_id)
    assert [(i.size, i.issued_on) for i in bea] == [("M", date(2025, 5, 6)), ("S", None)]  # the second is left alone

    # "update" replaces the size; then "no" for door access with a current item is shown, never applied.
    db.add(TeamIssuedItem(membership_id=hand_id, kind="door_access", created_at=NOW, version=1))
    await db.commit()
    again = await mapped(client, team, owner, csv_bytes("Key,Shirt size,Door access (Key holder?)", "k2,XL,No"),
                         {"Key": "key", "Shirt size": "shirt_size", "Door access (Key holder?)": "door_access"},
                         update_policy="update")
    row = (await rows_of(client, team, owner, again["id"]))[0]
    lines = {i["field"]: i for i in row["items"]}
    assert lines["shirt_size"]["applied"] and not lines["door_access"]["applied"]
    assert "never marks an item returned" in lines["door_access"]["note"]
    await commit(client, team, owner, again["id"])
    assert [i.size for i in await items(db, hand_id) if i.kind == "uniform_shirt"] == ["XL", "S"]

    # Reverse the second, then the first: Bea's shirt goes back to M with no
    # date; the new record and its items go.
    await reverse(client, team, owner, again["id"])
    assert [i.size for i in await items(db, hand_id) if i.kind == "uniform_shirt"] == ["M", "S"]
    await reverse(client, team, owner, batch["id"])
    assert [(i.size, i.issued_on) for i in await items(db, hand_id) if i.kind == "uniform_shirt"] == [("M", None), ("S", None)]
    assert await db.get(TeamMembership, created_id) is None
    assert await items(db, created_id) == []
    # The history names fields and kinds, never a number or size.
    texts = " ".join(str(r.details) for r in (await db.scalars(select(TeamHistory))).all())
    assert "B-1" not in texts and "'XL'" not in texts


async def test_reverse_keeps_an_item_changed_since(client, db, owner):
    team, target, users, _ = await build(db, owner)
    hand = await _record(db, team, first_name="Bea", last_name="Example", callsign="KB1BEAX")
    hand_id = hand.id
    await db.commit()
    batch = await mapped(client, team, owner, csv_bytes("Call,Badge number", "KB1BEAX,B-9"),
                         {"Call": "callsign", "Badge number": "badge_number"})
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{row['id']}", owner,
               {"version": batch["version"], "decision": "accept", "match_membership_id": hand_id})
    await commit(client, team, owner, batch["id"])
    badge = (await items(db, hand_id))[0]
    version = await db.scalar(select(TeamMembership.version).where(TeamMembership.id == hand_id))
    changed = await call(client, "PATCH", f"/{team.id}/members/{hand_id}/issued-items/{badge.id}", owner,
                         {"version": version, "issued_on": "2026-01-02"})
    assert changed.status_code == 200
    await reverse(client, team, owner, batch["id"])
    # The item the import made was changed since, so it stays, and the row says so.
    assert [(i.number, i.issued_on) for i in await items(db, hand_id)] == [("B-9", date(2026, 1, 2))]
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert row["outcome"] == "kept"
    assert row["messages"] == [{"column": "Badge number", "text": "Changed after the import, so it was kept."}]


async def test_import_cannot_give_details_with_a_no(client, db, owner):
    team, target, users, _ = await build(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("First,Door,Door date", "Cal,no,2026-01-01"),
                         {"First": "first_name", "Door": "door_access", "Door date": "door_access_issued"})
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert row["outcome"] == "error"
    assert row["messages"][0]["column"] == "Door"
