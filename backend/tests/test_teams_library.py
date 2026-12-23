"""Teams library (TEAM-ACTIVATION-CALLOUTS.md 5.18): shared references and each
team's own library.

The invariant under test: an item is read only by the audience its
visibility names, and a file's bytes reach nobody who cannot read its item.
Synthetic data only. Uploaded files go to a temporary folder (conftest.py).
"""
import io
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.auth import create_access_token
from app.models import (
    AuditEvent, LibraryReference, TeamGrant, TeamHistory, TeamLibraryFile, TeamLibraryItem, TeamMemberProfile,
    TeamMembership, User, UserRole,
)
from app.teams import access as A
from app.teams import library as L
from app.teams.library_seed import SEED_REFERENCES, seed_library_references
from app.teams.service import create_team

pytestmark = pytest.mark.asyncio
NOW = datetime.now(timezone.utc)
PDF = b"%PDF-1.4\n%synthetic\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


# ========== THE WORLD ==========

def headers(user):
    if user is None:
        return {}
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user.id)})}"}


async def _user(db, key, role=UserRole.USER):
    user = User(email=f"{key}@example.com", callsign=f"N1{key[:4].upper()}", name=key.title(), role=role,
                is_active=True, mfa_enabled=role == UserRole.ADMIN)
    db.add(user)
    await db.flush()
    return user


async def _member(db, team, user, stage="active", grant=None, unit=None, **profile):
    member = TeamMembership(team_id=team.id, user_id=user.id if user else None, stage=stage, stage_changed_at=NOW,
                            created_at=NOW)
    if stage == "historical":
        member.historical_disposition, member.historical_on = "left", NOW.date()
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="account" if user else "own", **profile))
    if grant:
        db.add(TeamGrant(membership_id=member.id, kind=grant, unit_id=unit, granted_at=NOW))
    await db.flush()
    return member


class World:
    pass


async def build(db, discoverable=True):
    w = World()
    w.u = {}
    for key in ("admin", "other_admin", "teammate", "roster", "editor", "interested", "historical", "stranger"):
        w.u[key] = await _user(db, key)
    w.u["site_admin"] = await _user(db, "site_admin", UserRole.ADMIN)
    w.team = await create_team(db, w.u["admin"], name="County Team")
    w.other = await create_team(db, w.u["other_admin"], name="Other Team")
    w.team.discoverable = discoverable
    w.other.discoverable = True
    await db.flush()
    w.m = {}
    w.m["teammate"] = await _member(db, w.team, w.u["teammate"], first_name="Tess")
    w.m["roster"] = await _member(db, w.team, w.u["roster"], grant="roster_manager")
    w.m["editor"] = await _member(db, w.team, w.u["editor"], grant="library_editor")
    w.m["interested"] = await _member(db, w.team, w.u["interested"], stage="interested")
    w.m["historical"] = await _member(db, w.team, w.u["historical"], stage="historical", grant="library_editor")
    w.m["other_member"] = await _member(db, w.other, None, first_name="Otto")
    await db.commit()
    w.T, w.O = w.team.id, w.other.id
    return w


async def add_item(client, w, as_user="admin", team=None, **fields):
    body = {"kind": "link", "title": "Item", "category": "manual", "url": "https://example.com/a", "status": "adopted"}
    body.update(fields)
    r = await client.post(f"/api/teams/{team or w.T}/library", json=body, headers=headers(w.u[as_user]))
    assert r.status_code == 201, r.text
    return r.json()


async def upload(client, w, name="plan.pdf", content=PDF, as_user="admin", team=None, **fields):
    data = {"title": "Plan", "category": "manual", "status": "adopted", **fields}
    return await client.post(f"/api/teams/{team or w.T}/library/files", headers=headers(w.u[as_user]),
                             files={"file": (name, content, "application/octet-stream")},
                             data={"data": json.dumps(data)})


def viewer(w, key):
    return None if key == "signed_out" else w.u[key]


# ========== VISIBILITY ==========

