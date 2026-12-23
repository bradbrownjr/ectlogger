"""High-sensitivity roster fields are encrypted at rest (TEAM-MANAGEMENT-NOTES
baseline; app/encrypted_types.py): a copy of the database file holds no
street address or staff note in plain text, while every read through the
app returns them as before."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.models import TeamMemberProfile, TeamMembership
from app.teams.service import create_team
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio

ADDRESS = "12 Main Street, Waterboro"
NOTE = "Prefers evening calls; see the EC first"


async def test_address_and_staff_note_are_not_stored_in_plain_text(client, db, owner):
    team = await create_team(db, owner, name="County")
    # Somebody else's record: staff can't write or read a note on their own (security finding A2).
    now = datetime.now(timezone.utc)
    member = TeamMembership(team_id=team.id, stage="active", stage_changed_at=now, created_at=now)
    db.add(member)
    await db.flush()
    db.add(TeamMemberProfile(membership_id=member.id, email_mode="own", first_name="Dana"))
    await db.commit()
    headers = auth_headers(owner)
    base = f"/api/teams/{team.id}/members/{member.id}"
    saved = await client.patch(f"{base}/profile", headers=headers, json={"version": 1, "address": ADDRESS})
    assert saved.status_code == 200, saved.text
    noted = await client.patch(f"{base}/staff-note", headers=headers,
                               json={"version": member.version, "staff_note": NOTE})
    assert noted.status_code == 200, noted.text

    raw = (await db.execute(text(
        "SELECT address, staff_note FROM team_member_profiles WHERE membership_id = :id"), {"id": member.id})).one()
    for stored, plain in zip(raw, (ADDRESS, NOTE)):
        assert stored.startswith("enc1:")
        assert plain not in stored and "Waterboro" not in stored

    # The API, and the ORM under it, read them back unchanged.
    detail = (await client.get(base, headers=headers)).json()
    assert detail["address"] == ADDRESS and detail["staff_note"] == NOTE
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id)
                              .execution_options(populate_existing=True))
    assert (profile.address, profile.staff_note) == (ADDRESS, NOTE)


async def test_null_stays_null_and_an_unprefixed_value_reads_as_it_is(db, owner):
    team = await create_team(db, owner, name="County")
    await db.commit()
    member = await db.scalar(select(TeamMembership).where(TeamMembership.team_id == team.id))
    await db.execute(text("UPDATE team_member_profiles SET address = NULL, staff_note = 'typed before encryption' "
                          "WHERE membership_id = :id"), {"id": member.id})
    await db.commit()
    raw = (await db.execute(text("SELECT address FROM team_member_profiles WHERE membership_id = :id"),
                            {"id": member.id})).scalar()
    assert raw is None
    profile = await db.scalar(select(TeamMemberProfile).where(TeamMemberProfile.membership_id == member.id)
                              .execution_options(populate_existing=True))
    assert profile.address is None and profile.staff_note == "typed before encryption"


def test_the_type_is_generic_and_each_purpose_has_its_own_key():
    from app.encrypted_types import EncryptedText
    a, b = EncryptedText("ectlogger-test-a-v1"), EncryptedText("ectlogger-test-b-v1")
    stored = a.process_bind_param("hello", None)
    assert stored.startswith("enc1:") and "hello" not in stored
    assert a.process_result_value(stored, None) == "hello"
    assert b.process_result_value(stored, None) is None  # another purpose's key cannot read it
    assert a.process_bind_param(None, None) is None and a.process_result_value(None, None) is None
