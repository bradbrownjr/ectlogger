"""Team fields (Teams M2-3): a team's own typed fields and their values,
through the API.

Who reads a value is decided by access.custom_field_read over the record's
own field groups: audience staff reads like RESTRICTED, member like SKILLS,
team also reaches teammates who see the directory, never section
leadership. These tests check that matrix on every place a value appears
(member page, roster export, the member's own download, the import
preview), the editors rule, the per-kind checks, versions, limits, the
archive/remove/choice rules, retention, import and reversal, and that the
history never holds a value.

Synthetic data only: example.com addresses, 555-01xx numbers, invented
names and callsigns with a four-letter suffix.
"""
import json
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.models import (
    TeamCustomField, TeamCustomValue, TeamGrant, TeamHistory, TeamMemberProfile, TeamMembership,
    TeamPolicySetting, TeamSectionLink, TeamUnit, TeamUnitAssignment, User, UserRole,
)
from app.teams import access as A
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
# The values on the target record; none may reach the history.
DOOR, SHIRT_LABEL = "Door 4 badge KZ", "Large"
VALUES = {"door_access": DOOR, "iar_account": "yes", "shirt_size": "l"}


# ========== THE WORLD ==========

CALLSIGNS = {"roster_mgr": "KC1RMGR", "unit_in": "KC1UNIN", "unit_out": "KC1UNOT", "member": "KC1MEMB",
             "teammate": "KC1TMAT", "section_lead": "KC1SECL", "stranger": "KC1STRG", "support": "KC1SUPP"}


async def _user(db, key, role=UserRole.USER, **extra):
    user = User(email=f"{key}@example.com", callsign=CALLSIGNS[key], name=key.title(), role=role,
                is_active=True, **extra)
    db.add(user)
    await db.flush()
    return user


async def _record(db, team, user=None, *, stage="active", units=(), grants=(), **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, created_at=NOW,
                            stage_changed_at=NOW)
    if stage == "historical":
        member.historical_disposition, member.historical_on = "left", date(2024, 1, 1)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own", **profile))
    for unit in units:
        db.add(TeamUnitAssignment(membership_id=member.id, unit_id=unit.id, is_primary=True, created_at=NOW))
    for kind, unit in grants:
        db.add(TeamGrant(membership_id=member.id, kind=kind, unit_id=unit.id if unit else None, granted_at=NOW))
    await db.flush()
    return member


def _field(team, key, label, kind, audience, editors="staff", choices=(), order=0, **extra):
    return TeamCustomField(team_id=team.id, key=key, label=label, kind=kind, audience=audience, editors=editors,
                           choices=json.dumps([{"code": c, "label": l} for c, l in choices]), sort_order=order,
                           created_at=NOW, **extra)


async def build(db, owner):
    """A county team with three fields (one per audience), a target record
    in North holding a value for each, and one account per kind of viewer."""
    users = {"team_admin": owner}
    for key in ("roster_mgr", "unit_in", "unit_out", "member", "teammate", "section_lead", "stranger"):
        users[key] = await _user(db, key)
    users["support"] = await _user(db, "support", role=UserRole.ADMIN, mfa_enabled=True)
    team = await create_team(db, owner, name="County")
    section = await create_team(db, users["section_lead"], name="Section", kind="section")
    team.discoverable = True
    north, south = TeamUnit(team_id=team.id, name="North", created_at=NOW), TeamUnit(team_id=team.id, name="South", created_at=NOW)
    db.add_all([north, south])
    await db.flush()
    await _record(db, team, users["roster_mgr"], grants=[("roster_manager", None)])
    await _record(db, team, users["unit_in"], units=[north], grants=[("roster_manager", north)])
    await _record(db, team, users["unit_out"], units=[south], grants=[("roster_manager", south)])
    await _record(db, team, users["teammate"])
    # The target: consents to share with the team and the section, so the
    # section's share and the directory both include the record.
    target = await _record(db, team, users["member"], units=[north], share_with_team=True, share_with_section=True)
    db.add(TeamSectionLink(team_id=team.id, section_team_id=section.id, status="active", requested_at=NOW,
                           accepted_at=NOW))
    fields = {
        "door_access": _field(team, "door_access", "Door access", "text", "staff", order=0),
        "iar_account": _field(team, "iar_account", "IaR account", "yes_no", "member", "member", order=1),
        "shirt_size": _field(team, "shirt_size", "Shirt size", "choice", "team",
                             choices=[("m", "Medium"), ("l", SHIRT_LABEL)], order=2),
    }
    db.add_all(fields.values())
    await db.flush()
    for key, value in VALUES.items():
        db.add(TeamCustomValue(membership_id=target.id, field_id=fields[key].id, value=value, updated_at=NOW))
    await db.commit()
    return team, target, users, {k: f.id for k, f in fields.items()}