# Which of the four items each viewer reads (public, members, staff, draft).
MATRIX = {
    "signed_out":  {"public"},
    "stranger":    {"public"},
    "interested":  {"public"},
    "historical":  {"public"},
    "other_admin": {"public"},
    "teammate":    {"public", "members"},
    "site_admin":  {"public", "members"},          # support access reads like a teammate
    "roster":      {"public", "members", "staff"},
    "editor":      {"public", "members", "staff", "draft"},
    "admin":       {"public", "members", "staff", "draft"},
}


async def _four_items(client, w):
    ids = {}
    for name, extra in (("public", {"visibility": "public"}), ("members", {"visibility": "members"}),
                        ("staff", {"visibility": "staff"}), ("draft", {"visibility": "public", "status": "draft"})):
        ids[name] = (await add_item(client, w, title=f"{name}-item", **extra))["id"]
    return ids


@pytest.mark.parametrize("who", sorted(MATRIX))
async def test_visibility_matrix(client, db, who):
    w = await build(db)
    ids = await _four_items(client, w)
    r = await client.get(f"/api/teams/{w.T}/library", headers=headers(viewer(w, who)))
    assert r.status_code == 200
    seen = {item["title"].removesuffix("-item") for item in r.json()["items"]}
    assert seen == MATRIX[who]
    # Each item by id agrees with the list: readable ones 200, the rest 404.
    for name, item_id in ids.items():
        one = await client.get(f"/api/teams/{w.T}/library/{item_id}", headers=headers(viewer(w, who)))
        assert one.status_code == (200 if name in MATRIX[who] else 404), (name, one.status_code)


async def test_hidden_team_shows_no_public_item_to_outsiders(client, db):
    w = await build(db, discoverable=False)
    await add_item(client, w, visibility="public")
    for who in ("stranger", "signed_out", "other_admin"):
        r = await client.get(f"/api/teams/{w.T}/library", headers=headers(viewer(w, who)))
        assert r.status_code == 404
    r = await client.get(f"/api/teams/{w.T}/library", headers=headers(w.u["teammate"]))
    assert [i["title"] for i in r.json()["items"]] == ["Item"]


async def test_support_read_is_logged_only_when_admin_mode_was_needed(client, db):
    w = await build(db)
    await add_item(client, w, visibility="public")
    r = await client.get(f"/api/teams/{w.T}/library", headers=headers(w.u["site_admin"]))
    assert r.status_code == 200
    assert await db.scalar(select(AuditEvent.id).where(AuditEvent.action == "team.support_read")) is None
    await add_item(client, w, title="Members only", visibility="members")
    r = await client.get(f"/api/teams/{w.T}/library", headers=headers(w.u["site_admin"]))
    assert {i["title"] for i in r.json()["items"]} == {"Item", "Members only"}
    event = await db.scalar(select(AuditEvent).where(AuditEvent.action == "team.support_read"))
    assert event is not None and json.loads(event.details)["what"] == "library"


async def test_owner_and_deputy_only_for_directory_viewers(client, db):
    w = await build(db)
    item = await add_item(client, w, visibility="public", owner_membership_id=w.m["teammate"].id,
                          deputy_membership_id=w.m["editor"].id)
    assert item["owner"]["name"] == "Teammate"  # a linked record reads its account's name
    public = (await client.get(f"/api/teams/{w.T}/library", headers=headers(w.u["stranger"]))).json()["items"][0]
    assert public["owner"] is None and public["deputy"] is None
    assert "Teammate" not in (await client.get(f"/api/teams/{w.T}/library")).text


# ========== WHO MAY EDIT ==========

