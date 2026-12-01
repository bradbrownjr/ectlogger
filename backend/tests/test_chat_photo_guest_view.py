"""
A guest's copy of a chat photo.

Guests get chat text through redact_contact_info, which masks phone-like digit
runs. A photo is stored as `__CHAT_IMAGE__{json}`, and its random hex file
names sometimes hold such a run, so redacting the text broke the photo for
guests. utils.guest_chat_text rebuilds a photo from its linked ChatImage row
instead. The text is never trusted: a message that only looks like a photo
(no linked row) is redacted like any other text, or a made-up URL could carry
a phone number past redaction.
"""
import json
from unittest.mock import AsyncMock, patch

import pytest

from app.models import ChatImage
from app.utils import CHAT_IMAGE_PREFIX
from tests.conftest import auth_headers

# 32 hex characters with a phone-like run (2075551234) inside, the shape that
# broke on beta.
PHONE_TOKEN = "ab2075551234cdefabcdefabcdefabcd"


def _marker(image_id, image_url, thumb_url, width=400, height=300):
    return CHAT_IMAGE_PREFIX + json.dumps(
        {
            "type": "chat_image",
            "id": image_id,
            "image_url": image_url,
            "thumb_url": thumb_url,
            "width": width,
            "height": height,
        },
        separators=(",", ":"),
    )


async def _net(client, owner):
    resp = await client.post("/api/nets/", json={"name": "Photo Net"}, headers=auth_headers(owner))
    return resp.json()["id"]


