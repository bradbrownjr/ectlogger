"""Kit operating guides (TEAM-ASSETS-CUSTODY 5.13). The library owns each document."""
import json
import re
from collections import Counter
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import (TeamAsset, TeamKitGuide, TeamKitGuideReport, TeamLibraryFile, TeamLibraryItem,
                        TeamLibraryPageVersion, User)
from app.teams import access as A, assets, custody, library_versions, maintenance

OUTLINE = "\n\n".join(f"## {heading}" for heading in (
    "Connections", "Accessories and substitutes", "Software and settings", "Setup", "Shutdown",
    "Power and runtime", "Quick test", "Problems",
))
SECRET_WORDS = {
    "password": r"\bpasswords?\b",
    "passcode": r"\bpasscodes?\b",
    "door code": r"\bdoor[\s-]+codes?\b",
    # A bare "combination" is ordinary radio wording ("duplexer and antenna combination"); the
    # print scrub drops matched lines, so only a lock combination or a labelled value counts.
    "combination": r"\b(?:lock|safe|padlock|lockbox|key\s*box)\s+combinations?\b|\bcombinations?\s*(?:is\b|[:=#])",
    "PIN": r"\bpin[\s:#=-]*\d+",
}


def possible_secrets(body):
    """Only return warning labels. Never repeat a value from the page."""
    return [word for word, pattern in SECRET_WORDS.items() if re.search(pattern, body or "", re.I)]


def snapshot(register, kit):
    """Include nested kits and their live contents using custody's manifest traversal."""
    return [{key: getattr(item, key) for key in ("id", "name", "category", "make", "model", "asset_tag")}
            for item in custody.subtree(register, kit)]


def review_reasons(previous, current, item, replacement, today, open_count):
    """A fresh kit review clears only the kit-related reasons."""
    reasons = []
    if previous is None:
        reasons.append("Not reviewed for this kit")
    else:
        old = {row["id"]: row for row in previous}
        new = {row["id"]: row for row in current}
        for key, row in old.items():
            if key not in new:
                reasons.append(f"Removed {row['name']}")
        for key, row in new.items():
            if key not in old:
                reasons.append(f"Added {row['name']}")
            elif old[key] != row:
                reasons.append(f"Changed {row['name']}")
    if item.review_on and item.review_on < today:
        reasons.append("Library review overdue")
    if item.status == "superseded":
        reasons.append(f"Replaced by {replacement}" if replacement else "Superseded")
    if open_count:
        reasons.append("Open problem report")
    return reasons


def runtime_data(guide):
    values = json.loads(guide.runtime) if guide.runtime else {}
    hours = values.get("hours")
    label = "Runtime not measured"
    if hours is not None:
        label = "1 hour" if hours == 1 else f"{hours:g} hours"
    return dict(**values, label=label)


async def kit_for(db, team_id, kit_id):
    kit = await db.get(TeamAsset, kit_id)
    if kit is None or kit.team_id != team_id or kit.category != "kit":
        raise HTTPException(404, "Kit not found.")
    return kit


async def guide_for(db, kit, guide_id, access):
    """Resolve both sides of the link inside the requested kit and team."""
    row = (await db.execute(select(TeamKitGuide, TeamLibraryItem)
                            .join(TeamLibraryItem, TeamLibraryItem.id == TeamKitGuide.item_id)
                            .where(TeamKitGuide.id == guide_id, TeamKitGuide.kit_id == kit.id,
                                   TeamLibraryItem.team_id == kit.team_id))).one_or_none()
    if row is None or not A.may_read_kit_guide(access, row.TeamLibraryItem):
        raise HTTPException(404, "Guide not found.")
    return row


async def link(db, kit, item):
    if item.team_id != kit.team_id or item.kind not in ("page", "file"):
        raise HTTPException(422, "Choose a page or file in this team's library.")
    if await db.scalar(select(TeamKitGuide.id).where(TeamKitGuide.kit_id == kit.id, TeamKitGuide.item_id == item.id)):
        raise HTTPException(409, "This guide is already linked to the kit.")
    guide = TeamKitGuide(kit_id=kit.id, item_id=item.id)
    db.add(guide)
    await db.flush()
    return guide


@dataclass
class GuideState:
    guide: TeamKitGuide
    item: TeamLibraryItem
    contents: list
    reasons: list
    open_count: int
    reviewer_callsign: str | None