async def test_library_editor_gets_no_roster_access(client, db):
    w = await build(db)
    team = await db.get(type(w.team), w.T)
    a = await A.load_team_access(db, team, w.u["editor"])
    assert a.is_library_editor and not a.is_roster_staff
    assert not A.may_see_full_roster(a) and not A.may_create_member_record(a) and not A.may_manage_grants(a)
    assert A.may_edit_library(a)
    target = A.MemberTarget(membership_id=w.m["teammate"].id, stage="active")
    assert not A.may_manage_member(a, target)

    h = headers(w.u["editor"])
    assert (await client.post(f"/api/teams/{w.T}/members", json={"first_name": "Nell"}, headers=h)).status_code == 403
    assert (await client.get(f"/api/teams/{w.T}/grants", headers=h)).status_code == 403
    assert (await client.get(f"/api/teams/{w.T}/applications", headers=h)).status_code == 403
    member = (await client.get(f"/api/teams/{w.T}/members/{w.m['teammate'].id}", headers=h))
    assert "staff_note" not in member.text
    version = (await db.get(TeamMembership, w.m["teammate"].id)).version
    r = await client.patch(f"/api/teams/{w.T}/members/{w.m['teammate'].id}/membership",
                           json={"version": version, "stage": "reserve"}, headers=h)
    assert r.status_code == 403


async def test_a_library_editor_grant_covers_the_whole_team_only(client, db):
    w = await build(db)
    unit = (await client.post(f"/api/teams/{w.T}/units", json={"name": "North"}, headers=headers(w.u["admin"]))).json()
    r = await client.post(f"/api/teams/{w.T}/grants", headers=headers(w.u["admin"]),
                          json={"membership_id": w.m["teammate"].id, "kind": "library_editor", "unit_id": unit["id"]})
    assert r.status_code == 400
    r = await client.post(f"/api/teams/{w.T}/grants", headers=headers(w.u["admin"]),
                          json={"membership_id": w.m["teammate"].id, "kind": "library_editor"})
    assert r.status_code == 201


@pytest.mark.parametrize("who", ["teammate", "roster", "site_admin", "other_admin", "stranger", "historical"])
async def test_editing_refused(client, db, who):
    w = await build(db)
    item = await add_item(client, w, visibility="members")
    h = headers(w.u[who])
    body = {"kind": "link", "title": "X", "category": "manual", "url": "https://example.com"}
    assert (await client.post(f"/api/teams/{w.T}/library", json=body, headers=h)).status_code in (403, 404)
    r = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", json={"version": item["version"], "title": "Y"},
                           headers=h)
    assert r.status_code in (403, 404)
    assert (await upload(client, w, as_user=who)).status_code in (403, 404)
    r = await client.request("DELETE", f"/api/teams/{w.T}/library/{item['id']}", json={"version": item["version"]},
                             headers=h)
    assert r.status_code in (403, 404)
    assert (await db.get(TeamLibraryItem, item["id"])) is not None


async def test_archived_team_library_cannot_be_edited(client, db):
    w = await build(db)
    item = await add_item(client, w)
    team = await db.get(type(w.team), w.T)
    team.archived_at = NOW
    await db.commit()
    for who in ("admin", "editor"):
        r = await client.patch(f"/api/teams/{w.T}/library/{item['id']}",
                               json={"version": item["version"], "title": "Y"}, headers=headers(w.u[who]))
        assert r.status_code == 403


async def test_archived_team_keeps_its_drafts_readable_to_its_admins(client, db):
    # Archiving makes the library read-only; the team's administrators and
    # library editors still read its drafts, and teammates still do not.
    w = await build(db)
    draft = await add_item(client, w, status="draft", visibility="members")
    team = await db.get(type(w.team), w.T)
    team.archived_at = NOW
    await db.commit()
    for who, expected in (("admin", 200), ("editor", 200), ("teammate", 404), ("roster", 404)):
        r = await client.get(f"/api/teams/{w.T}/library/{draft['id']}", headers=headers(w.u[who]))
        assert r.status_code == expected, (who, r.status_code)


