"""Changelog RSS feed: one item per change, stable across suffix bumps and rewording."""
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest

from app.routers import feeds
from app.services.changelog_items import (
    CHANGELOG_PAGE_URL, changelog_day_url, item_key, iter_items, split_item,
)

REPO = Path(__file__).resolve().parents[2]


def entry(version, day, *items, section="New Features", kind="feature"):
    return {"version": version, "date": day,
            "sections": [{"title": section, "type": kind, "items": [{"text": t} for t in items]}]}


PUBLIC_MODE = "Privacy: Public mode — Hide contact details while you share your screen."
REFUSED = "Email: Refused addresses — ECTLogger stops sending to an address that refuses mail."


def test_item_splits_into_label_and_sentence():
    assert split_item(PUBLIC_MODE) == ("Privacy: Public mode", "Hide contact details while you share your screen.")


def test_older_item_without_a_label_keeps_its_text():
    short = "Net View: NCS can now change their own status."
    assert split_item(short) == (short, short)
    long = "Scheduled nets that are never opened now auto-archive 24 hours after their start time, " \
           "so the dashboard stays tidy."
    title, body = split_item(long)
    assert title.endswith("…") and len(title) <= 91 and body == long


def test_day_link_matches_the_changelog_heading_anchor():
    assert changelog_day_url(date(2026, 12, 8)) == CHANGELOG_PAGE_URL + "#december-8-2026"


def test_suffix_bump_adds_only_the_new_item():
    before = list(iter_items([entry("2026.12.08", "2026-12-08", PUBLIC_MODE)]))
    after = list(iter_items([entry("2026.12.08c", "2026-12-08", PUBLIC_MODE, REFUSED)]))
    assert {i.key for i in after} - {i.key for i in before} == {"2026-12-08:Email: Refused addresses"}


def test_rewording_the_sentence_keeps_the_item():
    reworded = "Privacy: Public mode — Hide email addresses and phone numbers on every page."
    assert item_key(date(2026, 12, 8), PUBLIC_MODE) == item_key(date(2026, 12, 8), reworded)


@pytest.mark.asyncio
async def test_feed_lists_each_change(client, monkeypatch, tmp_path):
    path = tmp_path / "changelog.json"
    path.write_text(json.dumps({"version": "2026.12.08c", "entries": [
        entry("2026.12.08c", "2026-12-08", PUBLIC_MODE, REFUSED),
        entry("2026.12.01", "2026-12-01", "Reports: Fixed footer — Page numbers print again.",
              section="Bug Fixes", kind="bugfix"),
    ]}), encoding="utf-8")
    monkeypatch.setattr(feeds, "CHANGELOG_PATH", path)

    r = await client.get("/feed/changelog.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/rss+xml")
    channel = ET.fromstring(r.text).find("channel")
    assert channel.findtext("link") == CHANGELOG_PAGE_URL
    items = channel.findall("item")
    assert [i.findtext("title") for i in items] == [
        "Privacy: Public mode", "Email: Refused addresses", "Reports: Fixed footer"]
    first = items[0]
    assert first.findtext("description") == "Hide contact details while you share your screen."
    assert first.findtext("link") == CHANGELOG_PAGE_URL + "#december-8-2026"
    assert first.findtext("guid") == "changelog-2026-12-08:Privacy: Public mode"
    assert first.findtext("category") == "New Features"
    assert items[2].findtext("category") == "Bug Fixes"
    assert items[2].findtext("pubDate") == "Tue, 01 Dec 2026 00:00:00 +0000"


def test_every_feed_day_has_a_heading_on_the_changelog_page():
    """The feed links each item to its day's heading; a day with no heading links nowhere."""
    data = json.loads((REPO / "frontend/src/changelog.json").read_text(encoding="utf-8"))
    page = (REPO / "docs/CHANGELOG.md").read_text(encoding="utf-8")
    headings = set(re.findall(r"^# ([A-Z][a-z]+ \d{1,2}, \d{4})$", page, re.M))
    missing = []
    for e in data["entries"][:feeds.CHANGELOG_ENTRY_LIMIT]:
        d = date.fromisoformat(e["date"])
        if f"{d.strftime('%B')} {d.day}, {d.year}" not in headings:
            missing.append(e["date"])
    assert not missing, f"changelog.json days with no '# Month D, YYYY' heading in docs/CHANGELOG.md: {missing}"


# ---------- An item split into themes ----------
THEMED = {"text": "Teams: A home for your team — Your team can now have its own page.",
          "themes": [{"title": "People", "points": ["Keep a roster", "Track training"]},
                     {"title": "Reports", "points": ["Fill in Form 2"]}]}


def test_themes_follow_the_sentence_and_leave_the_identity_alone():
    release = entry("2026.12.31", "2026-12-31", PUBLIC_MODE)
    plain = next(iter_items([release]))
    release["sections"][0]["items"] = [THEMED, {"text": PUBLIC_MODE}]
    themed, unchanged = iter_items([release])
    assert themed.body == ("Your team can now have its own page.\nPeople: Keep a roster; Track training.\n"
                           "Reports: Fill in Form 2.")
    assert themed.key == "2026-12-31:Teams: A home for your team"
    assert unchanged == plain


async def test_email_lists_an_items_themes(monkeypatch):
    from app.email import digest
    sent = []

    async def send(**mail):
        sent.append(mail["html_content"])

    monkeypatch.setattr(digest, "send_email", send)
    release = entry("2026.12.31", "2026-12-31", PUBLIC_MODE)
    await digest.send_whats_new_email("a@example.com", "token", "December 31, 2026", [release])
    release["sections"][0]["items"].append(THEMED)
    await digest.send_whats_new_email("a@example.com", "token", "December 31, 2026", [release])
    before, after = sent
    assert "<li>Track training</li>" in after and "<li>Fill in Form 2</li>" in after
    # An item without themes is drawn as it was.
    row = f'<li style="margin-bottom: 8px;">{PUBLIC_MODE}</li>'
    assert row in before and row in after
