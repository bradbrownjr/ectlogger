#!/usr/bin/env python3
"""Checks the documentation site for the mistakes that are easy to make and
hard to see: a link to a page that does not exist, a figure with no file
behind it, a figure with no alt text, a page missing part of its front
matter, the Liquid braces that break a Jekyll build, reference pages
that have fallen behind the code's own list of statuses and roles, and the
filler words docs/DOC-STYLE.md "Plain wording" never allows.

    python3 scripts/check-docs.py
    python3 scripts/check-docs.py --wording   # also list words to check by hand

Exits non-zero if anything is wrong, so it can gate a commit.
"""

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"

# Pages that are deliberately not published, so nothing should link to them
# and they are not held to the front-matter rules. Read from _config.yml's own
# exclude list rather than repeated here, because the two drifting apart is how
# a page ends up linking to something the build never publishes: docs/DESIGN.md
# and docs/DEVELOPMENT.md were excluded from the site but still counted as
# valid link targets by this script until 2026-09-19.
EXCLUDED_DIRS = {"concepts", "video-kit", "decks", "marketing"}


def unpublished():
    """Top-level docs/*.md paths that _config.yml keeps out of the build."""
    config = (REPO / "_config.yml").read_text(encoding="utf-8")
    names = set()
    in_exclude = False
    for line in config.splitlines():
        if line.startswith("exclude:"):
            in_exclude = True
            continue
        if in_exclude:
            if line.startswith("  - "):
                names.add(line[4:].strip().strip('"'))
            elif line.strip() and not line.startswith(("  #", "#")):
                break
    return names

REQUIRED_FRONT_MATTER = [
    "title", "summary", "kind", "audience", "owner", "revised", "review_by",
    "applies_to", "permalink",
]
VALID_KINDS = {"Tutorial", "How-to", "Reference", "Explanation"}

LINK = re.compile(r"\]\((/[^)\s]*)\)")
# A relative link to another Markdown file. jekyll-relative-links turns one
# into the target's URL, but only when the target is published: a link into
# docs/concepts/ stays a bare .md link and 404s on the site. The Roadmap's
# design-doc links all did, Teams included, until 2026-10-30, because LINK
# above only ever looked at absolute paths.
RELATIVE_LINK = re.compile(r"\]\((?![a-z]+:|/|#)([^)\s#]+\.md)(?:#[^)\s]*)?\)")
# A page's own explicit anchors, besides the ones kramdown derives from headings.
EXPLICIT_ID = re.compile(r'\{:?\s*#([\w-]+)\s*\}|\bid="([\w-]+)"')
# A link from the app into the site: the Help menu, the walkthrough, Training.
APP_DOCS_URL = re.compile(r"https://ectlogger\.us(/docs/[^'\"`\s#)]*)(?:#([\w-]+))?")
APP_SOURCES = REPO / "frontend" / "src"
KNOWN_ISSUES = DOCS / "about" / "known-issues.md"
IMG = re.compile(r"<img\s+([^>]*?)>", re.S)
SRC = re.compile(r'src="([^"]+)"')
ALT = re.compile(r'alt="([^"]*)"')
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# A toolbar icon beside a button's name (scripts/build-doc-icons.py writes the
# stylesheet that draws it). A typo in the slug draws nothing, silently.
BTN_ICON = re.compile(r'<span class="btn-icon btn-icon-([\w-]+)"([^>]*)>')
BTN_ICON_CSS = REPO / "assets" / "css" / "doc-icons.css"
RAW_BLOCK = re.compile(r"\{%\s*raw\s*%\}.*?\{%\s*endraw\s*%\}", re.S)


def pages():
    excluded = unpublished()
    for path in sorted(DOCS.rglob("*.md")):
        if set(path.relative_to(DOCS).parts) & EXCLUDED_DIRS:
            continue
        if str(path.relative_to(REPO)) in excluded:
            continue
        yield path


# ========== REFERENCE DRIFT GUARD ==========
# The station-status and role reference pages are written by hand, and were
# once generated from nothing at all: the old README named two statuses the app
# cannot produce and missed four it can. Rather than generate the pages, read
# the code's own lists and fail if a page has not caught up. A new status or
# role then breaks this check until somebody documents it.
MODELS = REPO / "backend" / "app" / "models.py"
STATUS_LABELS = REPO / "frontend" / "src" / "components" / "netview" / "checkInStatusHelpers.ts"
NET_ROLES = REPO / "backend" / "app" / "routers" / "nets_roles.py"


