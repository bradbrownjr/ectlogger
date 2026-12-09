"""Roster invite lifecycle and audit records (TEAM-MANAGEMENT-NOTES sections 5.3 and 8)."""
import hashlib
from datetime import datetime, timezone

from app.teams.history import record_team_history


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def invite_status(invite):
    """A consumed invite keeps its outcome after its original expiry date."""
    if invite.claim_status in {"held", "declined"}:
        return invite.claim_status
    if invite.used_at is not None:
        return "used"
    if invite.revoked_at is not None:
        return "revoked"
    if invite.expires_at <= datetime.now(timezone.utc):
        return "expired"
    return "open"


def invite_summary(invite):
    return dict(id=invite.id, email=invite.email, sent_at=invite.sent_at, expires_at=invite.expires_at,
                status=invite_status(invite))


def record_invite_history(db, member, invite, action, actor, *, actor_label=None, **details):
    """Keep contact data out of claim history, even when the actor has no callsign (8).
    actor_label names a change made by the retention job, which has no actor."""
    record_team_history(db, member.team_id, action, actor, member, {"invite_id": invite.id, **details},
                        include_actor_email=False, actor_label=actor_label)


def decide_claim(db, member, invite, decision, actor):
    invite.claim_status = decision
    invite.claim_decided_at = datetime.now(timezone.utc)
    invite.claim_decided_by_id = actor.id if actor else None
    record_invite_history(db, member, invite, "invite.claim_decided", actor, decision=decision)