async def test_library_editor_edits_and_history_is_recorded(client, db):
    w = await build(db)
    # A draft item: once adopted, a new text waits beside it (test_teams_library_versions.py).
    item = await add_item(client, w, as_user="editor", kind="page", url=None, body="v1", status="draft")
    r = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["editor"]),
                           json={"version": item["version"], "body": "v2", "title": "Net script"})
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["body"] == "v2" and len(detail["page_versions"]) == 2
    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.team_id == w.T)
                                .order_by(TeamHistory.id))).all()
    assert actions[-2:] == ["library.item_added", "library.item_changed"]
    changed = await db.scalar(select(TeamHistory).where(TeamHistory.action == "library.item_changed"))
    assert json.loads(changed.details) == {"item_id": item["id"], "title": "Net script", "fields": ["body", "title"]}

    # Earlier versions: editors only.
    old_id = detail["page_versions"][-1]["id"]
    r = await client.get(f"/api/teams/{w.T}/library/{item['id']}/versions/{old_id}", headers=headers(w.u["editor"]))
    assert r.json()["body"] == "v1"
    r = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["editor"]),
                           json={"version": detail["version"], "status": "adopted"})
    assert r.status_code == 200, r.text
    member_view = await client.get(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["teammate"]))
    assert member_view.json()["page_versions"] is None
    r = await client.get(f"/api/teams/{w.T}/library/{item['id']}/versions/{old_id}", headers=headers(w.u["teammate"]))
    assert r.status_code == 403


async def test_stale_version_is_refused(client, db):
    w = await build(db)
    item = await add_item(client, w)
    first = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["admin"]),
                               json={"version": item["version"], "title": "First"})
    assert first.status_code == 200
    stale = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["admin"]),
                               json={"version": item["version"], "title": "Second"})
    assert stale.status_code == 409
    r = await client.request("DELETE", f"/api/teams/{w.T}/library/{item['id']}", json={"version": item["version"]},
                             headers=headers(w.u["admin"]))
    assert r.status_code == 409


# ========== VALIDATION ==========

@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,hi", "ftp://example.com/x", "http://",
                                 "file:///etc/passwd", "https://exa mple.com", "//example.com"])
async def test_link_addresses_must_be_http(client, db, url):
    w = await build(db)
    body = {"kind": "link", "title": "X", "category": "manual", "url": url}
    assert (await client.post(f"/api/teams/{w.T}/library", json=body, headers=headers(w.u["admin"]))).status_code == 422
    ref = {"title": "X", "organization": "Y", "url": url, "category": "form"}
    r = await client.post("/api/teams/library/references", json=ref, headers=headers(w.u["site_admin"]))
    assert r.status_code == 422


async def test_kind_fields_and_team_scoped_links(client, db):
    w = await build(db)
    h = headers(w.u["admin"])
    r = await client.post(f"/api/teams/{w.T}/library", headers=h,
                          json={"kind": "page", "title": "X", "category": "manual", "url": "https://example.com"})
    assert r.status_code == 422  # a page needs a body and has no address
    r = await client.post(f"/api/teams/{w.T}/library", headers=h,
                          json={"kind": "file", "title": "X", "category": "manual"})
    assert r.status_code == 422  # files come through the upload form
    for field, value in (("owner_membership_id", w.m["other_member"].id), ("deputy_membership_id", 99999)):
        r = await client.post(f"/api/teams/{w.T}/library", headers=h, json={
            "kind": "link", "title": "X", "category": "manual", "url": "https://example.com", field: value})
        assert r.status_code == 400
    other_item = await add_item(client, w, as_user="other_admin", team=w.O)
    r = await client.post(f"/api/teams/{w.T}/library", headers=h, json={
        "kind": "link", "title": "X", "category": "manual", "url": "https://example.com",
        "superseded_by_id": other_item["id"]})
    assert r.status_code == 400
    link = await add_item(client, w)
    r = await client.patch(f"/api/teams/{w.T}/library/{link['id']}", headers=h,
                           json={"version": link["version"], "body": "text"})
    assert r.status_code == 400


