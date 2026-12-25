"""
One record per changelog item, shared by everything that publishes the
changelog outside the app (the RSS feed, and later the Facebook Page post).

changelog.json groups items by release day. A release can grow after users
have seen it: more items are added and the version gets a suffix
(2026.12.08 -> 2026.12.08c), and shipped wording may be rewritten the same day
(copilot-instructions "Write to the theme, not the pieces"). So an item is
identified by its day and its label, never by the version or by its full text:
a suffix bump then adds only the items that are new, and a reworded sentence
keeps its identity.
"""
import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Iterator

# The public changelog page (docs/CHANGELOG.md). It belongs to the project's
# documentation site, so a self-hosted instance links to it too.
CHANGELOG_PAGE_URL = "https://ectlogger.us/docs/CHANGELOG/"

# Items written before the "Category: Label — sentence" format (June 2026 and
# earlier) have no label; their title is the start of the text.
LABEL_SEPARATOR = " — "
LEGACY_TITLE_LENGTH = 90


@dataclass(frozen=True)
class ChangelogItem:
    day: date
    version: str
    section: str  # the section title: New Features, Improvements, ...
    title: str  # "Category: Label"
    body: str  # the sentence after the label
    text: str  # the item as written
    key: str  # stable identity: day plus label
    link: str  # the day on the public changelog page


def changelog_day_url(day: date) -> str:
    """Link to a release day's heading on the changelog page.

    docs/CHANGELOG.md heads each day "# December 8, 2026", and the site's
    Markdown renderer (kramdown) turns that into the id "december-8-2026".
    """
    return f"{CHANGELOG_PAGE_URL}#{day.strftime('%B').lower()}-{day.day}-{day.year}"


def split_item(text: str) -> tuple[str, str]:
    """Return (title, body) for one item's text."""
    label, sep, sentence = text.partition(LABEL_SEPARATOR)
    if sep:
        return label.strip(), sentence.strip()
    if len(text) <= LEGACY_TITLE_LENGTH:
        return text.strip(), text.strip()
    return text[:LEGACY_TITLE_LENGTH].rstrip() + "…", text.strip()


def themes_text(raw: dict) -> str:
    """An item's themes as plain text, a line for each, for a reader with no layout."""
    return "\n".join(f'{theme["title"]}: {"; ".join(theme["points"])}.' for theme in raw.get("themes") or [])


def item_key(day: date, text: str) -> str:
    """Stable identity for an item: its day and label.

    An item with no label (older format) is keyed by a hash of its text.
    """
    label, sep, _ = text.partition(LABEL_SEPARATOR)
    if sep:
        return f"{day.isoformat()}:{label.strip()}"
    return f"{day.isoformat()}:{hashlib.sha1(text.encode('utf-8')).hexdigest()[:12]}"


def iter_items(entries: Iterable[dict]) -> Iterator[ChangelogItem]:
    """Every item of the given changelog entries, in the order written."""
    for entry in entries:
        day = datetime.strptime(entry["date"], "%Y-%m-%d").date()
        link = changelog_day_url(day)
        for section in entry.get("sections", []):
            for raw in section.get("items", []):
                title, body = split_item(raw["text"])
                body = "\n".join(filter(None, (body, themes_text(raw))))
                yield ChangelogItem(
                    day=day,
                    version=entry["version"],
                    section=section["title"],
                    title=title,
                    body=body,
                    text=raw["text"],
                    key=item_key(day, raw["text"]),
                    link=link,
                )
