"""Training certificates (TEAM-MANAGEMENT-NOTES.md 5.9: "Training evidence
uploads ... need private storage, authorized downloads, size/type limits, and
a deletion policy"; Brad's decisions of 2026-12-15).

One file per training record: a PDF, or a JPG or PNG photo. The checks and
storage are the team library's (app/teams/library.py). Downloaded by exactly
who reads the record (the member, staff over the record, support with the
read logged); attached by staff and by the member on their own record;
replaced and removed by staff, or by the member while the record is still
reported. The file goes with its record, stays when the member leaves, and
goes with the rest of their training only when staff tick the box while
removing a former member's contact details.

Synthetic data only: example.com addresses, invented callsigns, and
certificate files made here.
"""
import itertools
import json
from datetime import date

import pytest
from sqlalchemy import select

from app.models import (
    AuditEvent, TeamHistory, TeamMembership, TeamMemberProfile, TeamTrainingLevelRecord, TeamTrainingRecord,
)
from app.teams import access as A
from app.teams import library as L
from app.teams.policy import REGISTER
from tests.test_teams_custom_fields import NOW, call
from tests.test_teams_training import CERT, version_of, world

pytestmark = pytest.mark.asyncio

# Made here: the smallest files whose first bytes pass the library's checks.
PDF = b"%PDF-1.4\n% synthetic certificate for KC1MEMB\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
SECRET_NAME = "kc1memb-is100-certificate.pdf"


def _path(team, membership_id, record_id=None):
    base = f"/{team.id}/members/{membership_id}/training"
    return base if record_id is None else f"{base}/{record_id}/certificate"


async def upload(client, db, team, target, record_id, user, name=SECRET_NAME, data=PDF, kind="application/pdf"):
    return await call(client, "POST", _path(team, target.id, record_id), user,
                      files={"file": (name, data, kind)}, data={"version": str(await version_of(db, target.id))})


async def remove(client, db, team, target, record_id, user):
    return await call(client, "DELETE", _path(team, target.id, record_id), user,
                      {"version": await version_of(db, target.id)})


async def fresh(db, record_id):
    return await db.scalar(select(TeamTrainingRecord).where(TeamTrainingRecord.id == record_id)
                           .execution_options(populate_existing=True))


def stored_files():
    return sorted(p for p in L.CERTIFICATE_DIR.rglob("*") if p.is_file())


async def attached(client, db, owner, team, target, record_id):
    """The target's record with a certificate the team administrator attached."""
    response = await upload(client, db, team, target, record_id, owner)
    assert response.status_code == 200, response.text
    return response


# ========== WHO ATTACHES ==========
# viewer: allowed to attach to the target's reported record, or refused.
ATTACH = {
    "team_admin": True, "roster_mgr": True, "unit_in": True, "member": True,
    "unit_out": False, "teammate": False, "support": False, "section_lead": False, "applicant": False,
    "former": False, "stranger": False, "guest": False,
}


@pytest.mark.parametrize("viewer", sorted(ATTACH))
async def test_who_may_attach(client, db, owner, viewer):
    team, target, users, record_id, _ = await world(db, owner)
    before = await version_of(db, target.id)
    response = await upload(client, db, team, target, record_id, users.get(viewer))
    record = await fresh(db, record_id)
    if not ATTACH[viewer]:
        assert response.status_code in (401, 403, 404), response.text
        assert record.certificate_stored_name is None and stored_files() == []
        assert await version_of(db, target.id) == before
        return
    assert response.status_code == 200, response.text
    body = response.json()["record"]
    assert body["certificate"]["file_name"] == SECRET_NAME and body["certificate"]["size"] == len(PDF)
    assert body["certificate"]["content_type"] == "application/pdf"
    # Attaching never checks a record, and the stored name never leaves the server.
    assert body["status"] == "reported" and record.status == "reported"
    assert record.certificate_stored_name not in response.text
    files = stored_files()
    assert len(files) == 1 and files[0].read_bytes() == PDF
    # Stored privately, beside nothing else: never under the library's folder.
    assert files[0].parent.parent == L.CERTIFICATE_DIR and not list(L.LIBRARY_DIR.rglob("*.pdf"))


