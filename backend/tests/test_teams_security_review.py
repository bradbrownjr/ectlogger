"""What one teammate must not learn from another activity, a place the team
keeps from its members, or the server's log (security review, 2026-12-23)."""
import logging
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.config import settings
from app.models import TeamLocation
from app.teams import tag_digest
from app.teams.members import now
from tests.test_teams_custom_fields import NOW, build, call
from tests.test_teams_tag_boards import change, opened, request, start

pytestmark = pytest.mark.asyncio


async def test_sign_in_sheet_lists_last_time_only_for_who_may_see_it(client, db, owner):
    team, target, users, _ = await build(db, owner)
    path, flood = await opened(client, team, owner, kind="activation", name="Flood")
    await start(client, path, owner, target.id)
    member = users["teammate"]
    await request(client, "GET", path, member)
    # Closed, it is a record of who was where, and this teammate had no part in it.
    await request(client, "POST", path + "/close", owner, {"acknowledged_membership_ids": [target.id]})
    await request(client, "GET", path, member, status=403)
    _, mine = await opened(client, team, member, name="Mine")

    options = f"/{team.id}/tag-boards/sheet-options?board_id={mine['id']}&name=Flood"
    answer = await request(client, "GET", options, member)
    assert answer["last_ids"] == [] and answer["last_date"] is None
    # The same question from someone who may see it.
    answer = await request(client, "GET", options, owner)
    assert answer["last_ids"] == [target.id] and answer["last_date"]


async def test_member_cannot_name_a_place_the_team_does_not_staff(client, db, owner):
    team, _, users, _ = await build(db, owner)
    member = users["teammate"]
    hidden = TeamLocation(team_id=team.id, name="Hidden Shelter", location_type="shelter", created_at=NOW,
                          is_supported=False)
    staffed = TeamLocation(team_id=team.id, name="Staffed Shelter", location_type="shelter", created_at=NOW,
                           is_supported=True)
    db.add_all([hidden, staffed])
    await db.commit()
    path, board = await opened(client, team, owner)
    me = (await request(client, "GET", path + "/header", member))["my_membership_id"]

    def body(place_id, **more):
        return dict(kind="in", channel="self", membership_id=me, place={"location_id": place_id}, **more)

    refused = await call(client, "POST", path + "/tags", member, body(hidden.id))
    unknown = await call(client, "POST", path + "/tags", member, body(999_999))
    assert refused.status_code == unknown.status_code == 422 and refused.json() == unknown.json()
    meeting = {"name": "M", "kind": "meeting", "place": {"location_id": hidden.id}, "seen_open_ids": [board["id"]]}
    assert (await call(client, "POST", f"/{team.id}/tag-boards", member, meeting)).status_code == 422

    row = await start(client, path, member, me, channel="self", place={"location_id": staffed.id})
    assert row["place"] == "Staffed Shelter"
    # Staff may send somebody there.
    moved = await change(client, path, owner, row, "moved", place={"location_id": hidden.id})
    assert moved["place"] == "Hidden Shelter"


async def test_overdue_email_is_never_sent_every_minute(client, db, owner):
    team, target, _, _ = await build(db, owner)
    path, _ = await opened(client, team, owner, check_minutes=1)
    await start(client, path, owner, target.id)
    sent, begin = AsyncMock(), now() + timedelta(minutes=2)
    with patch.object(tag_digest, "deliver", sent), patch.object(settings, "email_enabled", True):
        for minute in range(tag_digest.MIN_REPEAT_MINUTES):
            await tag_digest.send_overdue_digests(db, begin + timedelta(minutes=minute))
        assert sent.await_count == 1
        await tag_digest.send_overdue_digests(db, begin + timedelta(minutes=tag_digest.MIN_REPEAT_MINUTES))
        assert sent.await_count == 2


@pytest.mark.parametrize("path", ["/api/ws/teams/tag-boards/1", "/ws/nets/7"])
async def test_socket_log_line_keeps_no_token(caplog, path):
    import app.main  # noqa: F401  (adds the filter)

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        logging.getLogger("uvicorn.error").info(
            '%s - "WebSocket %s" [accepted]', "peer", path + "?token=made-up-token&x=1")
    assert "made-up-token" not in caplog.text
    assert f'peer - "WebSocket {path}?token=hidden&x=1" [accepted]' in caplog.text