async def call(client, method, path, user, body=None, **kwargs):
    headers = auth_headers(user) if user is not None else {}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, "/api/teams" + path, headers=headers, **kwargs)


def shown(response):
    return {item["key"]: item for item in response.json().get("custom_fields", [])}


# ========== WHO READS ==========

# Which of the target's fields each viewer reads on the member page; None
# means the record itself is not visible (404).
MEMBER_PAGE = {
    "team_admin": {"door_access", "iar_account", "shirt_size"},
    "roster_mgr": {"door_access", "iar_account", "shirt_size"},
    "unit_in": {"door_access", "iar_account", "shirt_size"},
    # Out of scope: the directory's view, so the team audience only.
    "unit_out": {"shirt_size"},
    "member": {"iar_account", "shirt_size"},
    "teammate": {"shirt_size"},
    "support": {"door_access", "iar_account", "shirt_size"},
    "section_lead": None,
    "stranger": None,
    "guest": None,
}


@pytest.mark.parametrize("viewer", sorted(MEMBER_PAGE))
async def test_member_page_audience_matrix(client, db, owner, viewer):
    team, target, users, _ = await build(db, owner)
    response = await call(client, "GET", f"/{team.id}/members/{target.id}", users.get(viewer))
    expected = MEMBER_PAGE[viewer]
    if expected is None:
        assert response.status_code == 404
        assert DOOR not in response.text
        return
    assert response.status_code == 200, response.text
    got = shown(response)
    assert set(got) == expected
    if "door_access" not in expected:
        assert DOOR not in response.text
    if "shirt_size" in got:
        assert got["shirt_size"]["value"] == "l" and got["shirt_size"]["display"] == SHIRT_LABEL
    if "iar_account" in got:
        assert got["iar_account"]["display"] == "Yes"


async def test_teammate_without_directory_and_section_share_read_nothing(client, db, owner):
    team, target, users, _ = await build(db, owner)
    # Every section_share.* setting is on by default; the section's share
    # still never carries a team field.
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200 and "Medium" not in share.text and SHIRT_LABEL not in share.text
    assert DOOR not in share.text and "custom_fields" not in share.text
    setting = await db.scalar(select(TeamPolicySetting).where(
        TeamPolicySetting.team_id == team.id, TeamPolicySetting.key == "roster_visible_to_members"))
    setting.value = "false"
    await db.commit()
    hidden = await call(client, "GET", f"/{team.id}/members/{target.id}", users["teammate"])
    assert hidden.status_code == 404
    # The access rule alone, with a section share handed in: still nothing.
    access = await A.load_team_access(db, team, users["section_lead"])
    field = await db.get(TeamCustomField, (await db.scalar(select(TeamCustomField.id).where(
        TeamCustomField.key == "shirt_size"))))
    t = A.MemberTarget(membership_id=target.id, stage="active", share_with_team=True, share_with_section=True)
    assert A.member_read_groups(access, t, {"section_share.member_list": True}) == frozenset({A.IDENTITY, A.CONTACT})
    assert not A.custom_field_read(access, t, field)


async def test_record_value_carries_choices_only_for_an_editor(client, db, owner):
    """The member page sends a choice field's choices with an editable value,
    so the form needs no second request; a read-only one gets none."""
    team, target, users, ids = await build(db, owner)
    page = f"/{team.id}/members/{target.id}"
    staff = shown(await call(client, "GET", page, users["team_admin"]))["shirt_size"]
    assert staff["editable"] is True
    assert [c["code"] for c in staff["choices"]] == ["m", "l"]
    teammate = shown(await call(client, "GET", page, users["teammate"]))["shirt_size"]
    assert teammate["editable"] is False and "choices" not in teammate