async def test_reference_pinned_once_and_only_while_current(client, db):
    w = await build(db)
    ref = (await client.post("/api/teams/library/references", headers=headers(w.u["site_admin"]), json={
        "title": "ARES Plan", "organization": "ARRL", "url": "https://example.com/plan", "category": "plan_and_doctrine",
    })).json()
    pin = await add_item(client, w, kind="reference", url=None, reference_id=ref["id"], title="Plan",
                         description="We use pages 4 to 9")
    assert pin["reference"]["title"] == "ARES Plan" and pin["description"] == "We use pages 4 to 9"
    r = await client.post(f"/api/teams/{w.T}/library", headers=headers(w.u["admin"]), json={
        "kind": "reference", "title": "Again", "category": "reference", "reference_id": ref["id"]})
    assert r.status_code == 409
    # Another team may pin the same reference.
    await add_item(client, w, as_user="other_admin", team=w.O, kind="reference", url=None, reference_id=ref["id"])
    await client.post(f"/api/teams/library/references/{ref['id']}/retire", json={"version": ref["version"]},
                      headers=headers(w.u["site_admin"]))
    r = await client.post(f"/api/teams/{w.O}/library", headers=headers(w.u["other_admin"]), json={
        "kind": "reference", "title": "Late", "category": "reference", "reference_id": ref["id"]})
    assert r.status_code == 400  # retired
    third = await create_team(db, w.u["stranger"], name="Third")
    await db.commit()
    r = await client.post(f"/api/teams/{third.id}/library", headers=headers(w.u["stranger"]), json={
        "kind": "reference", "title": "Late", "category": "reference", "reference_id": ref["id"]})
    assert r.status_code == 400  # retired
    # A team that pinned it earlier still shows it, marked retired.
    items = (await client.get(f"/api/teams/{w.T}/library", headers=headers(w.u["teammate"]))).json()["items"]
    assert items[0]["reference"]["retired"] is True


# ========== FILES ==========