async def _uploaded_image(db, net_id, user, token=PHONE_TOKEN):
    """A ChatImage row as the upload endpoint leaves it (not yet sent)."""
    row = ChatImage(
        net_id=net_id,
        user_id=user.id,
        image_path=f"{net_id}/{token}.png",
        thumb_path=f"{net_id}/{token}_thumb.webp",
        mime_type="image/png",
        width=400,
        height=300,
        size_bytes=1234,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


def _genuine_marker(net_id, row):
    return _marker(
        row.id,
        f"/api/chat-images/{net_id}/{PHONE_TOKEN}.png",
        f"/api/chat-images/{net_id}/{PHONE_TOKEN}_thumb.webp",
    )


async def _send(client, net_id, user, message, **extra):
    """Send a chat message, returning (response json, guest broadcast copy)."""
    with patch("app.main.manager.broadcast", new_callable=AsyncMock) as mock_broadcast:
        resp = await client.post(
            f"/api/chat/nets/{net_id}/messages",
            json={"message": message, **extra},
            headers=auth_headers(user),
        )
        assert resp.status_code == 201, resp.text
        guest_copy = mock_broadcast.call_args.kwargs["guest_message"]["data"]
        signed_in_copy = mock_broadcast.call_args[0][0]["data"]
    return resp.json(), guest_copy, signed_in_copy


async def _list(client, net_id, user=None):
    headers = auth_headers(user) if user else {}
    resp = await client.get(f"/api/chat/nets/{net_id}/messages", headers=headers)
    assert resp.status_code == 200
    return {m["id"]: m for m in resp.json()}


@pytest.mark.asyncio
async def test_sent_photo_reaches_guest_intact(client, db, owner):
    net_id = await _net(client, owner)
    row = await _uploaded_image(db, net_id, owner)
    marker = _genuine_marker(net_id, row)

    sent, guest_copy, signed_in_copy = await _send(client, net_id, owner, marker)

    # Live broadcast: both copies carry the photo unchanged.
    assert guest_copy["message"] == marker
    assert signed_in_copy["message"] == marker
    assert PHONE_TOKEN in guest_copy["message"]

    # REST list, guest and signed in.
    assert (await _list(client, net_id))[sent["id"]]["message"] == marker
    assert (await _list(client, net_id, owner))[sent["id"]]["message"] == marker


@pytest.mark.asyncio
async def test_reply_preview_of_photo_reaches_guest_intact(client, db, owner):
    net_id = await _net(client, owner)
    row = await _uploaded_image(db, net_id, owner)
    marker = _genuine_marker(net_id, row)
    photo, _, _ = await _send(client, net_id, owner, marker)

    reply, guest_copy, signed_in_copy = await _send(
        client, net_id, owner, "nice shot", reply_to_message_id=photo["id"]
    )

    # The preview is truncated the same way for both, so compare to the
    # signed-in preview rather than the raw marker.
    expected = signed_in_copy["reply_to"]["message"]
    assert expected.startswith(CHAT_IMAGE_PREFIX)
    assert guest_copy["reply_to"]["message"] == expected
    assert "[redacted]" not in guest_copy["reply_to"]["message"]

    guest_list = await _list(client, net_id)
    assert guest_list[reply["id"]]["reply_to"]["message"] == expected


@pytest.mark.asyncio
async def test_guest_photo_comes_from_row_not_text(client, db, owner):
    """A marker naming the sender's own upload is linked to it, but whatever
    URLs the text claims, the guest copy is rebuilt from the row."""
    net_id = await _net(client, owner)
    row = await _uploaded_image(db, net_id, owner, token="0" * 32)
    crafted = _marker(row.id, "/api/chat-images/x/call-207-555-1234.png", "/t/207-555-1234.webp")

    sent, guest_copy, _ = await _send(client, net_id, owner, crafted)

    rebuilt = _marker(
        row.id,
        f"/api/chat-images/{net_id}/{'0' * 32}.png",
        f"/api/chat-images/{net_id}/{'0' * 32}_thumb.webp",
    )
    assert guest_copy["message"] == rebuilt
    assert "555" not in guest_copy["message"]
    assert (await _list(client, net_id))[sent["id"]]["message"] == rebuilt


@pytest.mark.asyncio
async def test_forged_marker_without_row_is_redacted(client, db, owner):
    net_id = await _net(client, owner)
    forged = _marker(999999, f"/api/chat-images/{net_id}/2075551234aaaa.png", "/x/2075551234_thumb.webp")

    sent, guest_copy, signed_in_copy = await _send(client, net_id, owner, forged)

    assert "2075551234" not in guest_copy["message"]
    assert "[redacted]" in guest_copy["message"]
    assert signed_in_copy["message"] == forged

    guest_list = await _list(client, net_id)
    assert "2075551234" not in guest_list[sent["id"]]["message"]
    assert (await _list(client, net_id, owner))[sent["id"]]["message"] == forged

    # Quoted in a reply, the forged marker stays redacted too.
    reply, guest_reply, _ = await _send(
        client, net_id, owner, "re", reply_to_message_id=sent["id"]
    )
    assert "2075551234" not in guest_reply["reply_to"]["message"]
    assert "2075551234" not in (await _list(client, net_id))[reply["id"]]["reply_to"]["message"]


@pytest.mark.asyncio
async def test_marker_naming_someone_elses_image_is_redacted(client, db, owner, other):
    """The marker's id points at a real row, but one `other` didn't upload, so
    send_message doesn't link it and the text is redacted for guests."""
    net_id = await _net(client, owner)
    row = await _uploaded_image(db, net_id, owner)
    forged = _marker(row.id, "/api/chat-images/2075551234.png", "/api/chat-images/2075551234_thumb.webp")

    sent, guest_copy, _ = await _send(client, net_id, other, forged)

    assert "2075551234" not in guest_copy["message"]
    assert "2075551234" not in (await _list(client, net_id))[sent["id"]]["message"]


@pytest.mark.asyncio
async def test_plain_text_still_redacted_for_guests_only(client, db, owner):
    net_id = await _net(client, owner)
    sent, guest_copy, signed_in_copy = await _send(client, net_id, owner, "call me at 207-555-1234")

    assert guest_copy["message"] == "call me at [redacted]"
    assert signed_in_copy["message"] == "call me at 207-555-1234"
    assert (await _list(client, net_id))[sent["id"]]["message"] == "call me at [redacted]"
    assert (await _list(client, net_id, owner))[sent["id"]]["message"] == "call me at 207-555-1234"


@pytest.mark.asyncio
async def test_photo_message_cannot_be_edited(client, db, owner):
    """The chat panel hides Edit on a photo; the server refuses a hand-made
    edit too, so the stored text never drifts from the image row."""
    net_id = await _net(client, owner)
    row = await _uploaded_image(db, net_id, owner)
    sent, _, _ = await _send(client, net_id, owner, _genuine_marker(net_id, row))

    resp = await client.put(
        f"/api/chat/nets/{net_id}/messages/{sent['id']}",
        json={"message": "call me at 207-555-1234"},
        headers=auth_headers(owner),
    )
    assert resp.status_code == 400
    assert (await _list(client, net_id, owner))[sent["id"]]["message"] == sent["message"]


@pytest.mark.asyncio
async def test_plain_message_can_still_be_edited(client, db, owner):
    net_id = await _net(client, owner)
    sent, _, _ = await _send(client, net_id, owner, "first wording")

    with patch("app.main.manager.broadcast", new_callable=AsyncMock):
        resp = await client.put(
            f"/api/chat/nets/{net_id}/messages/{sent['id']}",
            json={"message": "second wording"},
            headers=auth_headers(owner),
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["message"] == "second wording"