@pytest.mark.parametrize("consent", [True, False])
async def test_team_contact_detail_field_follows_sharing_consent(client, db, owner, consent):
    """A team-audience field marked as a contact detail reaches a teammate
    only when the member shares contact details with the team (the CONTACT
    group of the directory); staff read it either way. A team field without
    the mark is unaffected."""
    team, target, users, ids = await build(db, owner)
    radio = _field(team, "home_radio", "Home radio phone", "text", "team", contact_detail=True, order=5)
    db.add(radio)
    await db.flush()
    db.add(TeamCustomValue(membership_id=target.id, field_id=radio.id, value="207-555-0144", updated_at=NOW))
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == target.id))
    profile.share_with_team = consent
    await db.commit()
    page = f"/{team.id}/members/{target.id}"
    for viewer in ("teammate", "unit_out"):
        got = shown(await call(client, "GET", page, users[viewer]))
        assert ("home_radio" in got) is consent, viewer
        assert "shirt_size" in got  # no contact mark: as before
    for viewer in ("team_admin", "unit_in", "member", "support"):
        assert "home_radio" in shown(await call(client, "GET", page, users[viewer])), viewer
    # The directory export follows the same rule, whoever exports it.
    for viewer in ("teammate", "team_admin"):
        rows = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind=directory&fields=name,custom:home_radio",
                                    users[viewer]))
        row = next(r for r in rows if r["Name"] == "Member")
        assert row["Home radio phone"] == ("207-555-0144" if consent else ""), viewer
    staff_rows = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields=name,custom:home_radio", owner))
    assert next(r for r in staff_rows if r["Name"] == "Member")["Home radio phone"] == "207-555-0144"


# Export columns: (directory columns, staff columns) offered, None when the
# export is refused.
EXPORT_COLUMNS = {
    "team_admin": ({"custom:shirt_size"}, {"custom:door_access", "custom:iar_account", "custom:shirt_size"}),
    "roster_mgr": ({"custom:shirt_size"}, {"custom:door_access", "custom:iar_account", "custom:shirt_size"}),
    "unit_in": ({"custom:shirt_size"}, {"custom:door_access", "custom:iar_account", "custom:shirt_size"}),
    "unit_out": ({"custom:shirt_size"}, {"custom:door_access", "custom:iar_account", "custom:shirt_size"}),
    "member": ({"custom:shirt_size"}, None),
    "teammate": ({"custom:shirt_size"}, None),
    "support": (None, None),
    "section_lead": (None, None),
    "stranger": (None, None),
    "guest": (None, None),
}


def _csv_rows(response):
    import csv
    import io
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


@pytest.mark.parametrize("viewer", sorted(EXPORT_COLUMNS))
async def test_export_columns_and_cells(client, db, owner, viewer):
    team, target, users, _ = await build(db, owner)
    user = users.get(viewer)
    for kind, expected in zip(("directory", "staff"), EXPORT_COLUMNS[viewer]):
        preview = await call(client, "GET", f"/{team.id}/roster/export/preview?kind={kind}", user)
        if expected is None:
            assert preview.status_code in (403, 404)
            continue
        assert preview.status_code == 200
        offered = {c["key"] for c in preview.json()["available"] if c["key"].startswith("custom:")}
        assert offered == expected
        # Off by default.
        assert not any(c["key"].startswith("custom:") for c in preview.json()["columns"])
        columns = ",".join(["name", *sorted(expected)])
        csv_rows = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind={kind}&fields={columns}", user))
        row = next((r for r in csv_rows if r["Name"] == "Member"), None)
        if kind == "staff" and viewer == "unit_out":
            assert row is None  # the target is outside their units
            continue
        assert row is not None
        assert row["Shirt size"] == SHIRT_LABEL
        if kind == "staff":
            assert row["Door access"] == DOOR and row["IaR account"] == "Yes"
        else:
            assert "Door access" not in row


@pytest.mark.parametrize("viewer,fields", [("member", {"iar_account", "shirt_size"}), ("team_admin", {"iar_account", "shirt_size"})])
async def test_own_download_has_the_member_audiences(client, db, owner, viewer, fields):
    team, target, users, ids = await build(db, owner)
    response = await call(client, "GET", f"/{team.id}/me/export.json", users[viewer])
    assert response.status_code == 200
    got = {f["key"]: f for f in response.json()["custom_fields"]}
    assert set(got) == fields and DOOR not in response.text
    if viewer == "member":
        assert got["iar_account"]["value"] == "yes" and got["shirt_size"]["display"] == SHIRT_LABEL
    else:
        assert got["iar_account"]["value"] is None  # nothing recorded: unknown


async def test_definitions_list_by_viewer(client, db, owner):
    team, target, users, ids = await build(db, owner)
    staff = (await call(client, "GET", f"/{team.id}/custom-fields", users["unit_out"])).json()
    assert [f["key"] for f in staff] == ["door_access", "iar_account", "shirt_size"]
    assert staff[0]["in_use"] is True and "version" in staff[0]
    mine = (await call(client, "GET", f"/{team.id}/custom-fields", users["member"])).json()
    assert [f["key"] for f in mine] == ["iar_account", "shirt_size"] and "version" not in mine[0]
    for viewer in ("stranger", "section_lead", "guest"):
        assert (await call(client, "GET", f"/{team.id}/custom-fields", users.get(viewer))).status_code in (403, 404)
    support = await call(client, "GET", f"/{team.id}/custom-fields", users["support"])
    assert support.status_code == 200 and len(support.json()) == 3
    # Defining fields is the team administrator's alone.
    for viewer in ("roster_mgr", "unit_in", "member", "support"):
        refused = await call(client, "POST", f"/{team.id}/custom-fields", users[viewer], {"label": "Badge", "kind": "text"})
        assert refused.status_code == 403, viewer


