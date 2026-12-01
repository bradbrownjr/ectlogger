"""
A pasted chat photo is stored as `__CHAT_IMAGE__{json}` and the chat panel draws
it. A log or export has no picture to draw, so ICS-309 rows (the export, its
PDF/CSV and the closing email) and the email's chat log attachment must print
"[Photo]" instead of the payload. Storage and the chat API are untouched.
"""
import csv
import io
import json
from types import SimpleNamespace

import pytest
from datetime import datetime

from app.models import ChatMessage, Net
from app.email.net_logs import _chat_log_attachment
from app.services.ics309_log import build_ics309_rows
from app.services.net_closure import load_net_log
from app.utils import CHAT_IMAGE_PREFIX, chat_message_log_text, redact_contact_info
from tests.conftest import auth_headers

PAYLOAD = {
    "type": "chat_image",
    "id": 7,
    "image_url": "/api/chat-images/22/71601d8958ba4d71ac898ae8be677464.png",
    "thumb_url": "/api/chat-images/22/71601d8958ba4d71ac898ae8be677464_thumb.webp",
    "width": 400,
    "height": 241,
}
MARKER = CHAT_IMAGE_PREFIX + json.dumps(PAYLOAD, separators=(",", ":"))


def _chat(text, callsign="W1AW"):
    return SimpleNamespace(
        user_id=1,
        user=SimpleNamespace(callsign=callsign),
        is_system=False,
        created_at=datetime(2026, 11, 1, 19, 5),
        message=text,
    )


def test_log_text_replaces_only_a_photo():
    assert chat_message_log_text(MARKER) == "[Photo]"
    assert chat_message_log_text("73 de W1AW") == "73 de W1AW"
    assert chat_message_log_text("") == ""
    assert chat_message_log_text(None) is None
    # The marker only counts at the start; a quoted one in a sentence is text.
    assert chat_message_log_text("see " + MARKER) == "see " + MARKER


@pytest.mark.parametrize("redact", [False, True])
def test_ics309_row_for_a_photo_reads_photo(redact):
    rows = build_ics309_rows(
        check_ins=[], chat_messages=[_chat(MARKER), _chat("Roger")], redact=redact
    )
    assert [r["message"] for r in rows] == ["[Photo]", "Roger"]
    assert not any(CHAT_IMAGE_PREFIX in r["message"] for r in rows)


def test_a_photo_is_replaced_before_redaction_can_touch_its_file_name():
    """The phone pattern rewrites digit runs inside the payload's file names,
    which would leave a half-redacted marker in a guest's copy."""
    mangled = CHAT_IMAGE_PREFIX + json.dumps(
        {**PAYLOAD, "image_url": "/api/chat-images/22/abc-5551234567.png"}
    )
    assert redact_contact_info(mangled) != mangled
    rows = build_ics309_rows(check_ins=[], chat_messages=[_chat(mangled)], redact=True)
    assert rows[0]["message"] == "[Photo]"


def test_chat_log_attachment_text_has_no_payload():
    data, _name, _mime = _chat_log_attachment(
        "Test Net", "2026-11-01 20:00",
        [{"timestamp": "19:05", "callsign": "W1AW", "message": "[Photo]"}],
        False, None, [], 0,
    )
    assert "[Photo]" in data and CHAT_IMAGE_PREFIX not in data


async def _net_with_photo(db, owner):
    net = Net(name="Photo Net", owner_id=owner.id, ics309_enabled=True)
    db.add(net)
    await db.commit()
    await db.refresh(net)
    db.add(ChatMessage(net_id=net.id, user_id=owner.id, message=MARKER))
    db.add(ChatMessage(net_id=net.id, user_id=owner.id, message="Roger"))
    await db.commit()
    return net


@pytest.mark.asyncio
async def test_ics309_export_json_and_csv_read_photo(client, db, owner):
    net = await _net_with_photo(db, owner)
    url = f"/api/nets/{net.id}/export/ics309"

    resp = await client.get(url, params={"format": "json"}, headers=auth_headers(owner))
    assert resp.status_code == 200
    messages = [e["message"] for e in resp.json()["entries"]]
    assert "[Photo]" in messages and "Roger" in messages
    assert not any(CHAT_IMAGE_PREFIX in m for m in messages)

    resp = await client.get(url, params={"format": "csv"}, headers=auth_headers(owner))
    assert resp.status_code == 200
    assert "[Photo]" in resp.text and CHAT_IMAGE_PREFIX not in resp.text

    # A guest's copy reads the same.
    resp = await client.get(url, params={"format": "json"})
    if resp.status_code == 200:
        assert not any(CHAT_IMAGE_PREFIX in e["message"] for e in resp.json()["entries"])


@pytest.mark.asyncio
@pytest.mark.parametrize("redact", [False, True])
async def test_closing_email_payload_reads_photo(db, owner, redact):
    net = await _net_with_photo(db, owner)
    await db.refresh(net, ["check_ins", "frequencies"])
    log = await load_net_log(db, net)
    payload = log.payload(None, redact=redact)
    assert "[Photo]" in [r["message"] for r in payload["ics309_rows"]]
    assert "[Photo]" in [m["message"] for m in payload["chat_messages"]]
    assert CHAT_IMAGE_PREFIX not in json.dumps(payload, default=str)


@pytest.mark.asyncio
async def test_stored_message_and_chat_api_keep_the_marker(client, db, owner):
    net = await _net_with_photo(db, owner)
    resp = await client.get(f"/api/chat/nets/{net.id}/messages", headers=auth_headers(owner))
    assert resp.status_code == 200
    assert any(m["message"] == MARKER for m in resp.json())
