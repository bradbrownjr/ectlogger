"""Deleting an account, and everything that still names it.

SQLite enforces no foreign keys in this app and gives a deleted account's id
to the next new account. Until 2026-12-26 delete_user cleared only the tables
somebody had thought of, so the next account could be handed the deleted
one's NCS role on a net, its place on a schedule's staff, or its admin
session. Production had no such row left behind when this was written.

What to do is read from the models' foreign keys, the way
services/account_merge.py finds them, so a table added later is covered with
no change here:

- A row that belongs to the account goes with it: the column can't be null, or
  the model says ON DELETE CASCADE (staff, rotation, invitations, reactions,
  mutes, sign-in records). services/net_purge.py deletes whatever hangs off it.
- Anywhere else the column is set to null and the row stays: nets, schedules,
  check-ins, chat messages and photos, forms, and who did what.

Four need more than that, below: net roles, the NCS rotation, swaps and
@mentions. Team records go first, through teams/accounts.py.
"""
import json
from typing import Set

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models import (
    ChatMessage, Net, NetCallsignRole, NetRole, NetTemplate, NCSRotationMember, NCSScheduleOverride,
    User,
)
from app.services.ncs_attribution import ENDED_STATUSES
from app.services.net_purge import delete_table_rows

# A subscription belongs to its subscriber, though its column allows null.
OWNED_ANYWAY = {("net_template_subscriptions", "user_id")}


def account_columns():
    """(table, column, whether its rows go with the account) for every
    foreign key to users."""
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            for fk in column.foreign_keys:
                if fk.column.table.name == "users":
                    owned = (not column.nullable or (fk.ondelete or "").upper() == "CASCADE"
                             or (table.name, column.name) in OWNED_ANYWAY)
                    yield table, column, owned


async def _settle_net_roles(db: AsyncSession, user: User) -> None:
    """Remove the account's net roles. A net that has ended keeps the credit,
    by callsign, as for a station with no account: its report and ICS-309
    still say who ran it. A NetCallsignRole grants nothing."""
    callsign = (user.callsign or user.banned_callsign or "").strip().upper()
    rows = (await db.execute(
        select(NetRole, Net.status).join(Net, Net.id == NetRole.net_id).where(NetRole.user_id == user.id)
    )).all()
    credited = {(net_id, role) for net_id, role in (await db.execute(
        select(NetCallsignRole.net_id, NetCallsignRole.role).where(NetCallsignRole.callsign == callsign)
    )).all()} if callsign else set()
    for role, status in rows:
        if callsign and role.is_active and status in ENDED_STATUSES and (role.net_id, role.role) not in credited:
            credited.add((role.net_id, role.role))
            db.add(NetCallsignRole(net_id=role.net_id, callsign=callsign, role=role.role,
                                   assigned_at=role.assigned_at, auto_assigned=role.auto_assigned))
    await db.execute(delete(NetRole).where(NetRole.user_id == user.id))


async def _leave_schedules(db: AsyncSession, user: User) -> Set[int]:
    """Take the account out of every rotation, as removing it by hand does
    (routers/ncs_rotation.py::remove_rotation_member). Returns the schedules
    whose next NCS may have changed."""
    from app.routers.ncs_schedule import stamp_rotation_anchor
    rotations = set((await db.scalars(
        select(NCSRotationMember.template_id).where(NCSRotationMember.user_id == user.id))).all())
    for template in (await db.scalars(select(NetTemplate).where(NetTemplate.id.in_(rotations)))).all():
        stamp_rotation_anchor(template)
    # A swap with no replacement means the night is cancelled, so a swap to
    # this account is removed, never blanked: the rotation's pick has it again.
    covering = NCSScheduleOverride.replacement_user_id == user.id
    swapped = set((await db.scalars(select(NCSScheduleOverride.template_id).where(covering))).all())
    await db.execute(delete(NCSScheduleOverride).where(covering))
    fifth = set((await db.scalars(select(NetTemplate.id).where(NetTemplate.fifth_week_user_id == user.id))).all())
    return rotations | swapped | fifth


async def _forget_mentions(db: AsyncSession, user_id: int) -> None:
    """@mentions are a JSON list of ids on each message."""
    for message in (await db.scalars(
        select(ChatMessage).where(ChatMessage.mentioned_user_ids.like(f"%{user_id}%"))
    )).all():
        try:
            ids = json.loads(message.mentioned_user_ids or "[]")
        except (json.JSONDecodeError, TypeError):
            continue
        if user_id in ids:
            message.mentioned_user_ids = json.dumps([i for i in ids if i != user_id])


async def forget_account(db: AsyncSession, user: User) -> Set[int]:
    """Before an account is deleted: remove or blank everything naming it.
    Returns the schedules whose duty NCS needs working out again after the
    commit. Does not commit."""
    await _settle_net_roles(db, user)
    schedules = await _leave_schedules(db, user)
    await _forget_mentions(db, user.id)
    await db.flush()
    for table, column, owned in account_columns():
        if not owned:
            await db.execute(update(table).where(column == user.id).values({column.name: None}))
            continue
        key = list(table.primary_key.columns)
        if len(key) == 1:
            await delete_table_rows(db, table, set((await db.scalars(select(key[0]).where(column == user.id))).all()))
        else:
            await db.execute(delete(table).where(column == user.id))
    return schedules