# ========== WHO WRITES ==========

@pytest.mark.parametrize("viewer,key,status", [
    ("member", "iar_account", 200),     # editors member, on their own record
    ("member", "shirt_size", 403),      # editors staff
    ("member", "door_access", 403),     # staff audience: not even readable
    ("teammate", "shirt_size", 403),
    ("unit_in", "door_access", 200),
    ("unit_in", "shirt_size", 200),
    ("unit_out", "shirt_size", 403),
    ("support", "door_access", 403),
    ("roster_mgr", "iar_account", 200),
])
async def test_editors_rule(client, db, owner, viewer, key, status):
    team, target, users, ids = await build(db, owner)
    new = {"iar_account": "no", "shirt_size": "m", "door_access": "Door 5"}[key]
    response = await call(client, "PATCH", f"/{team.id}/members/{target.id}/profile", users[viewer],
                          {"version": 1, "custom_fields": {key: new}})
    assert response.status_code == status, response.text
    stored = await db.scalar(select(TeamCustomValue.value).where(
        TeamCustomValue.membership_id == target.id, TeamCustomValue.field_id == ids[key]))
    assert stored == (new if status == 200 else VALUES[key])


async def test_yes_no_unknown_is_not_no(client, db, owner):
    team, target, users, ids = await build(db, owner)
    path = f"/{team.id}/members/{target.id}"
    # Another record has no value: unknown, not "no".
    other = (await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == users["teammate"].id)))
    fresh = shown(await call(client, "GET", f"/{team.id}/members/{other}", owner))
    assert fresh["iar_account"]["value"] is None and fresh["iar_account"]["display"] is None
    set_no = await call(client, "PATCH", path + "/profile", users["member"], {"version": 1, "custom_fields": {"iar_account": False}})
    assert shown(set_no)["iar_account"]["value"] == "no" and shown(set_no)["iar_account"]["display"] == "No"
    cleared = await call(client, "PATCH", path + "/profile", users["member"], {"version": 2, "custom_fields": {"iar_account": None}})
    assert cleared.status_code == 200 and shown(cleared)["iar_account"]["value"] is None
    assert await db.scalar(select(TeamCustomValue.id).where(TeamCustomValue.field_id == ids["iar_account"])) is None
    # Unknown exports as a blank cell, never "No".
    rows = _csv_rows(await call(client, "GET", f"/{team.id}/roster/export.csv?kind=staff&fields=name,custom:iar_account", owner))
    assert {r["IaR account"] for r in rows} == {""}


@pytest.mark.parametrize("kind,value,status,stored", [
    ("text", "  Badge 12  ", 200, "Badge 12"),
    ("text", "   ", 422, None),
    ("text", "x" * 501, 422, None),
    ("number", "12.50", 200, "12.50"),
    ("number", 7, 200, "7"),
    ("number", "-0.5", 200, "-0.5"),
    ("number", "1,000", 422, None),
    ("number", "1e5", 422, None),
    ("number", "1234567890123456", 422, None),
    ("number", True, 422, None),
    ("date", "2026-12-08", 200, "2026-12-08"),
    ("date", "12/08/2026", 422, None),
    ("date", "2026-02-30", 422, None),
    ("date", "20261208", 422, None),
    ("choice", "m", 200, "m"),
    ("choice", "Medium", 422, None),
    ("yes_no", "maybe", 422, None),
    ("yes_no", True, 200, "yes"),
])
async def test_value_checks_per_kind(client, db, owner, kind, value, status, stored):
    team, target, users, _ = await build(db, owner)
    db.add(_field(team, "probe", "Probe", kind, "staff", choices=[("m", "Medium")] if kind == "choice" else (), order=9))
    await db.commit()
    response = await call(client, "PATCH", f"/{team.id}/members/{target.id}/profile", owner,
                          {"version": 1, "custom_fields": {"probe": value}})
    assert response.status_code == status, response.text
    if status == 200:
        assert shown(response)["probe"]["value"] == stored
    else:
        assert "Probe" in response.json()["detail"] and str(value) not in response.json()["detail"]


