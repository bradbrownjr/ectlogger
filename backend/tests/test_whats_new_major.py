"""A major release heads the What's New email; an ordinary one reads as before."""
import pytest

from app.email import digest

pytestmark = pytest.mark.asyncio
ENTRY = {"version": "2026.12.31", "date": "2026-12-31",
         "sections": [{"title": "New Features", "type": "feature", "items": [{"text": "Teams: Rosters"}]}]}


@pytest.mark.parametrize("entries, heading", [
    ([ENTRY], None),
    ([{**ENTRY, "version": "2026.12.31b"}, {**ENTRY, "major": "ECTLogger Version 2"}], "ECTLogger Version 2"),
])
async def test_heading_and_subject(monkeypatch, entries, heading):
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)
    monkeypatch.setattr(digest, "send_email", fake_send)
    await digest.send_whats_new_email("a@example.com", "token", "December 31, 2026", entries)
    heading = heading or f"What's New in {digest.settings.app_name}"
    assert sent[0]["subject"] == f"✨ {heading} — December 31, 2026"
    assert f"<h1>✨ {heading}</h1>" in sent[0]["html_content"]