def enum_values(source, name):
    """Values of a `class <name>(str, enum.Enum)` block in models.py."""
    block = re.search(rf"class {name}\(str, enum\.Enum\):\n((?:[ \t]+.*\n|\s*\n)+?)(?=\S)", source)
    return re.findall(r'^\s+[A-Z_]+\s*=\s*"([^"]+)"', block.group(1), re.M) if block else []


def mentions(text, word):
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text, re.I) is not None


def reference_drift():
    problems = []
    models = MODELS.read_text(encoding="utf-8")
    reference = DOCS / "reference"

    # Every StationStatus, by the label the app actually shows, gets a row in
    # the status table, and the table has no rows for statuses that don't exist.
    statuses = enum_values(models, "StationStatus")
    helpers = STATUS_LABELS.read_text(encoding="utf-8")
    label_fn = re.search(r"export function getStatusLabel\(.*?\n\}", helpers, re.S)
    labels = dict(re.findall(r"case '(\w+)': return '([^']+)'", label_fn.group(0))) if label_fn else {}
    page = (reference / "station-statuses.md").read_text(encoding="utf-8")
    table = re.search(r"^\|.*\n\|[-| ]+\|\n((?:\|.*\n)+)", page, re.M)
    rows = table.group(1).splitlines() if table else []
    for status in statuses:
        label = labels.get(status)
        if label is None:
            problems.append(f"{STATUS_LABELS.relative_to(REPO)}: getStatusLabel has no label for StationStatus '{status}'")
        elif not any(mentions(row, label) for row in rows):
            problems.append(f"docs/reference/station-statuses.md: the status table has no row for '{label}' ({status})")
    if statuses and len(rows) != len(statuses):
        problems.append(
            f"docs/reference/station-statuses.md: the status table has {len(rows)} rows "
            f"but StationStatus has {len(statuses)} members"
        )

    # Every account role and every per-net role is named on the roles page,
    # and the per-net roles also have a glossary entry.
    roles_page = (reference / "roles-and-permissions.md").read_text(encoding="utf-8")
    glossary = (reference / "glossary.md").read_text(encoding="utf-8")
    for role in enum_values(models, "UserRole"):
        if not mentions(roles_page, role):
            problems.append(f"docs/reference/roles-and-permissions.md: never names the account role '{role}'")
    net_roles = re.search(r"VALID_NET_ROLES\s*=\s*\{([^}]*)\}", NET_ROLES.read_text(encoding="utf-8"))
    for role in re.findall(r'"(\w+)"', net_roles.group(1)) if net_roles else []:
        if not mentions(roles_page, role):
            problems.append(f"docs/reference/roles-and-permissions.md: never names the net role '{role}'")
        if not re.search(rf"^\*\*{re.escape(role)}\b", glossary, re.I | re.M):
            problems.append(f"docs/reference/glossary.md: no entry for the net role '{role}'")
    return problems