async def test_values_take_the_profile_version(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path = f"/{team.id}/members/{target.id}"
    first = await call(client, "PATCH", path + "/profile", owner, {"version": 1, "custom_fields": {"door_access": "Door 9"}})
    assert first.json()["profile_version"] == 2
    stale = await call(client, "PATCH", path + "/profile", users["member"], {"version": 1, "custom_fields": {"iar_account": "no"}})
    assert stale.status_code == 409
    # The same value again changes nothing: no new version, no history row.
    count = await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "membership.profile_updated").order_by(TeamHistory.id.desc()))
    same = await call(client, "PATCH", path + "/profile", owner, {"version": 2, "custom_fields": {"door_access": "Door 9"}})
    assert same.json()["profile_version"] == 2
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "membership.profile_updated").order_by(TeamHistory.id.desc())) == count
    # A profile field and a team field together take one version.
    both = await call(client, "PATCH", path + "/profile", owner, {"version": 2, "town": "Alfred", "custom_fields": {"door_access": "Door 8"}})
    assert both.json()["profile_version"] == 3
    history = json.loads(await db.scalar(select(TeamHistory.details).where(
        TeamHistory.action == "membership.profile_updated").order_by(TeamHistory.id.desc())))
    assert history == {"fields": ["town"], "custom_fields": ["Door access"]}
    unknown = await call(client, "PATCH", path + "/profile", owner, {"version": 3, "custom_fields": {"nope": "x"}})
    assert unknown.status_code == 403


# ========== DEFINITIONS ==========

async def test_field_lifecycle_and_rules(client, db, owner):
    team, target, users, ids = await build(db, owner)
    root = f"/{team.id}/custom-fields"
    added = await call(client, "POST", root, owner, {"label": "Door access", "kind": "text"})
    assert added.status_code == 201 and added.json()["key"] == "door_access_2"  # the key is taken
    taken = await call(client, "POST", root, owner, {"key": "door_access", "label": "Doors", "kind": "text"})
    assert taken.status_code == 409
    bad = await call(client, "POST", root, owner, {"label": "Size", "kind": "choice"})
    assert bad.status_code == 422
    mixed = await call(client, "POST", root, owner, {"label": "Secret", "kind": "text", "audience": "staff", "editors": "member"})
    assert mixed.status_code == 422

    shirt = (await call(client, "GET", root, owner)).json()[2]
    path = f"{root}/{shirt['id']}"
    # Kind can't change once a value exists; a used choice can't be removed.
    assert (await call(client, "PATCH", path, owner, {"version": shirt["version"], "kind": "text"})).status_code == 409
    removed = await call(client, "PATCH", path, owner, {"version": shirt["version"], "choices": [{"code": "m", "label": "Medium"}]})
    assert removed.status_code == 409
    relabel = await call(client, "PATCH", path, owner, {"version": shirt["version"], "choices": [
        {"code": "m", "label": "Medium"}, {"code": "l", "label": "Large (L)"}, {"code": "xl", "label": "Extra large"}]})
    assert relabel.status_code == 200 and relabel.json()["version"] == shirt["version"] + 1
    stale = await call(client, "PATCH", path, owner, {"version": shirt["version"], "label": "Shirt"})
    assert stale.status_code == 409
    drop_unused = await call(client, "PATCH", path, owner, {"version": shirt["version"] + 1, "choices": [
        {"code": "m", "label": "Medium"}, {"code": "l", "label": "Large (L)"}]})
    assert drop_unused.status_code == 200
    no_key_change = await call(client, "PATCH", path, owner, {"version": shirt["version"] + 2, "key": "shirt"})
    assert no_key_change.status_code == 422

    # Remove: refused while a value exists; archive instead.
    assert (await call(client, "DELETE", path, owner, {"version": shirt["version"] + 2})).status_code == 409
    archived = await call(client, "POST", path + "/archive", owner, {"version": shirt["version"] + 2})
    assert archived.status_code == 200 and archived.json()["archived"] is True
    # Hidden from the member and teammates; staff still read it, marked archived.
    assert "shirt_size" not in shown(await call(client, "GET", f"/{team.id}/members/{target.id}", users["member"]))
    staff_view = shown(await call(client, "GET", f"/{team.id}/members/{target.id}", owner))
    assert staff_view["shirt_size"]["archived"] is True and staff_view["shirt_size"]["editable"] is False
    write = await call(client, "PATCH", f"/{team.id}/members/{target.id}/profile", owner,
                       {"version": 1, "custom_fields": {"shirt_size": "m"}})
    assert write.status_code == 403
    # Still exportable by staff, no longer in the directory export.
    staff_cols = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)).json()["available"]
    dir_cols = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=directory", owner)).json()["available"]
    assert "custom:shirt_size" in {c["key"] for c in staff_cols} and "custom:shirt_size" not in {c["key"] for c in dir_cols}
    restored = await call(client, "POST", path + "/restore", owner, {"version": shirt["version"] + 3})
    assert restored.status_code == 200 and restored.json()["archived"] is False

    # An unused field is removed, and its key is never used again.
    fresh = added.json()
    gone = await call(client, "DELETE", f"{root}/{fresh['id']}", owner, {"version": fresh["version"]})
    assert gone.status_code == 200
    again = await call(client, "POST", root, owner, {"key": "door_access_2", "label": "Again", "kind": "text"})
    assert again.status_code == 409
    # Kind changes freely while no value exists.
    again = (await call(client, "POST", root, owner, {"label": "Badge number", "kind": "text"})).json()
    changed = await call(client, "PATCH", f"{root}/{again['id']}", owner, {"version": again["version"], "kind": "number"})
    assert changed.status_code == 200 and changed.json()["kind"] == "number"

    # Order: every active id once.
    fields = (await call(client, "GET", root, owner)).json()
    ids_now = [f["id"] for f in fields if not f["archived"]]
    assert (await call(client, "PUT", f"{root}/order", owner, {"ids": ids_now[1:]})).status_code == 409
    ordered = await call(client, "PUT", f"{root}/order", owner, {"ids": list(reversed(ids_now))})
    assert [f["id"] for f in ordered.json() if not f["archived"]] == list(reversed(ids_now))

    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.action.like("custom_field.%")))).all()
    assert set(actions) == {"custom_field.added", "custom_field.changed", "custom_field.archived",
                            "custom_field.restored", "custom_field.removed", "custom_field.reordered"}