async def states(db, team_id, access, *, kit=None, guide_id=None):
    """Batch the visible links, counts, replacement titles and reviewers for a kit or attention."""
    query = (select(TeamKitGuide, TeamLibraryItem, User.callsign)
             .join(TeamLibraryItem, TeamLibraryItem.id == TeamKitGuide.item_id)
             .join(TeamAsset, TeamAsset.id == TeamKitGuide.kit_id)
             .outerjoin(User, User.id == TeamKitGuide.reviewed_by_id)
             .where(TeamLibraryItem.team_id == team_id, TeamAsset.team_id == team_id, TeamAsset.category == "kit")
             .order_by(TeamKitGuide.id))
    if kit is not None:
        query = query.where(TeamKitGuide.kit_id == kit.id)
    else:
        # Retired kits have no actions to remind someone about.
        query = query.where(TeamAsset.archived_at.is_(None))
    if guide_id is not None:
        query = query.where(TeamKitGuide.id == guide_id)
    rows = [row for row in await db.execute(query) if A.may_read_kit_guide(access, row.TeamLibraryItem)]
    if not rows:
        return []
    report = TeamKitGuideReport
    counts = dict((await db.execute(select(report.guide_id, func.count()).where(
        report.guide_id.in_([g.id for g, _, _ in rows]), report.resolved_at.is_(None))
        .group_by(report.guide_id))).all())
    replacements = {}
    ids = {item.superseded_by_id for _, item, _ in rows if item.superseded_by_id}
    if ids:
        query = select(TeamLibraryItem).where(TeamLibraryItem.team_id == team_id, TeamLibraryItem.id.in_(ids))
        replacements = {r.id: r.title for r in await db.scalars(query) if A.may_read_library_item(access, r)}
    register = await assets.team_assets(db, team_id)
    today = await maintenance.team_day(db, team_id)
    contents = {key: snapshot(register, register[key]) for key in {g.kit_id for g, _, _ in rows}}
    result = []
    for guide, item, callsign in rows:
        current = contents[guide.kit_id]
        previous = json.loads(guide.contents) if guide.contents else None
        count = counts.get(guide.id, 0)
        reasons = review_reasons(previous, current, item, replacements.get(item.superseded_by_id), today, count)
        result.append(GuideState(guide, item, current, reasons, count, callsign))
    return result


def reviewer(access, state):
    """Who reviewed the guide, for a viewer who may see the team's people."""
    return state.reviewer_callsign if A.may_see_library_people(access) else None


async def attention(db, team_id, access):
    """Staff counts span readable guides. Other owners get counts for their own kits."""
    review = problems = 0
    by_kit = Counter()
    for state in await states(db, team_id, access):
        if not A.attention_kit_guide(access, state.item):
            continue
        if A.may_edit_equipment(access):
            review += bool(state.reasons)
            problems += state.open_count
        elif state.open_count:
            by_kit[state.guide.kit_id] += state.open_count
    rows = []
    if review:
        rows.append(dict(kind="kit_guide_review", count=review))
    if problems:
        rows.append(dict(kind="kit_guide_problems", count=problems))
    rows.extend(dict(kind="kit_guide_problems", count=count, item_id=key) for key, count in by_kit.items())
    return rows


# ========== PRINT DATA ==========
# Free text can contain credentials or contact lines copied from a site sheet.
# Omit the whole line, including values following a label on the next line.
PRIVATE_LABEL = re.compile(
    r"\b(?:address|contact|holder|operator|owner|deputy|serial(?: number)?|access(?: details| code)?|"
    r"gate code|keypad code|phone|email|pin)\s*[:=]", re.I)
# Finds that a line holds an address, not the whole address: the one character
# before the @ is enough. Matching all of them tried every start in a long run
# of letters, 70 seconds for a page of them. A domain is at most 255 octets
# (RFC 5321, 4.5.3.1.2).
EMAIL = re.compile(r"[\w.+-]@[\w.-]{1,253}\.\w")


def printable(text):
    if not isinstance(text, str):
        return text
    lines = []
    omit_next = False
    for line in text.splitlines():
        private = possible_secrets(line) or PRIVATE_LABEL.search(line) or EMAIL.search(line)
        if private or (omit_next and line.strip()):
            lines.append("[Private details omitted]")
            omit_next = bool(private and line.rstrip().endswith((":", "=")))
        else:
            lines.append(line)
    return "\n".join(lines)


async def print_data(db, kit, state, access):
    """Allow-list printable fields independently of the full equipment and library responses."""
    item, guide = state.item, state.guide
    fields = ("name", "category", "make", "model", "asset_tag")
    contents = [{key: printable(row[key]) for key in fields} for row in state.contents]
    runtime = {key: printable(value) for key, value in runtime_data(guide).items()}
    result = dict(kit_name=printable(kit.name), title=printable(item.title), kind=item.kind, reviewed_on=guide.reviewed_on,
                  reviewer_callsign=reviewer(access, state), needs_review=bool(state.reasons),
                  reasons=[printable(reason) for reason in state.reasons], contents=contents, runtime=runtime)
    if item.kind == "page":
        # Library version ids are global. Count only the revisions of this page.
        version = TeamLibraryPageVersion
        number, saved_at = (await db.execute(select(func.count(), func.max(version.saved_at))
                                             .where(version.item_id == item.id))).one()
        result.update(page_version=number, saved_at=saved_at, body=printable(item.body or ""))
    else:
        file = await db.scalar(select(TeamLibraryFile).where(
            TeamLibraryFile.item_id == item.id, TeamLibraryFile.is_current.is_(True)))
        if file is None or not A.may_read_library_file(access, item, file):
            raise HTTPException(404, "Guide file not found.")
        result.update(file_name=printable(file.file_name), uploaded_at=file.uploaded_at)
    # Once a change has been adopted, the print names the same version as the
    # library. Before that it counts saved texts, as it always has.
    adopted = await library_versions.adopted_of(db, item)
    if adopted is not None and adopted.number > 1:
        result.update(adopted_version=adopted.number, adopted_at=adopted.adopted_at)
    return result
