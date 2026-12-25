"""Deleting a net, or a schedule, and everything that belongs to it.

SQLite enforces no foreign keys in this app (nothing turns on
PRAGMA foreign_keys), so the ondelete="CASCADE" on a model column does
nothing by itself, and only relationships with an ORM cascade took their
rows with them. DELETE /nets/{id} used to be a plain db.delete(net), which
left rows in every table without one (production had an orphaned
net_callsign_roles row when this was written).

Nothing here lists tables by hand. What goes is read from the models'
foreign keys (Base.metadata), the way services/account_merge.py finds every
account reference, so a table added later is purged with no change here:

- A foreign key declared ondelete="SET NULL" is set to null, and the row
  stays (a traffic hop that passed through the net keeps its history).
- Every other foreign key to a deleted row deletes the referencing row too,
  and so on down (a check-in's coverage reports, a form's log entries).
- FORCE_DELETE lists the SET NULL keys that a purge deletes anyway: a form
  outlives a net that is deleted by hand, but traffic filed on a throwaway
  demo net goes with it.
- Users and frequencies are never deleted. Association rows that point at
  a deleted net or schedule (net_frequencies) are.

The activity log has no foreign key (audit.py keeps history after a delete),
so its events about the net stay, and purge_net adds one more.

Files on disk go too, after the commit: the net's chat images
(routers/chat.py UPLOADS_DIR/<net id>/) and, through
services/net_logos.py::release_logo, a logo nothing else uses.
tests/test_demo_nets.py fails if a purge leaves any row that still names the
deleted net.
"""
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import delete, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_net_event, record_schedule_event
from app.database import Base
from app.logger import logger
from app.models import ChatImage, Net, NetTemplate, User
from app.services.net_claim import claim_net

# SET NULL keys that a demo net's purge deletes instead. See the module
# docstring. A net deleted by hand keeps them (set to null).
FORCE_DELETE: Set[Tuple[str, str]] = {
    ("forms", "net_id"),
}

# Tables whose rows a purge never deletes. A foreign key from one of these
# to a purged row is set to null instead (none exists today).
PROTECTED_TABLES = frozenset({"users", "frequencies"})


# PostgreSQL takes 32,767 parameters in a statement and SQLite 32,766 by default.
MAX_IDS = 10_000


@dataclass
class _Reference:
    table: object  # sqlalchemy Table
    column: object  # sqlalchemy Column
    set_null: bool


def references_to(table_name: str, force_delete: bool = False) -> List[_Reference]:
    """Every column in the models with a foreign key to *table_name*'s
    primary key, and whether a purge nulls it or deletes its rows. With
    *force_delete*, the FORCE_DELETE keys are deleted rather than nulled."""
    found = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            for fk in column.foreign_keys:
                if fk.column.table.name != table_name:
                    continue
                set_null = (
                    (fk.ondelete or "").upper() == "SET NULL"
                    and not (force_delete and (table.name, column.name) in FORCE_DELETE)
                ) or table.name in PROTECTED_TABLES
                found.append(_Reference(table, column, set_null))
    return found


def _pk(table):
    cols = list(table.primary_key.columns)
    return cols[0] if len(cols) == 1 else None


async def _delete_rows(
    db: AsyncSession, table, ids: Set[int], deleted: Dict[str, Set[int]], force_delete: bool = False,
) -> None:
    """Delete *ids* from *table* after dealing with everything that points
    at them. *deleted* collects what went, per table, so a cycle stops and
    the session's stale copies can be dropped afterwards."""
    already = deleted.setdefault(table.name, set())
    ids = set(ids) - already
    if not ids:
        return
    already.update(ids)
    # A team's history can be longer than one statement's parameter limit.
    if len(ids) > MAX_IDS:
        ordered = sorted(ids)
        already.difference_update(ids)
        for start in range(0, len(ordered), MAX_IDS):
            await _delete_rows(db, table, set(ordered[start:start + MAX_IDS]), deleted, force_delete)
        return
    id_list = sorted(ids)

    for ref in references_to(table.name, force_delete):
        if ref.set_null:
            await db.execute(
                update(ref.table).where(ref.column.in_(id_list)).values({ref.column.name: None})
                .execution_options(synchronize_session=False)
            )
            continue
        child_pk = _pk(ref.table)
        if child_pk is None:
            # An association table (net_frequencies): nothing points at it.
            await db.execute(delete(ref.table).where(ref.column.in_(id_list)))
            continue
        child_ids = set((await db.execute(
            select(child_pk).where(ref.column.in_(id_list))
        )).scalars().all())
        await _delete_rows(db, ref.table, child_ids, deleted, force_delete)

    await db.execute(
        delete(table).where(_pk(table).in_(id_list)).execution_options(synchronize_session=False)
    )


def _forget_deleted(db: AsyncSession, deleted: Dict[str, Set[int]]) -> None:
    """Drop the session's copies of deleted rows, so nothing later in the
    same session (one opened with expire_on_commit=False) reads a row
    that no longer exists."""
    for obj in list(db.identity_map.values()):
        table = getattr(obj, "__table__", None)
        if table is None:
            continue
        identity = inspect(obj).identity
        # Expunging a net takes its cascaded children with it, so a later
        # object in this list may already be out of the session.
        if identity and len(identity) == 1 and identity[0] in deleted.get(table.name, ()) and obj in db:
            db.expunge(obj)


def _chat_images_dir() -> Path:
    from app.routers.chat import UPLOADS_DIR
    return UPLOADS_DIR