async def test_thirty_active_fields(client, db, owner):
    team = await create_team(db, owner, name="County")
    await db.commit()
    root = f"/{team.id}/custom-fields"
    made = [(await call(client, "POST", root, owner, {"label": f"Field {n}", "kind": "text"})).json() for n in range(30)]
    assert len({f["key"] for f in made}) == 30
    assert (await call(client, "POST", root, owner, {"label": "One more", "kind": "text"})).status_code == 409
    first = made[0]
    assert (await call(client, "POST", f"{root}/{first['id']}/archive", owner, {"version": first["version"]})).status_code == 200
    assert (await call(client, "POST", root, owner, {"label": "One more", "kind": "text"})).status_code == 201
    restore = await call(client, "POST", f"{root}/{first['id']}/restore", owner, {"version": first["version"] + 1})
    assert restore.status_code == 409


async def test_archived_team_refuses_changes(client, db, owner):
    team, target, users, ids = await build(db, owner)
    team.archived_at = NOW
    await db.commit()
    assert (await call(client, "POST", f"/{team.id}/custom-fields", owner, {"label": "X", "kind": "text"})).status_code == 403
    write = await call(client, "PATCH", f"/{team.id}/members/{target.id}/profile", users["member"],
                       {"version": 1, "custom_fields": {"iar_account": "no"}})
    assert write.status_code == 403


# ========== RETENTION ==========

async def test_clear_contact_details_removes_contact_fields_only(client, db, owner):
    team, target, users, ids = await build(db, owner)
    alt = _field(team, "alt_phone", "Other phone", "text", "staff", contact_detail=True, order=5)
    db.add(alt)
    former = await _record(db, team, stage="historical", first_name="Fern", last_name="Former")
    await db.flush()
    db.add_all([TeamCustomValue(membership_id=former.id, field_id=alt.id, value="207-555-0142", updated_at=NOW),
                TeamCustomValue(membership_id=former.id, field_id=ids["shirt_size"], value="m", updated_at=NOW)])
    await db.commit()
    path = f"/{team.id}/members/{former.id}/clear-contact"
    cleared = await call(client, "POST", path, owner, {"version": 1})
    assert cleared.status_code == 200
    left = dict((await db.execute(select(TeamCustomValue.field_id, TeamCustomValue.value).where(
        TeamCustomValue.membership_id == former.id))).all())
    assert left == {ids["shirt_size"]: "m"}
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "member.contact_cleared")) is not None
    # Nothing left to clear: no change, no second history row.
    again = await call(client, "POST", path, owner, {"version": cleared.json()["version"]})
    assert again.status_code == 200
    assert len((await db.scalars(select(TeamHistory.id).where(TeamHistory.action == "member.contact_cleared"))).all()) == 1


