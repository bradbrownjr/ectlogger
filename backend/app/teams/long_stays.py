"""Asks about long stays on team nets that closed before the Close window did.

A net is asked about its long stays when it closes (services/long_stays.py).
One that closed before that shipped, or was imported, never was, and its long
stays give no team hours until somebody confirms them. Once such a net counts
toward a team, linked now or later, its managers are asked. Nets in no team
are never asked (Brad, 2026-12-22).
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import CheckIn, Net
from app.services.demo_nets import real_nets
from app.services.long_stays import ENDED, LONG_STAY, as_utc, ask_about_long_stays

# Leaves a net that is closing now to its own close, which knows who closed it.
SETTLED = timedelta(hours=1)


async def ask_about_older_team_nets(db, now=None):
    """The ids asked about. One email per manager covers all of theirs."""
    now = now or datetime.now(timezone.utc)
    rows = (await db.execute(
        select(Net.id, Net.started_at, Net.closed_at, func.min(CheckIn.checked_in_at))
        .join(CheckIn, CheckIn.net_id == Net.id)
        .where(Net.team_id.is_not(None), Net.long_stays_asked_at.is_(None), Net.status.in_(ENDED),
               Net.closed_at.is_not(None), real_nets())
        .group_by(Net.id, Net.started_at, Net.closed_at))).all()
    # No stay is longer than the first check-in to the close, so ordinary nets stop here.
    long_enough = [net_id for net_id, started, closed, first in rows if first is not None
                   and as_utc(closed) < now - SETTLED
                   and as_utc(closed) - max(as_utc(at) for at in (started, first) if at is not None) > LONG_STAY]
    if not long_enough:
        return []
    nets = (await db.scalars(select(Net).where(Net.id.in_(long_enough)).order_by(Net.id))).all()
    return await ask_about_long_stays(db, nets)
