"""Who is watching a net without checking in (GitHub #20).

An NCS running an office-hours net asked to see who has the net open but
hasn't checked in, so he can help them find the check-in button. This builds
that list for GET /nets/{id}/watchers, which only an active NCS on the net
or an admin may read (permissions.py::may_see_watchers).

- A watcher is a signed-in account with the net's WebSocket open
  (ConnectionManager.get_online_users); several tabs count once.
- Anyone with a check-in row on the net is not a watcher, whatever its
  status, matched by account and by every callsign the account can check in
  under (utils.user_callsigns), so a station net control logged by callsign
  without linking the account is not listed as watching.
- An account with User.hide_while_watching on is counted, never named.
- Guests are counted, never named: they have no account.
- The person asking is left out.

The public stats (services/net_presence.py) never name a watcher; this list
is the only place one is named.
"""
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CheckIn, User
from app.utils import user_callsigns


async def list_watchers(
    db: AsyncSession,
    net_id: int,
    online_user_ids: Iterable[int],
    guest_count: int,
    requester_id: int,
) -> dict:
    """Return {watchers: [{user_id, callsign, name}], hidden_count,
    guest_count}, watchers sorted by callsign."""
    ids = set(online_user_ids) - {requester_id}
    watchers = []
    hidden_count = 0
    if ids:
        checked_in_ids = set()
        checked_in_callsigns = set()
        for user_id, callsign in (await db.execute(
            select(CheckIn.user_id, CheckIn.callsign).where(CheckIn.net_id == net_id)
        )).all():
            if user_id is not None:
                checked_in_ids.add(user_id)
            if callsign:
                checked_in_callsigns.add(callsign.strip().upper())

        users = (await db.execute(select(User).where(User.id.in_(ids)))).scalars().all()
        for user in users:
            if user.id in checked_in_ids:
                continue
            if any(c and c.strip().upper() in checked_in_callsigns for c in user_callsigns(user)):
                continue
            if user.hide_while_watching:
                hidden_count += 1
                continue
            watchers.append({
                "user_id": user.id,
                # Never utils.display_callsign: it falls back to the email
                # address for an account with no callsign or name.
                "callsign": user.callsign or user.gmrs_callsign or user.name or "No callsign",
                "name": user.name or None,
            })
    watchers.sort(key=lambda w: (w["callsign"] or "").upper())
    return {"watchers": watchers, "hidden_count": hidden_count, "guest_count": guest_count}