async def test_account_deletion_clears_the_new_user_columns(db, owner):
    from app.teams.accounts import _clear_team_references, _team_user_columns
    columns = {(t.name, c.name) for t, c in _team_user_columns()}
    assert {("team_custom_fields", "created_by_id"), ("team_custom_fields", "updated_by_id"),
            ("team_custom_values", "updated_by_id")} <= columns
    team, target, users, ids = await build(db, owner)
    field = await db.get(TeamCustomField, ids["door_access"])
    field.created_by_id = field.updated_by_id = users["unit_in"].id
    value = await db.scalar(select(TeamCustomValue).where(TeamCustomValue.field_id == ids["door_access"]))
    value.updated_by_id = users["unit_in"].id
    await db.commit()
    await _clear_team_references(db, users["unit_in"].id)
    await db.commit()
    db.expire_all()
    assert (await db.get(TeamCustomField, ids["door_access"])).created_by_id is None
    assert (await db.scalar(select(TeamCustomValue.updated_by_id).where(TeamCustomValue.field_id == ids["door_access"]))) is None


# ========== IMPORT ==========

def csv_bytes(*lines):
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


async def mapped(client, team, user, data, columns, **mapping):
    up = await client.post(f"/api/teams/{team.id}/imports", headers=auth_headers(user),
                           files={"file": ("roster.csv", data, "text/csv")}, data={"kind": "members"})
    assert up.status_code == 201, up.text
    batch = up.json()
    saved = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/mapping", user,
                       {"version": batch["version"], "columns": columns, **mapping})
    assert saved.status_code == 200, saved.text
    return saved.json()


async def rows_of(client, team, user, batch_id):
    return (await call(client, "GET", f"/{team.id}/imports/{batch_id}/rows", user)).json()["rows"]


async def test_import_targets_and_preview_by_viewer(client, db, owner):
    team, target, users, ids = await build(db, owner)
    archived = _field(team, "old_badge", "Old badge", "text", "staff", archived_at=NOW, order=9)
    db.add(archived)
    await db.commit()
    data = csv_bytes("First,Last,Shirt size,Door access,Old badge", "Ada,Example,Medium,Door 1,X1")
    for viewer in ("unit_in", "unit_out", "member", "teammate", "support"):
        up = await client.post(f"/api/teams/{team.id}/imports", headers=auth_headers(users[viewer]),
                               files={"file": ("r.csv", data, "text/csv")}, data={"kind": "members"})
        assert up.status_code in (403, 404), viewer
    for viewer in ("team_admin", "roster_mgr"):
        up = await client.post(f"/api/teams/{team.id}/imports", headers=auth_headers(users[viewer]),
                               files={"file": ("r.csv", data, "text/csv")}, data={"kind": "members"})
        detail = up.json()
        targets = {t["key"]: t for t in detail["targets"]}
        assert {"custom:door_access", "custom:iar_account", "custom:shirt_size"} <= set(targets)
        assert "custom:old_badge" not in targets  # never into an archived field
        assert targets["custom:shirt_size"]["group"] == "team_fields"
        assert targets["custom:shirt_size"]["choices"] == [{"value": "m", "label": "Medium"}, {"value": "l", "label": SHIRT_LABEL}]
        suggested = detail["suggested_mapping"]["columns"]
        assert suggested["Shirt size"] == "custom:shirt_size" and suggested["Door access"] == "custom:door_access"
        assert "Old badge" not in suggested
        refused = await call(client, "PUT", f"/{team.id}/imports/{detail['id']}/mapping", users[viewer],
                             {"version": detail["version"], "columns": {"Old badge": "custom:old_badge"}})
        assert refused.status_code == 422