@dataclass
class _Leftovers:
    """What to clean up on disk once the delete is committed."""
    net_ids: Set[int] = field(default_factory=set)
    image_files: Set[str] = field(default_factory=set)
    logo_urls: Set[str] = field(default_factory=set)


async def _collect_leftovers(db: AsyncSession, net_ids: Iterable[int], logo_urls: Iterable[Optional[str]]) -> _Leftovers:
    leftovers = _Leftovers(net_ids=set(net_ids), logo_urls={u for u in logo_urls if u})
    if leftovers.net_ids:
        for image_path, thumb_path in (await db.execute(
            select(ChatImage.image_path, ChatImage.thumb_path).where(ChatImage.net_id.in_(leftovers.net_ids))
        )).all():
            leftovers.image_files.update(p for p in (image_path, thumb_path) if p)
        leftovers.logo_urls.update(u for u in (await db.execute(
            select(Net.logo_url).where(Net.id.in_(leftovers.net_ids))
        )).scalars().all() if u)
    return leftovers


async def _clean_up_files(db: AsyncSession, leftovers: _Leftovers) -> None:
    """Remove the files the deleted rows owned. A failure is logged, never
    raised: the rows are already gone."""
    from app.services.net_logos import release_logos
    base = _chat_images_dir().resolve()
    for rel in leftovers.image_files:
        try:
            path = (base / rel).resolve()
            if base in path.parents:
                path.unlink(missing_ok=True)
        except OSError as e:
            logger.error("NET_PURGE", f"Could not remove chat image {rel}: {e}")
    for net_id in leftovers.net_ids:
        net_dir = base / str(net_id)
        if net_dir.is_dir():
            shutil.rmtree(net_dir, ignore_errors=True)
    try:
        await release_logos(db, leftovers.logo_urls)
    except Exception as e:
        logger.error("NET_PURGE", f"Could not release logos {sorted(leftovers.logo_urls)}: {e}")


async def _broadcast_deleted(net_id: int, template_id: Optional[int]) -> None:
    """net_deleted to everyone viewing the net, so their page leaves it."""
    try:
        from app.main import manager
        await manager.broadcast({
            "type": "net_deleted",
            "data": {"net_id": net_id, "template_id": template_id},
        }, net_id)
    except Exception as e:
        logger.error("NET_PURGE", f"Could not announce deletion of net {net_id}: {e}")


async def delete_table_rows(db: AsyncSession, table, ids: Set[int]) -> Dict[str, Set[int]]:
    """Delete these rows of *table* and everything that belongs to them,
    without committing. Returns what was deleted, per table. A team's purge
    (teams/deletion.py) uses it, so it follows the same rules as a net's."""
    deleted: Dict[str, Set[int]] = {}
    await _delete_rows(db, table, ids, deleted)
    _forget_deleted(db, deleted)
    return deleted


async def delete_net_rows(db: AsyncSession, net_id: int, force_delete: bool = False) -> Dict[str, Set[int]]:
    """Delete one net and every row that belongs to it, without committing.
    Returns what was deleted, per table. *force_delete* (demo nets) also
    deletes the FORCE_DELETE rows, such as traffic filed on the net."""
    deleted: Dict[str, Set[int]] = {}
    await _delete_rows(db, Net.__table__, {net_id}, deleted, force_delete)
    _forget_deleted(db, deleted)
    return deleted


async def purge_net(db: AsyncSession, net: Net, actor: Optional[User], reason: str) -> bool:
    """Delete *net* and everything that belongs to it, commit, remove its
    files, and tell anyone viewing it (WebSocket net_deleted).

    reason: "manual" (DELETE /nets/{id}), "closed" (Close and delete on a
    demo net), "expired" or "abandoned" (the scheduler's expiry job, which
    passes no actor). Logged as net.deleted with the net's status.

    False, with nothing deleted, when the net was closed, reopened or
    otherwise moved on since *net* was read (services/net_claim.py)."""
    if not await claim_net(db, net):
        await db.commit()  # nothing changed; lets go of the database
        return False
    net_id, template_id = net.id, net.template_id
    details = {"status": net.status.value if net.status else None, "reason": reason}
    if net.is_demo:
        details["demo"] = True
    record_net_event(db, "net.deleted", actor, net, details=details)
    leftovers = await _collect_leftovers(db, [net_id], [])
    await delete_net_rows(db, net_id, force_delete=bool(net.is_demo))
    await db.commit()
    await _clean_up_files(db, leftovers)
    await _broadcast_deleted(net_id, template_id)
    return True


async def purge_template(db: AsyncSession, template: NetTemplate, actor: Optional[User], reason: str) -> None:
    """Delete a schedule and everything that belongs to it, including every
    net made from it, and commit. Used for demo schedules only: a real
    schedule's delete (DELETE /templates/{id}) keeps its nets' history."""
    template_id = template.id
    net_ids = (await db.execute(select(Net.id).where(Net.template_id == template_id))).scalars().all()
    details = {"reason": reason, "nets": len(net_ids)}
    if template.schedule_type == "demo":
        details["demo"] = True
    record_schedule_event(db, "schedule.deleted", actor, template, details=details)
    leftovers = await _collect_leftovers(db, net_ids, [template.logo_url])
    deleted: Dict[str, Set[int]] = {}
    await _delete_rows(db, NetTemplate.__table__, {template_id}, deleted,
                       force_delete=template.schedule_type == "demo")
    _forget_deleted(db, deleted)
    await db.commit()
    await _clean_up_files(db, leftovers)
    for net_id in net_ids:
        await _broadcast_deleted(net_id, template_id)