def _xlsx():
    import openpyxl
    buffer = io.BytesIO()
    openpyxl.Workbook().save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("name,content", [
    ("plan.pdf", PDF), ("map.png", PNG), ("photo.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 16),
    ("roster.xlsx", None), ("notes.txt", b"Net at 7 PM\n"), ("list.csv", b"a,b\n1,2\n"), ("readme.md", b"# Plan\n"),
])
async def test_allowed_uploads(client, db, name, content):
    w = await build(db)
    r = await upload(client, w, name=name, content=_xlsx() if content is None else content)
    assert r.status_code == 201, r.text
    assert r.json()["file"]["file_name"] == name
    assert "stored_name" not in r.text


@pytest.mark.parametrize("name,content", [
    ("page.html", b"<html><body>hi</body></html>"),
    ("image.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"),
    ("renamed.png", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),  # an SVG renamed .png
    ("renamed.pdf", b"<!DOCTYPE html><html></html>"),                    # a web page renamed .pdf
    ("renamed.txt", b"  <!doctype html><script>alert(1)</script>"),       # a web page renamed .txt
    ("renamed.md", b"<svg onload=alert(1)>"),
    ("fake.docx", PDF),                                                    # not a ZIP package
    ("fake.xlsx", None),                                                   # a ZIP, but not a workbook
    ("binary.txt", b"abc\x00def"),
    ("program.exe", b"MZ\x90\x00"),
    ("noextension", PDF),
])
async def test_refused_uploads(client, db, name, content):
    import zipfile
    w = await build(db)
    if content is None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as package:
            package.writestr("hello.txt", "hi")
        content = buffer.getvalue()
    r = await upload(client, w, name=name, content=content)
    assert r.status_code == 415
    assert r.json()["detail"] == "Upload a PDF, office document, text file or image."
    assert await db.scalar(select(TeamLibraryItem.id)) is None
    assert not [p for p in L.LIBRARY_DIR.rglob("*") if p.is_file()]


async def test_size_limit(client, db, monkeypatch):
    w = await build(db)
    monkeypatch.setattr(L, "MAX_FILE_BYTES", 16)
    assert (await upload(client, w, content=PDF + b"x" * 16)).status_code == 413
    assert (await upload(client, w, content=b"")).status_code == 400


async def test_download_headers(client, db):
    w = await build(db)
    item = (await upload(client, w, name="Plan d’été v2.pdf", visibility="members")).json()
    r = await client.get(f"/api/teams/{w.T}/library/{item['id']}/files/{item['file']['id']}",
                         headers=headers(w.u["teammate"]))
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "private, no-store"
    disposition = r.headers["content-disposition"]
    assert disposition == "attachment; filename=\"Plan d__t_ v2.pdf\"; filename*=UTF-8''Plan%20d%E2%80%99%C3%A9t%C3%A9%20v2.pdf"
    # A quote or backslash never ends the quoted fallback name early.
    assert L.content_disposition('a"b\\c.pdf') == "attachment; filename=\"a_b_c.pdf\"; filename*=UTF-8''a%22b%5Cc.pdf"
    # A text upload is still an attachment with its stored type.
    text = (await upload(client, w, name="notes.txt", content=b"hello", visibility="members")).json()
    r = await client.get(f"/api/teams/{w.T}/library/{text['id']}/files/{text['file']['id']}",
                         headers=headers(w.u["teammate"]))
    assert r.headers["content-type"].startswith("text/plain") and r.headers["content-disposition"].startswith("attachment")


async def test_download_follows_the_item_rule(client, db):
    w = await build(db)
    item = (await upload(client, w, visibility="staff")).json()
    url = f"/api/teams/{w.T}/library/{item['id']}/files/{item['file']['id']}"
    for who in ("teammate", "site_admin", "stranger", "other_admin"):
        r = await client.get(url, headers=headers(w.u[who]))
        assert r.status_code == 404 and r.content != PDF
    assert (await client.get(url)).status_code == 404
    assert (await client.get(url, headers=headers(w.u["roster"]))).status_code == 200


async def test_a_file_is_reachable_only_through_its_own_team_and_item(client, db):
    w = await build(db)
    mine = (await upload(client, w, visibility="public")).json()
    theirs = (await upload(client, w, as_user="other_admin", team=w.O, visibility="public")).json()
    # Team B's file through team A's id, and through another item's id.
    for team_id, item_id, file_id in ((w.T, theirs["id"], theirs["file"]["id"]),
                                      (w.T, mine["id"], theirs["file"]["id"]),
                                      (w.O, theirs["id"], mine["file"]["id"])):
        for who in ("admin", "other_admin"):
            r = await client.get(f"/api/teams/{team_id}/library/{item_id}/files/{file_id}", headers=headers(w.u[who]))
            assert r.status_code == 404
    # Stored names are random and the folder is not served.
    stored = await db.scalar(select(TeamLibraryFile.stored_name).where(TeamLibraryFile.id == mine["file"]["id"]))
    assert len(stored) == 36 and stored not in json.dumps(mine)
    for path in (f"/api/team-library/{w.T}/{stored}", f"/api/data/team_library/{w.T}/{stored}"):
        assert (await client.get(path)).status_code == 404


async def test_replacing_a_file_keeps_history(client, db):
    w = await build(db)
    item = (await upload(client, w, visibility="members", status="draft")).json()
    r = await client.post(f"/api/teams/{w.T}/library/{item['id']}/file", headers=headers(w.u["editor"]),
                          files={"file": ("plan-v2.pdf", PDF + b"v2", "application/pdf")},
                          data={"version": str(item["version"])})
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["file"]["file_name"] == "plan-v2.pdf"
    assert [f["is_current"] for f in detail["files"]] == [True, False]
    # The history names who uploaded each file; the item's own file summary does not.
    assert all(f["uploaded_by"] for f in detail["files"])
    assert detail["file"].get("uploaded_by") is None
    r = await client.patch(f"/api/teams/{w.T}/library/{item['id']}", headers=headers(w.u["editor"]),
                           json={"version": detail["version"], "status": "adopted"})
    assert r.status_code == 200, r.text
    old = detail["files"][1]["id"]
    old_url = f"/api/teams/{w.T}/library/{item['id']}/files/{old}"
    assert (await client.get(old_url, headers=headers(w.u["editor"]))).content == PDF
    assert (await client.get(old_url, headers=headers(w.u["teammate"]))).status_code == 403
    current = f"/api/teams/{w.T}/library/{item['id']}/files/{detail['file']['id']}"
    assert (await client.get(current, headers=headers(w.u["teammate"]))).content == PDF + b"v2"
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "library.file_replaced")) is not None
    # A stale version is refused and writes no file.
    before = sorted(p.name for p in L.LIBRARY_DIR.rglob("*") if p.is_file())
    r = await client.post(f"/api/teams/{w.T}/library/{item['id']}/file", headers=headers(w.u["editor"]),
                          files={"file": ("plan-v3.pdf", PDF, "application/pdf")}, data={"version": str(item["version"])})
    assert r.status_code == 409
    assert sorted(p.name for p in L.LIBRARY_DIR.rglob("*") if p.is_file()) == before