async def test_import_create_update_fill_blanks_and_reverse(client, db, owner):
    team, target, users, ids = await build(db, owner)
    hand = await _record(db, team, first_name="Bea", last_name="Example", callsign="KB1BEAX")
    hand_id = hand.id
    db.add(TeamCustomValue(membership_id=hand_id, field_id=ids["door_access"], value="Door 2", updated_at=NOW))
    await db.commit()
    columns = {"First": "first_name", "Last": "last_name", "Call": "callsign", "Shirt": "custom:shirt_size",
               "Door": "custom:door_access", "IaR": "custom:iar_account", "Key": "key"}
    data = csv_bytes("Key,First,Last,Call,Shirt,Door,IaR",
                     "k1,Cal,Example,KB1CALX,Large,Door 3,Y",
                     "k2,Bea,Example,KB1BEAX,m,Door 7,",
                     "k3,Dee,Example,KB1DEEX,huge,,no")
    batch = await mapped(client, team, owner, data, columns)
    rows = {r["key_value"]: r for r in await rows_of(client, team, owner, batch["id"])}
    assert rows["k1"]["outcome"] == "create"
    assert rows["k3"]["outcome"] == "error"
    assert rows["k3"]["messages"] == [{"column": "Shirt", "text": "Choose what this value means."}]
    # k2 is Bea: accept the suggestion. fill_blanks: her door differs, not changed; shirt is set.
    accepted = await call(client, "PUT", f"/{team.id}/imports/{batch['id']}/rows/{rows['k2']['id']}", owner,
                          {"version": batch["version"], "decision": "accept", "match_membership_id": hand_id})
    assert accepted.status_code == 200
    items = {i["field"]: i for i in accepted.json()["row"]["items"]}
    assert items["custom:door_access"]["action"] == "change" and not items["custom:door_access"]["applied"]
    assert items["custom:shirt_size"]["action"] == "set" and items["custom:shirt_size"]["applied"]
    assert "custom:iar_account" not in items  # a blank cell is unknown and changes nothing
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    committed = await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", owner, {"version": detail["version"]})
    assert committed.status_code == 200, committed.text
    assert committed.json()["counts"]["created"] == 1 and committed.json()["counts"]["updated"] == 1

    async def values_of(membership_id):
        # Column reads, so always what the API's own session wrote.
        return {k: v for k, v in (await db.execute(select(TeamCustomField.key, TeamCustomValue.value).join(
            TeamCustomField, TeamCustomField.id == TeamCustomValue.field_id).where(
            TeamCustomValue.membership_id == membership_id))).all()}

    created_id = (await rows_of(client, team, owner, batch["id"]))[0]["membership_id"]
    assert await values_of(created_id) == {"shirt_size": "l", "door_access": "Door 3", "iar_account": "yes"}
    assert await values_of(hand_id) == {"door_access": "Door 2", "shirt_size": "m"}

    # A second import with "update" changes Bea's door.
    again = await mapped(client, team, owner, csv_bytes("Key,Door", "k2,Door 7"), {"Door": "custom:door_access", "Key": "key"},
                         update_policy="update")
    detail = (await call(client, "GET", f"/{team.id}/imports/{again['id']}", owner)).json()
    assert (await call(client, "POST", f"/{team.id}/imports/{again['id']}/commit", owner, {"version": detail["version"]})).status_code == 200
    assert (await values_of(hand_id))["door_access"] == "Door 7"

    # Reverse the second: Bea's door goes back. Reverse the first: the new
    # record goes, and Bea's shirt is unknown again (no row).
    for batch_id in (again["id"], batch["id"]):
        detail = (await call(client, "GET", f"/{team.id}/imports/{batch_id}", owner)).json()
        reversed_ = await call(client, "POST", f"/{team.id}/imports/{batch_id}/reverse", owner, {"version": detail["version"]})
        assert reversed_.status_code == 200, reversed_.text
    assert await values_of(hand_id) == {"door_access": "Door 2"}
    assert await db.get(TeamMembership, created_id) is None
    assert await values_of(created_id) == {}

    # The history names fields by label, and never holds a value.
    details = " ".join(d or "" for d in (await db.scalars(select(TeamHistory.details))).all())
    for secret in ("Door 3", "Door 7", "Door 2", DOOR, "Large"):
        assert secret not in details
    assert "Shirt size" in details


async def test_reversal_keeps_a_value_changed_since(client, db, owner):
    team, target, users, ids = await build(db, owner)
    batch = await mapped(client, team, owner, csv_bytes("First,Door", "Gus,Door 1"),
                         {"First": "first_name", "Door": "custom:door_access"})
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    await call(client, "POST", f"/{team.id}/imports/{batch['id']}/commit", owner, {"version": detail["version"]})
    created = (await rows_of(client, team, owner, batch["id"]))[0]["membership_id"]
    edit = await call(client, "PATCH", f"/{team.id}/members/{created}/profile", owner,
                      {"version": 1, "custom_fields": {"door_access": "Door 2"}})
    assert edit.status_code == 200
    detail = (await call(client, "GET", f"/{team.id}/imports/{batch['id']}", owner)).json()
    await call(client, "POST", f"/{team.id}/imports/{batch['id']}/reverse", owner, {"version": detail["version"]})
    row = (await rows_of(client, team, owner, batch["id"]))[0]
    assert row["outcome"] == "kept"
    assert await db.get(TeamMembership, created) is not None


# ========== A TEAM WITH NO FIELDS ==========

async def test_no_fields_changes_nothing(client, db, owner):
    team = await create_team(db, owner, name="County")
    await db.commit()
    own = await db.scalar(select(TeamMembership.id).where(TeamMembership.user_id == owner.id))
    member = await call(client, "GET", f"/{team.id}/members/{own}", owner)
    assert "custom_fields" not in member.json()
    download = await call(client, "GET", f"/{team.id}/me/export.json", owner)
    assert "custom_fields" not in download.json()
    preview = (await call(client, "GET", f"/{team.id}/roster/export/preview?kind=staff", owner)).json()
    assert not any(c["key"].startswith("custom:") for c in preview["available"])