async def test_member_attaches_to_own_checked_record_but_never_replaces_or_removes_it(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    checked = await call(client, "POST", f"{_path(team, target.id)}/{record_id}/check", owner,
                         {"version": await version_of(db, target.id)})
    assert checked.status_code == 200
    member = users["member"]
    assert (await upload(client, db, team, target, record_id, member)).status_code == 200
    first = stored_files()
    # Checked: replacing or removing it is staff's.
    assert (await upload(client, db, team, target, record_id, member, data=PNG, name="new.png")).status_code == 403
    assert (await remove(client, db, team, target, record_id, member)).status_code == 403
    assert stored_files() == first and (await fresh(db, record_id)).status == "checked"
    # Staff replace it on a checked record; the record stays checked.
    replaced = await upload(client, db, team, target, record_id, users["unit_in"], data=PNG, name="scan.png", kind="image/png")
    assert replaced.status_code == 200 and replaced.json()["record"]["status"] == "checked"


async def test_member_replaces_and_removes_own_reported_certificate(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    member = users["member"]
    await upload(client, db, team, target, record_id, member)
    old = stored_files()
    replaced = await upload(client, db, team, target, record_id, member, name="photo.jpg", data=JPG, kind="image/jpeg")
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["record"]["certificate"]["file_name"] == "photo.jpg"
    new = stored_files()
    # The replaced file is gone from disk; only the new one is left.
    assert len(new) == 1 and new != old and not old[0].exists() and new[0].read_bytes() == JPG
    removed = await remove(client, db, team, target, record_id, member)
    assert removed.status_code == 200 and removed.json()["record"]["certificate"] is None
    assert stored_files() == []
    record = await fresh(db, record_id)
    assert record.certificate_stored_name is None and record.certificate_file_name is None
    # Nothing to remove now.
    assert (await remove(client, db, team, target, record_id, member)).status_code == 404


async def test_stale_version_writes_nothing(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    stale = await version_of(db, target.id)
    await attached(client, db, owner, team, target, record_id)
    first = stored_files()
    response = await call(client, "POST", _path(team, target.id, record_id), owner,
                          files={"file": ("c.png", PNG, "image/png")}, data={"version": str(stale)})
    assert response.status_code == 409 and stored_files() == first
    assert (await call(client, "DELETE", _path(team, target.id, record_id), owner,
                       {"version": stale})).status_code == 409
    assert stored_files() == first


# ========== WHO DOWNLOADS ==========
# viewer: True reads the bytes; otherwise the status refused.
DOWNLOAD = {
    "team_admin": True, "roster_mgr": True, "unit_in": True, "member": True, "support": True,
    "unit_out": 403, "teammate": 403, "section_lead": 404, "applicant": 404, "former": 404,
    "stranger": 404, "guest": 404,
}


@pytest.mark.parametrize("viewer", sorted(DOWNLOAD))
async def test_download_matrix_and_headers(client, db, owner, viewer):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    response = await call(client, "GET", _path(team, target.id, record_id), users.get(viewer))
    expected = DOWNLOAD[viewer]
    if expected is not True:
        assert response.status_code == expected
        assert PDF not in response.content and SECRET_NAME not in response.text
        return
    assert response.status_code == 200, response.text
    assert response.content == PDF
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"].startswith("attachment;")
    assert SECRET_NAME in response.headers["content-disposition"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    events = (await db.scalars(select(AuditEvent.details).where(AuditEvent.action == "team.support_read"))).all()
    assert any("training certificate" in (e or "") for e in events) is (viewer == "support")


async def test_section_leadership_never_downloads_with_any_share_setting(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    access = await A.load_team_access(db, team, users["section_lead"])
    keys = [k for k in REGISTER if k.startswith("section_share.")]
    for values in itertools.product((True, False), repeat=len(keys)):
        for consent in (True, False):
            t = A.MemberTarget(membership_id=target.id, stage="active", is_leader=True,
                               share_with_team=consent, share_with_section=consent)
            assert A.RESTRICTED not in A.member_read_groups(access, t, dict(zip(keys, values)))
            assert not A.may_download_training_certificate(access, t)
    response = await call(client, "GET", _path(team, target.id, record_id), users["section_lead"])
    assert response.status_code == 404 and PDF not in response.content
    share = await call(client, "GET", f"/{team.id}/section-share", users["section_lead"])
    assert share.status_code == 200 and SECRET_NAME not in share.text


async def test_record_of_another_member_and_record_without_certificate(client, db, owner):
    team, target, users, record_id, former = await world(db, owner)
    # The former member's path with the target's record: not found.
    elsewhere = await call(client, "GET", _path(team, former.id, record_id), owner)
    assert elsewhere.status_code == 404
    none = await call(client, "GET", _path(team, target.id, record_id), owner)
    assert none.status_code == 404


# ========== TYPE AND SIZE (the library's checker) ==========

@pytest.mark.parametrize("name,data,status", [
    ("certificate.gif", b"GIF89a" + b"\x00" * 10, 415),         # not a certificate type
    ("certificate.txt", b"Completed IS-100", 415),              # a library type, not a certificate type
    ("certificate.docx", b"PK\x03\x04", 415),                   # a library type, not a certificate type
    ("certificate.pdf", PNG, 415),                              # content does not match the extension
    ("certificate.png", PDF, 415),
    ("certificate.jpg", b"<html><script>", 415),
    ("certificate", PDF, 415),                                  # no extension
    ("certificate.pdf", b"", 400),
])
async def test_refused_files(client, db, owner, name, data, status):
    team, target, users, record_id, _ = await world(db, owner)
    response = await upload(client, db, team, target, record_id, owner, name=name, data=data)
    assert response.status_code == status, response.text
    assert stored_files() == [] and (await fresh(db, record_id)).certificate_stored_name is None


async def test_oversize_file_is_refused(client, db, owner, monkeypatch):
    monkeypatch.setattr(L, "MAX_FILE_BYTES", 64)
    team, target, users, record_id, _ = await world(db, owner)
    response = await upload(client, db, team, target, record_id, owner, data=PDF + b"0" * 64)
    assert response.status_code == 413 and stored_files() == []


@pytest.mark.parametrize("name,data,kind", [("a.pdf", PDF, "application/pdf"), ("a.png", PNG, "image/png"),
                                            ("a.jpg", JPG, "image/jpeg"), ("a.jpeg", JPG, "image/jpeg")])
async def test_accepted_types_take_the_type_from_the_extension(client, db, owner, name, data, kind):
    team, target, users, record_id, _ = await world(db, owner)
    # The browser's own type is ignored.
    response = await upload(client, db, team, target, record_id, owner, name=name, data=data, kind="text/html")
    assert response.status_code == 200, response.text
    assert response.json()["record"]["certificate"]["content_type"] == kind


# ========== ADDING A RECORD WITH ITS CERTIFICATE ==========

async def test_add_with_certificate_is_one_request(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    path = f"{_path(team, target.id)}/with-certificate"
    member = users["member"]
    body = {"version": await version_of(db, target.id), "course_key": "is-700", "certificate_number": "IS700-1"}
    added = await call(client, "POST", path, member, files={"file": ("is700.png", PNG, "image/png")},
                       data={"data": json.dumps(body)})
    assert added.status_code == 201, added.text
    record = added.json()["record"]
    assert record["status"] == "reported" and record["certificate"]["file_name"] == "is700.png"
    assert len(stored_files()) == 1
    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.action.like("membership.training_%")))).all()
    assert sorted(actions) == ["membership.training_added", "membership.training_certificate_added"]


async def test_add_with_a_refused_file_adds_no_record(client, db, owner):
    team, target, users, _, _ = await world(db, owner)
    before = await version_of(db, target.id)
    body = {"version": before, "course_key": "is-700"}
    refused = await call(client, "POST", f"{_path(team, target.id)}/with-certificate", owner,
                         files={"file": ("is700.exe", b"MZ", "application/octet-stream")}, data={"data": json.dumps(body)})
    assert refused.status_code == 415
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.course_key == "is-700")) is None
    assert stored_files() == [] and await version_of(db, target.id) == before
    # Bad fields: 422, nothing written either.
    bad = await call(client, "POST", f"{_path(team, target.id)}/with-certificate", owner,
                     files={"file": ("a.pdf", PDF, "application/pdf")}, data={"data": "{\"version\": 1}"})
    assert bad.status_code == 422 and stored_files() == []
    # And someone who may not add a record writes no file.
    teammate = await call(client, "POST", f"{_path(team, target.id)}/with-certificate", users["teammate"],
                          files={"file": ("a.pdf", PDF, "application/pdf")}, data={"data": json.dumps(body)})
    assert teammate.status_code == 403 and stored_files() == []


# ========== DELETION POLICY ==========

async def test_removing_the_record_deletes_its_file(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    assert len(stored_files()) == 1
    removed = await call(client, "DELETE", f"{_path(team, target.id)}/{record_id}", users["member"],
                         {"version": await version_of(db, target.id)})
    assert removed.status_code == 200
    assert stored_files() == []


async def _make_former(db, target):
    member = await db.get(TeamMembership, target.id)
    member.stage, member.historical_disposition, member.historical_on = "historical", "left", date(2024, 1, 1)
    member.version += 1
    await db.commit()


async def test_leaving_and_the_retention_job_keep_the_certificate(client, db, owner):
    from app.teams.retention import apply_retention
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    await _make_former(db, target)
    # The daily job clears contact details after the default 730 days; it never touches training.
    result = await apply_retention(db)
    assert result.get(team.id, {}).get("contacts_cleared", 0) >= 1  # the target and the world's other former member
    record = await fresh(db, record_id)
    assert record is not None and record.certificate_stored_name is not None and len(stored_files()) == 1
    # The former member still downloads their own certificate.
    mine = await call(client, "GET", _path(team, target.id, record_id), users["member"])
    assert mine.status_code == 200 and mine.content == PDF


async def test_remove_contact_details_keeps_training_unless_ticked(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    db.add(TeamTrainingLevelRecord(membership_id=target.id, level="Basic", signed_on=date(2026, 3, 4),
                                   outcome="recommended", created_at=NOW, version=1))
    await db.commit()
    await _make_former(db, target)
    path = f"/{team.id}/members/{target.id}/clear-contact"
    # Off by default.
    cleared = await call(client, "POST", path, owner, {"version": await version_of(db, target.id)})
    assert cleared.status_code == 200, cleared.text
    assert await fresh(db, record_id) is not None and len(stored_files()) == 1
    # Ticked: the records, the level sign-off and the file go, even with nothing left to clear.
    deleted = await call(client, "POST", path, owner, {"version": await version_of(db, target.id), "delete_training": True})
    assert deleted.status_code == 200, deleted.text
    assert await db.scalar(select(TeamTrainingRecord.id).where(TeamTrainingRecord.membership_id == target.id)) is None
    assert await db.scalar(select(TeamTrainingLevelRecord.id).where(TeamTrainingLevelRecord.membership_id == target.id)) is None
    assert stored_files() == []
    row = await db.scalar(select(TeamHistory).where(TeamHistory.action == "member.training_deleted"))
    assert json.loads(row.details) == {"records": 1, "levels": 1, "certificates": 1}
    # A current member's training is never deleted this way: the route is for former members only.
    assert (await db.get(TeamMembership, target.id)).stage == "historical"


async def test_remove_contact_details_with_training_is_refused_for_a_current_member(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    response = await call(client, "POST", f"/{team.id}/members/{target.id}/clear-contact", owner,
                          {"version": await version_of(db, target.id), "delete_training": True})
    assert response.status_code == 400
    assert await fresh(db, record_id) is not None and len(stored_files()) == 1


async def test_account_deletion_keeps_the_record_and_its_certificate(client, db, owner):
    """Deleting an account keeps its memberships as records with no account
    (app/teams/accounts.py), so their training records, and the files, stay.
    Only the uploader's account id is cleared."""
    from app.teams.accounts import _team_user_columns, unlink_deleted_account
    assert ("team_training_records", "certificate_uploaded_by_id") in {(t.name, c.name) for t, c in _team_user_columns()}
    team, target, users, record_id, _ = await world(db, owner)
    await upload(client, db, team, target, record_id, users["member"])
    await unlink_deleted_account(db, users["member"], owner)
    await db.commit()
    record = await fresh(db, record_id)
    assert record.certificate_stored_name is not None and record.certificate_uploaded_by_id is None
    assert len(stored_files()) == 1
    # Staff still read it on the record that stays.
    response = await call(client, "GET", _path(team, target.id, record_id), owner)
    assert response.status_code == 200 and response.content == PDF


# ========== HISTORY AND THE OWN DOWNLOAD ==========

async def test_history_names_the_course_never_the_file(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await upload(client, db, team, target, record_id, owner)
    await upload(client, db, team, target, record_id, owner, name="kc1memb-second-scan.png", data=PNG)
    await remove(client, db, team, target, record_id, owner)
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action.like("membership.training_certificate_%")))).all()
    assert sorted(r.action for r in rows) == ["membership.training_certificate_added",
                                              "membership.training_certificate_removed",
                                              "membership.training_certificate_replaced"]
    for row in rows:
        assert "kc1memb" not in row.details and ".pdf" not in row.details and ".png" not in row.details
        assert "IS-100" in row.details
    history = await call(client, "GET", f"/{team.id}/history", owner)
    assert history.status_code == 200 and "kc1memb" not in history.text


async def test_own_download_lists_certificates_without_bytes(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    plain = await call(client, "GET", f"/{team.id}/me/export.json", users["member"])
    assert plain.status_code == 200 and "training_certificates" not in plain.json()
    await upload(client, db, team, target, record_id, users["member"])
    response = await call(client, "GET", f"/{team.id}/me/export.json", users["member"])
    certificates = response.json()["training_certificates"]
    assert len(certificates) == 1
    assert certificates[0]["file_name"] == SECRET_NAME and certificates[0]["size"] == len(PDF)
    assert certificates[0]["course"].startswith("IS-100") and certificates[0]["uploaded_at"]
    assert "synthetic certificate" not in response.text
    record = await fresh(db, record_id)
    assert record.certificate_stored_name not in response.text
    # The certificate number is still the record's own field, untouched.
    assert response.json()["training_records"][0]["certificate_number"] == CERT


async def test_member_page_lists_the_certificate_only_to_readers(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    mine = await call(client, "GET", _path(team, target.id), users["member"])
    assert mine.json()["records"][0]["certificate"]["file_name"] == SECRET_NAME
    # The profile row carries nothing of it.
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == target.id))
    assert profile is not None
    for viewer in ("teammate", "unit_out", "section_lead", "stranger"):
        response = await call(client, "GET", _path(team, target.id), users[viewer])
        assert response.status_code in (403, 404) and SECRET_NAME not in response.text


# ========== DELETING A FORMER MEMBER'S TRAINING, CONTACT DETAILS OR NOT ==========

async def _actions(client, team, membership_id, user):
    response = await call(client, "GET", f"/{team.id}/members/{membership_id}", user)
    assert response.status_code == 200, response.text
    return response.json()["actions"]


async def test_delete_training_is_offered_with_contact_details_present(client, db, owner):
    team, target, users, record_id, former = await world(db, owner)
    # A current member's training is never offered for deletion.
    assert "delete_training" not in await _actions(client, team, target.id, owner)
    # A former member with no training: nothing new on the record.
    assert "delete_training" not in await _actions(client, team, former.id, owner)
    await attached(client, db, owner, team, target, record_id)
    await _make_former(db, target)
    assert (await _actions(client, team, target.id, owner))["delete_training"] is True
    # Not for someone who may not manage the record.
    assert "delete_training" not in await _actions(client, team, target.id, users["unit_out"])


async def test_delete_training_after_contact_details_are_already_cleared(client, db, owner):
    team, target, users, record_id, _ = await world(db, owner)
    await attached(client, db, owner, team, target, record_id)
    await _make_former(db, target)
    path = f"/{team.id}/members/{target.id}/clear-contact"
    assert (await call(client, "POST", path, owner, {"version": await version_of(db, target.id)})).status_code == 200
    # Nothing left to clear; the training is still there and still offered.
    assert (await _actions(client, team, target.id, owner))["delete_training"] is True
    # Someone outside the record's units may not delete it.
    refused = await call(client, "POST", path, users["unit_out"],
                         {"version": await version_of(db, target.id), "delete_training": True})
    assert refused.status_code in (403, 404) and len(stored_files()) == 1
    deleted = await call(client, "POST", path, owner, {"version": await version_of(db, target.id), "delete_training": True})
    assert deleted.status_code == 200, deleted.text
    assert "delete_training" not in deleted.json()["actions"]
    assert await fresh(db, record_id) is None and stored_files() == []
    rows = (await db.scalars(select(TeamHistory).where(TeamHistory.action == "member.training_deleted"))).all()
    assert [json.loads(r.details) for r in rows] == [{"records": 1, "levels": 0, "certificates": 1}]
    # Once gone, it is no longer offered.
    assert "delete_training" not in await _actions(client, team, target.id, owner)
