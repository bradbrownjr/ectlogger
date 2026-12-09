"""Add a team history row to the caller's transaction."""
import json
from datetime import datetime, timezone

from app.audit import user_label
from app.models import TeamHistory


def record_team_history(db, team_id, action, actor, membership=None, details=None, *, include_actor_email=True,
                        actor_label=None):
    """actor_label names a change nobody made by hand (the daily retention job
    is "ECTLogger"); with an actor it is ignored, since the actor names itself."""
    if actor is not None:
        actor_label = user_label(actor) if include_actor_email else getattr(actor, "callsign", None)
    db.add(TeamHistory(
        team_id=team_id,
        membership_id=membership.id if membership is not None else None,
        action=action,
        actor_user_id=actor.id if actor is not None else None,
        actor_label=actor_label,
        details=json.dumps(details, default=str) if details is not None else None,
        created_at=datetime.now(timezone.utc),
    ))
