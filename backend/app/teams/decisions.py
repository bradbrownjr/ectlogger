"""The decision log (TEAM-MANAGEMENT-NOTES.md 5.20): what a team chose for a
setting that has a hint, and why if they said.

A decision is part of the team history row the save already writes, under
details["decision"]. The history is append only and never pruned
(retention.py), so a decision outlives the next change to the setting, and a
mistake is corrected by saving again. The row's own changes hold the value
before and after.
"""
import json

from sqlalchemy import select

from app.models import TeamHistory
from app.teams.hints import team_hints
from app.teams.policy import REGISTER

# As json.dumps writes the key. A quote inside someone's reason is escaped, so
# their text can't look like this.
_MARK = '"decision": {'


def with_decision(details: dict, team, key: str, reason) -> dict:
    """The history details for a saved setting, with the decision added when
    the setting has a hint for this team or someone gave a reason. Called
    after the value is accepted: it can't change what is saved."""
    hint = next((h for h in team_hints(team) if h.attaches_to == key), None)
    reason = (reason or "").strip() or None
    if hint is None and reason is None:
        return details
    # The hint as it read that day: the catalog may change later.
    said = None if hint is None else {
        "key": hint.key, "strength": hint.strength, "text": hint.text, "source_title": hint.source_title,
        "edition": hint.edition, "url": hint.url,
    }
    return {**details, "decision": {"setting": key, "hint": said, "reason": reason}}


def _entry(row) -> dict:
    details = json.loads(row.details)
    decision = details["decision"]
    key = decision["setting"]
    # A setting saved in Settings, or a starting point chosen in Manage > Training.
    previous, value = details["changes"][key] if "changes" in details else (details["previous"], details["start"])
    entry = REGISTER.get(key)
    return dict(
        id=row.id, created_at=row.created_at, actor_label=row.actor_label, setting=key,
        label=entry.label if entry else key, previous=previous, value=value,
        hint=decision["hint"], reason=decision["reason"],
    )


async def list_decisions(db, team_id: int, before_id=None, limit: int = 20):
    """(entries newest first, the next before_id or None)."""
    query = select(TeamHistory).where(
        TeamHistory.team_id == team_id,
        TeamHistory.action.in_(("team.setting_changed", "training.start_chosen")),
        TeamHistory.details.contains(_MARK, autoescape=True),
    )
    if before_id is not None:
        query = query.where(TeamHistory.id < before_id)
    rows = (await db.scalars(query.order_by(TeamHistory.id.desc()).limit(limit + 1))).all()
    page = rows[:limit]
    return [_entry(row) for row in page], page[-1].id if len(rows) > limit else None