async def test_delete_removes_files_after_commit(client, db):
    w = await build(db)
    item = (await upload(client, w)).json()
    await client.post(f"/api/teams/{w.T}/library/{item['id']}/file", headers=headers(w.u["admin"]),
                      files={"file": ("v2.pdf", PDF, "application/pdf")}, data={"version": str(item["version"])})
    files = [p for p in L.LIBRARY_DIR.rglob("*") if p.is_file()]
    assert len(files) == 2
    version = (await db.get(TeamLibraryItem, item["id"])).version
    r = await client.request("DELETE", f"/api/teams/{w.T}/library/{item['id']}", json={"version": version},
                             headers=headers(w.u["admin"]))
    assert r.status_code == 204
    assert not [p for p in L.LIBRARY_DIR.rglob("*") if p.is_file()]
    db.expire_all()
    assert await db.scalar(select(TeamLibraryFile.id)) is None
    assert await db.scalar(select(TeamHistory.id).where(TeamHistory.action == "library.item_removed")) is not None


async def test_a_failed_delete_leaves_the_files(client, db):
    from sqlalchemy.ext.asyncio import AsyncSession
    w = await build(db)
    item = (await upload(client, w)).json()
    files = [p for p in L.LIBRARY_DIR.rglob("*") if p.is_file()]

    async def fail(self):
        raise RuntimeError("commit failed")
    with pytest.MonkeyPatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr(AsyncSession, "commit", fail)
        await client.request("DELETE", f"/api/teams/{w.T}/library/{item['id']}", json={"version": item["version"]},
                             headers=headers(w.u["admin"]))
    assert all(p.is_file() for p in files)
    db.expire_all()
    assert await db.get(TeamLibraryItem, item["id"]) is not None


async def test_a_failed_upload_leaves_no_file(client, db):
    from sqlalchemy.ext.asyncio import AsyncSession
    w = await build(db)

    async def fail(self):
        raise RuntimeError("commit failed")
    with pytest.MonkeyPatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr(AsyncSession, "commit", fail)
        await upload(client, w)
    assert not [p for p in L.LIBRARY_DIR.rglob("*") if p.is_file()]


# ========== SHARED REFERENCES ==========

REF = {"title": "ICS forms", "organization": "FEMA", "url": "https://example.com/forms", "category": "form",
       "applies_to": ["ics", "us"]}