def heading_ids(path):
    """The anchors kramdown gives a page's headings: lower case, punctuation
    dropped, spaces to hyphens. A renamed heading breaks every link to it."""
    ids = set()
    text = path.read_text(encoding="utf-8")
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*$", text, re.M):
        heading = re.sub(r"\s*\{:?\s*#[\w-]+\s*\}$", "", heading)
        ids.add(re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-"))
    for explicit in EXPLICIT_ID.findall(text):
        ids.add(explicit[0] or explicit[1])
    return ids


def known_issues_freshness():
    """The known-issues page has to be looked at every time a release fixes
    something, because a fix is exactly when a row on it goes stale. It said
    "nothing open" for five weeks and 46 bug fixes without anyone checking
    (found 2026-10-30), so the check is mechanical: the page's revised date may
    not be older than the newest release with a Bug Fixes section."""
    changelog = REPO / "frontend" / "src" / "changelog.json"
    if not (changelog.exists() and KNOWN_ISSUES.exists()):
        return []
    newest = None
    for entry in json.loads(changelog.read_text(encoding="utf-8")).get("entries", []):
        if any(section.get("type") == "bugfix" for section in entry.get("sections", [])):
            day = re.match(r"(\d{4})\.(\d{2})\.(\d{2})", entry.get("version", ""))
            if day and (newest is None or "-".join(day.groups()) > newest):
                newest = "-".join(day.groups())
    revised = re.search(r"^revised:\s*(\S+)", KNOWN_ISSUES.read_text(encoding="utf-8"), re.M)
    if newest and revised and revised.group(1) < newest:
        return [
            f"docs/about/known-issues.md: revised {revised.group(1)} is older than the {newest} release's "
            "Bug Fixes. Clear any row that release fixed, add any problem confirmed but not fixed, "
            "then set revised to today"
        ]
    return []


# ========== PLAIN WORDING GUARD ==========
# docs/DOC-STYLE.md "Plain wording" (Brad, 2026-11-07): filler phrasing reads
# as machine written. NEVER_WORDS fail the check; CHECK_WORDS are only counted
# (listed with --wording), because each is sometimes right and only a person
# reading the sentence can tell. Keep both lists in step with DOC-STYLE.md.
NEVER_WORDS = re.compile(
    r"\b(genuinely|honestly|truly|delve[sd]?|delving|tapestry|testament|seamless(ly)?|"
    r"effortless(ly)?|it'?s worth noting|it'?s important to note|rest assured|load-bearing)\b",
    re.IGNORECASE,
)
CHECK_WORDS = re.compile(
    r"\b(actually|really|simply|just|quietly|instantly|right now|exactly one|not just|"
    r"so you can|so you don'?t have to|whether you'?re|one click|serves as|stands as|crucial|"
    r"vital|robust|leverage|enhance[sd]?|unlocks?|showcases?|underscores?|landscape|"
    r"foster(s|ing)?|multifaceted|pivotal|vibrant)\b",
    re.IGNORECASE,
)
WALKTHROUGH = REPO / "frontend" / "src" / "components" / "walkthroughSteps.ts"
CHANGELOG_JSON = REPO / "frontend" / "src" / "changelog.json"


def wording_sources():
    """(label, text) for everything a user reads that this script can see."""
    for path in [*pages(), REPO / "README.md"]:
        text = path.read_text(encoding="utf-8")
        # Fenced code is quoted syntax, not prose
        text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
        yield path.relative_to(REPO), text
    entries = json.loads(CHANGELOG_JSON.read_text(encoding="utf-8"))["entries"]
    items = [i["text"] for e in entries for sec in e["sections"] for i in sec["items"]]
    yield CHANGELOG_JSON.relative_to(REPO), "\n".join(items)
    # Card text only: the quoted strings, not the code around them
    cards = re.findall(r"'((?:[^'\\]|\\.)*)'", WALKTHROUGH.read_text(encoding="utf-8"))
    yield WALKTHROUGH.relative_to(REPO), "\n".join(cards)


def plain_wording(list_check_words):
    problems, to_check = [], []
    for label, text in wording_sources():
        for number, line in enumerate(text.splitlines(), 1):
            for match in NEVER_WORDS.finditer(line):
                problems.append(f"{label}:{number}: '{match.group(0)}' (DOC-STYLE.md \"Plain wording\")")
            for match in CHECK_WORDS.finditer(line):
                to_check.append(f"{label}:{number}: {match.group(0)}")
    if list_check_words:
        for item in to_check:
            print(f"  check: {item}")
    elif to_check:
        print(f"{len(to_check)} wording matches to read in context (run with --wording to list them).")
    return problems


def main():
    problems = []
    permalinks = {}

    for path in pages():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO)
        match = FRONT_MATTER.match(text)
        if not match:
            # The technical documents at the top of docs/ predate the site and
            # are not path pages. Jekyll still publishes them, at the pretty
            # permalink its own rules give them, so they are valid link targets
            # even though nothing declares a permalink for them.
            if path.parent == DOCS:
                permalinks[f"/docs/{path.stem}/"] = rel
                continue
            problems.append(f"{rel}: no front matter")
            continue

        block = match.group(1)
        fields = dict(
            (line.split(":", 1)[0].strip(), line.split(":", 1)[1].strip())
            for line in block.splitlines()
            if ":" in line and not line.startswith((" ", "\t", "-"))
        )
        for key in REQUIRED_FRONT_MATTER:
            if key not in fields:
                problems.append(f"{rel}: front matter is missing '{key}'")
        kind = fields.get("kind")
        if kind and kind not in VALID_KINDS:
            problems.append(
                f"{rel}: kind is '{kind}', not one of {', '.join(sorted(VALID_KINDS))}"
            )
        if "permalink" in fields:
            permalinks[fields["permalink"].rstrip("/") + "/"] = rel

    # Second pass, now that every permalink is known.
    published = {path.resolve() for path in pages()}
    for path in pages():
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO)

        # A raw block is the documented escape hatch, so braces inside one are
        # not bare.
        if re.search(r"\{\{|\}\}", RAW_BLOCK.sub("", text)):
            problems.append(f"{rel}: contains bare double braces, which Jekyll reads as Liquid")

        for link in LINK.findall(text):
            target, _, anchor = link.partition("#")
            if not target.startswith("/docs/"):
                continue
            page = permalinks.get(target.rstrip("/") + "/")
            if page is None:
                problems.append(f"{rel}: links to {target}, which no page claims")
            elif anchor and anchor not in heading_ids(REPO / page):
                problems.append(f"{rel}: links to {target}#{anchor}, which is not an anchor on that page")

        for target in RELATIVE_LINK.findall(text):
            resolved = (path.parent / target).resolve()
            try:
                inside = resolved.relative_to(REPO)
            except ValueError:
                problems.append(f"{rel}: links to {target}, outside the repository")
                continue
            if not resolved.exists():
                problems.append(f"{rel}: links to {target}, which does not exist")
            elif resolved not in published:
                problems.append(
                    f"{rel}: links to {target}, which the site does not publish; "
                    f"link to https://github.com/bradbrownjr/ectlogger/blob/main/{inside} instead"
                )

        icon_css = BTN_ICON_CSS.read_text(encoding="utf-8") if BTN_ICON_CSS.exists() else ""
        for slug, rest in BTN_ICON.findall(text):
            if f".btn-icon-{slug}" not in icon_css:
                problems.append(f"{rel}: btn-icon-{slug} is not in assets/css/doc-icons.css (scripts/build-doc-icons.py)")
            if 'aria-hidden="true"' not in rest:
                problems.append(f"{rel}: btn-icon-{slug} needs aria-hidden=\"true\"; the bold name beside it is the label")

        for attrs in IMG.findall(text):
            src = SRC.search(attrs)
            alt = ALT.search(attrs)
            if not src:
                problems.append(f"{rel}: an img tag has no src")
                continue
            if alt is None:
                problems.append(f"{rel}: {src.group(1)} has no alt attribute")
            elif not alt.group(1).strip():
                problems.append(f"{rel}: {src.group(1)} has empty alt text")
            if src.group(1).startswith("/"):
                if not (REPO / src.group(1).lstrip("/")).exists():
                    problems.append(f"{rel}: {src.group(1)} does not exist")

    # Every page the navigation offers has to be a page that exists.
    nav = REPO / "_data" / "nav.yml"
    if nav.exists():
        for url in re.findall(r"url:\s*(/docs/\S*)", nav.read_text(encoding="utf-8")):
            if url.rstrip("/") + "/" not in permalinks:
                problems.append(f"_data/nav.yml: offers {url}, which no page claims")

    # A changelog item's "docs" field is a "Learn more" link in the app and the
    # What's New email, so it has to land on a page that exists.
    changelog = REPO / "frontend" / "src" / "changelog.json"
    if changelog.exists():
        for entry in json.loads(changelog.read_text(encoding="utf-8")).get("entries", []):
            for section in entry.get("sections", []):
                for item in section.get("items", []):
                    target, _, anchor = (item.get("docs") or "").partition("#")
                    page = permalinks.get(target.rstrip("/") + "/") if target else None
                    if target and page is None:
                        problems.append(
                            f"frontend/src/changelog.json: {entry.get('version')} links to {target}, which no page claims"
                        )
                    elif anchor and anchor not in heading_ids(REPO / page):
                        problems.append(
                            f"frontend/src/changelog.json: {entry.get('version')} links to {target}#{anchor}, "
                            "which is not a heading on that page"
                        )

    # Every link from the app into the site has to land on a page (and a
    # heading, when it names one). Nothing checked these until 2026-10-30, so a
    # renamed page left a Help menu item or a walkthrough card pointing nowhere.
    for source in sorted(APP_SOURCES.rglob("*.ts*")):
        for target, anchor in APP_DOCS_URL.findall(source.read_text(encoding="utf-8")):
            page = permalinks.get(target.rstrip("/") + "/")
            where = source.relative_to(REPO)
            if page is None:
                problems.append(f"{where}: links to {target}, which no page claims")
            elif anchor and anchor not in heading_ids(REPO / page):
                problems.append(f"{where}: links to {target}#{anchor}, which is not an anchor on that page")

    problems.extend(known_issues_freshness())
    problems.extend(reference_drift())
    problems.extend(plain_wording("--wording" in sys.argv))

    if problems:
        print(f"{len(problems)} problems:\n")
        for problem in problems:
            print(f"  {problem}")
        return 1

    print(f"{len(permalinks)} pages, no problems.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