async def test_shared_reference_writes_need_a_site_admin(client, db):
    w = await build(db)
    for who in ("admin", "editor", "stranger"):
        r = await client.post("/api/teams/library/references", json=REF, headers=headers(w.u[who]))
        assert r.status_code == 403
    assert (await client.post("/api/teams/library/references", json=REF)).status_code == 401
    r = await client.post("/api/teams/library/references", json=REF, headers=headers(w.u["site_admin"]))
    assert r.status_code == 201
    ref = r.json()
    r = await client.patch(f"/api/teams/library/references/{ref['id']}", headers=headers(w.u["site_admin"]),
                           json={"version": ref["version"], "title": "ICS forms catalog", "applies_to": ["ics"]})
    assert r.status_code == 200 and r.json()["applies_to"] == ["ics"]
    stale = await client.patch(f"/api/teams/library/references/{ref['id']}", headers=headers(w.u["site_admin"]),
                               json={"version": ref["version"], "title": "Again"})
    assert stale.status_code == 409
    r = await client.post(f"/api/teams/library/references/{ref['id']}/retire", headers=headers(w.u["site_admin"]),
                          json={"version": ref["version"] + 1})
    assert r.status_code == 200 and r.json()["retired"] is True

    events = (await db.execute(select(AuditEvent.action, AuditEvent.details).order_by(AuditEvent.id))).all()
    library = [(a, json.loads(d) if d else None) for a, d in events if a.startswith("library.")]
    assert library == [("library.reference_added", None),
                       ("library.reference_changed", {"fields": ["applies_to", "title"]}),
                       ("library.reference_retired", None)]
    # Retired: gone from the list, and no longer editable.
    assert (await client.get("/api/teams/library/references")).json() == []
    r = await client.patch(f"/api/teams/library/references/{ref['id']}", headers=headers(w.u["site_admin"]),
                           json={"version": ref["version"] + 2, "title": "Back"})
    assert r.status_code == 404


@pytest.mark.real_admin_mode
async def test_shared_reference_writes_need_admin_mode_open(client, db):
    w = await build(db)
    r = await client.post("/api/teams/library/references", json=REF, headers=headers(w.u["site_admin"]))
    assert r.status_code == 403


async def test_shared_references_are_public_and_filtered(client, db):
    w = await build(db)
    h = headers(w.u["site_admin"])
    await client.post("/api/teams/library/references", json=REF, headers=h)
    await client.post("/api/teams/library/references", headers=h, json={
        "title": "Task Book", "organization": "ARRL", "url": "https://example.com/tb", "category": "task_book",
        "applies_to": ["ares"], "description": "Sign-offs for each level"})
    everyone = (await client.get("/api/teams/library/references")).json()
    assert [r["title"] for r in everyone] == ["Task Book", "ICS forms"]  # category order, then title
    assert [r["title"] for r in (await client.get("/api/teams/library/references?applies_to=ares")).json()] == ["Task Book"]
    assert [r["title"] for r in (await client.get("/api/teams/library/references?category=form")).json()] == ["ICS forms"]
    assert [r["title"] for r in (await client.get("/api/teams/library/references?q=SIGN-OFFS")).json()] == ["Task Book"]
    assert "created_by" not in json.dumps(everyone)


# ========== SEED ==========

async def test_seed_is_idempotent_and_never_overwrites(db):
    assert await seed_library_references(db) == len(SEED_REFERENCES)
    assert await seed_library_references(db) == 0
    rows = (await db.scalars(select(LibraryReference))).all()
    assert len(rows) == len(SEED_REFERENCES)

    edited = next(r for r in rows if r.seed_key == "arrl-ares-plan-2025")
    edited_id = edited.id
    edited.title = "Edited by an admin"
    retired = next(r for r in rows if r.seed_key == "fema-ics-forms")
    retired.retired_at = NOW
    await db.commit()
    assert await seed_library_references(db) == 0
    db.expire_all()
    assert (await db.get(LibraryReference, edited_id)).title == "Edited by an admin"
    assert await db.scalar(select(LibraryReference.retired_at).where(LibraryReference.seed_key == "fema-ics-forms"))
    assert len((await db.scalars(select(LibraryReference))).all()) == len(SEED_REFERENCES)


async def test_seed_entries_are_valid_and_state_no_guesses():
    from app.schemas import LibraryReferenceCreate
    keys = [entry["seed_key"] for entry in SEED_REFERENCES]
    assert len(keys) == len(set(keys))
    for entry in SEED_REFERENCES:
        LibraryReferenceCreate(**{k: v for k, v in entry.items() if k != "seed_key"})
        # Each was read on the checked date; none is seeded broken or replaced.
        assert entry["last_reviewed_on"] is not None
        assert entry["status"] == "current"
        assert entry["url"].startswith("https://") or entry["url"].startswith("http://")
