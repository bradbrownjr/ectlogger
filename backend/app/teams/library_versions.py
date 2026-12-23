"""Adopted versions of a team's library pages and files, and who has read them
(TEAM-ACTIVATION-CALLOUTS.md 5.18).

What is in force is on the item itself: TeamLibraryItem.body for a page, the
is_current TeamLibraryFile for a file. Every reader (the page, the download, a
kit guide and its print, the background check form) reads those, so none of
them can show a draft. A change to an item in force is written only to its
TeamLibraryVersion in state "draft", and reaches the item in adopt().

- An item in status "draft" was never adopted, or was taken out of use. Its
  text is on the item, only library editors read it, and it is changed in
  place, as before versions existed.
- An item in any other status has one version in state "adopted".
- Links and pinned references have no versions.
- A superseded item keeps its last version. Mark it adopted to change it.
- A draft never moves item.updated_at, which members see.

Asking teammates to confirm they have read an item is a switch on the item.
confirm_from_number says which confirmations still count: those of that
version or a later one. Turning the switch on, or adopting with "ask again",
moves it to the version in force. A confirmation is not training: nothing
else reads it and nothing waits for it.

Who may do what is access.py; the caller holds the team's write lock.
"""
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update

from app.models import (
    TeamLibraryConfirmation, TeamLibraryFile, TeamLibraryItem, TeamLibraryPageVersion, TeamLibraryVersion,
)
from app.teams import access as A
from app.teams import library as L
from app.teams.people import account_label

VERSIONED_KINDS = ("page", "file")
NO_DRAFT = "This item has no draft. Reload to see the version in force."
DRAFT_WAITING = "Adopt or discard the draft before changing the status."
REPLACED = "This item has been replaced. Mark it adopted before changing its text or file."
NEWER = "A newer version has been adopted. Reload to read it."


def now():
    return datetime.now(timezone.utc)


def in_force(item) -> bool:
    """Members may be relying on this page or file, so a change to it is a draft."""
    return item.kind in VERSIONED_KINDS and item.status != "draft"


# ========== READS ==========

async def versions_of(db, item_ids: Iterable[int], *, states=None) -> Dict[int, List[TeamLibraryVersion]]:
    """{item id: its versions, newest first}."""
    query = select(TeamLibraryVersion).where(TeamLibraryVersion.item_id.in_(list(item_ids)))
    if states is not None:
        query = query.where(TeamLibraryVersion.state.in_(states))
    found: Dict[int, List[TeamLibraryVersion]] = {}
    for row in await db.scalars(query.order_by(TeamLibraryVersion.number.desc())):
        found.setdefault(row.item_id, []).append(row)
    return found


async def _in_state(db, item, state) -> Optional[TeamLibraryVersion]:
    return await db.scalar(select(TeamLibraryVersion).where(
        TeamLibraryVersion.item_id == item.id, TeamLibraryVersion.state == state))


async def draft_of(db, item) -> Optional[TeamLibraryVersion]:
    return await _in_state(db, item, "draft")


async def adopted_of(db, item) -> Optional[TeamLibraryVersion]:
    return await _in_state(db, item, "adopted")


async def current_file(db, item) -> Optional[TeamLibraryFile]:
    return await db.scalar(select(TeamLibraryFile).where(
        TeamLibraryFile.item_id == item.id, TeamLibraryFile.is_current.is_(True)))


# ========== VERSIONS ==========

async def _new_version(db, item, state, user) -> TeamLibraryVersion:
    last = await db.scalar(select(func.max(TeamLibraryVersion.number)).where(TeamLibraryVersion.item_id == item.id))
    row = TeamLibraryVersion(item_id=item.id, number=(last or 0) + 1, state=state)
    _touch(row, user)
    db.add(row)
    return row


def _touch(row, user):
    row.updated_at = now()
    if user is not None:
        row.updated_by_id, row.updated_by_label = user.id, account_label(user)


async def _adopt_as_it_stands(db, item, user) -> TeamLibraryVersion:
    """A version in force from what the item holds now: its first adoption, or
    one after it was taken back to draft. user None: adopted before versions
    were kept, so who and when stay blank."""
    row = await _new_version(db, item, "adopted", user)
    if item.kind == "page":
        row.body = item.body or ""
    else:
        file = await current_file(db, item)
        row.file_id = file.id if file is not None else None
    row.effective_on = item.effective_on
    if user is not None:
        row.adopted_at, row.adopted_by_id, row.adopted_by_label = now(), user.id, account_label(user)
    await db.flush()
    return row


async def _ensure_adopted(db, item) -> TeamLibraryVersion:
    """The version in force. Revision 0040 made one for every item; this
    covers a row written without one, so its text is kept when it is replaced."""
    return await adopted_of(db, item) or await _adopt_as_it_stands(db, item, None)


async def change_status(db, item, status, user) -> None:
    """Set the item's status and keep its versions in step. Refused while a
    draft waits: the draft belongs to the version it would replace."""
    if status == item.status:
        return
    was_in_force = in_force(item)
    if was_in_force and await draft_of(db, item) is not None:
        raise HTTPException(409, DRAFT_WAITING)
    item.status = status
    if in_force(item) and not was_in_force:
        await _adopt_as_it_stands(db, item, user)
    elif was_in_force and not in_force(item):
        await db.execute(update(TeamLibraryVersion).where(
            TeamLibraryVersion.item_id == item.id, TeamLibraryVersion.state == "adopted").values(state="replaced"))
        await db.flush()


async def _open_draft(db, item, user) -> TeamLibraryVersion:
    if item.status == "superseded":
        raise HTTPException(409, REPLACED)
    draft = await draft_of(db, item)
    if draft is None:
        await _ensure_adopted(db, item)
        draft = await _new_version(db, item, "draft", user)
    _touch(draft, user)
    return draft


async def save_page_draft(db, item, body, user) -> bool:
    """Write the text beside the page in force. False when it says nothing new."""
    draft = await draft_of(db, item)
    if body == (draft.body if draft is not None else item.body):
        return False
    draft = await _open_draft(db, item, user)
    draft.body = body
    await db.flush()
    return True


async def save_file_draft(db, item, file: TeamLibraryFile, user) -> List:
    """Put an uploaded file beside the one in force. Returns the paths of the
    draft file it takes the place of, to unlink after the commit."""
    draft = await _open_draft(db, item, user)
    before = draft.file_id
    file.is_current = False
    db.add(file)
    await db.flush()
    draft.file_id = file.id
    await db.flush()
    return await _drop_file(db, item, before)


async def _drop_file(db, item, file_id) -> List:
    """Delete a discarded draft's file row. A file any version still names, or
    the one in force, is kept: earlier versions stay readable."""
    if file_id is None:
        return []
    file = await db.get(TeamLibraryFile, file_id)
    if file is None or file.item_id != item.id or file.is_current:
        return []
    if await db.scalar(select(TeamLibraryVersion.id).where(TeamLibraryVersion.file_id == file_id).limit(1)) is not None:
        return []
    path = L.file_path(item.team_id, file.stored_name)
    await db.delete(file)
    await db.flush()
    return [path]


async def adopt(db, item, user, *, approved_by, effective_on, ask_again) -> TeamLibraryVersion:
    """Put the draft in force: the one beside the adopted version, or the item
    itself when it was never adopted."""
    if item.status == "superseded":
        raise HTTPException(409, REPLACED)
    if item.status == "draft":
        item.effective_on = effective_on
        await change_status(db, item, "adopted", user)
        row = await adopted_of(db, item)
    else:
        row = await draft_of(db, item)
        if row is None:
            raise HTTPException(409, NO_DRAFT)
        before = await _ensure_adopted(db, item)
        before.state = "replaced"
        await db.flush()  # at most one adopted version, at every moment
        row.state = "adopted"
        row.adopted_at, row.adopted_by_id, row.adopted_by_label = now(), user.id, account_label(user)
        row.effective_on = item.effective_on = effective_on
        if item.kind == "page":
            item.body = row.body
            # The list of saved texts, which a kit guide's print counts.
            db.add(TeamLibraryPageVersion(item_id=item.id, body=row.body or "", saved_by_id=row.updated_by_id,
                                          saved_at=row.adopted_at))
        else:
            await db.execute(update(TeamLibraryFile).where(TeamLibraryFile.item_id == item.id)
                             .values(is_current=TeamLibraryFile.id == row.file_id))
    row.approved_by = approved_by
    if item.confirm_requested and ask_again:
        item.confirm_from_number = row.number
    await db.flush()
    return row


async def discard_draft(db, item) -> List:
    """Delete the draft. Returns the paths to unlink after the commit."""
    draft = await draft_of(db, item)
    if draft is None:
        raise HTTPException(409, NO_DRAFT)
    file_id = draft.file_id
    await db.delete(draft)
    await db.flush()
    return await _drop_file(db, item, file_id)


async def delete_versions(db, item) -> None:
    # Explicit: SQLite does not enforce the ON DELETE CASCADE here.
    versions = select(TeamLibraryVersion.id).where(TeamLibraryVersion.item_id == item.id)
    await db.execute(delete(TeamLibraryConfirmation).where(TeamLibraryConfirmation.version_id.in_(versions))
                     .execution_options(synchronize_session=False))
    await db.execute(delete(TeamLibraryVersion).where(TeamLibraryVersion.item_id == item.id)
                     .execution_options(synchronize_session=False))


# ========== READ AND UNDERSTOOD ==========

async def ask_to_confirm(db, item, ask: bool) -> None:
    """Turn the request on or off. Turning it on asks about the version in
    force; confirmations of that version already given still count."""
    if ask == item.confirm_requested:
        return
    if ask:
        if item.kind not in VERSIONED_KINDS:
            raise HTTPException(400, "Only a page or file can be confirmed as read.")
        if item.status != "adopted" or item.visibility == "staff":
            raise HTTPException(400, "Adopt the item and let all members see it before asking them to read it.")
        version = await _ensure_adopted(db, item)
        item.confirm_from_number = version.number
    item.confirm_requested = ask


async def confirmations_of(db, items, membership_id=None) -> Dict[int, Dict[int, tuple]]:
    """{item id: {membership id: (confirmation, version number)}}, the newest
    of each person's confirmations that still count."""
    asked = {item.id: item.confirm_from_number or 1 for item in items if item.confirm_requested}
    if not asked:
        return {}
    query = (select(TeamLibraryConfirmation, TeamLibraryVersion.item_id, TeamLibraryVersion.number)
             .join(TeamLibraryVersion, TeamLibraryVersion.id == TeamLibraryConfirmation.version_id)
             .where(TeamLibraryVersion.item_id.in_(asked)).order_by(TeamLibraryVersion.number))
    if membership_id is not None:
        query = query.where(TeamLibraryConfirmation.membership_id == membership_id)
    found: Dict[int, Dict[int, tuple]] = {}
    for row, item_id, number in await db.execute(query):
        if number >= asked[item_id]:
            found.setdefault(item_id, {})[row.membership_id] = (row, number)
    return found


async def confirm(db, item, membership_id, version_id, *, recorded_by=None) -> bool:
    """Record that a member read the version in force. False when it is
    already recorded; 409 when the one they read has since been replaced."""
    version = await adopted_of(db, item)
    if version is None or version.id != version_id:
        raise HTTPException(409, NEWER)
    if await db.scalar(select(TeamLibraryConfirmation.id).where(
            TeamLibraryConfirmation.version_id == version.id,
            TeamLibraryConfirmation.membership_id == membership_id)) is not None:
        return False
    db.add(TeamLibraryConfirmation(
        version_id=version.id, membership_id=membership_id, confirmed_at=now(),
        recorded_by_id=recorded_by.id if recorded_by is not None else None,
        recorded_by_label=account_label(recorded_by) if recorded_by is not None else None))
    await db.flush()
    return True


async def own_download(db, access) -> List[dict]:
    """What a member confirmed reading, for "Download my record". An item they
    may no longer read is dated and numbered without its title."""
    rows = await db.execute(
        select(TeamLibraryConfirmation, TeamLibraryVersion.number, TeamLibraryItem)
        .join(TeamLibraryVersion, TeamLibraryVersion.id == TeamLibraryConfirmation.version_id)
        .join(TeamLibraryItem, TeamLibraryItem.id == TeamLibraryVersion.item_id)
        .where(TeamLibraryConfirmation.membership_id == access.membership_id, TeamLibraryItem.team_id == access.team_id)
        .order_by(TeamLibraryConfirmation.id))
    return [dict(title=item.title if A.may_read_library_item(access, item) else None, version=number,
                 confirmed_at=row.confirmed_at, recorded_by=row.recorded_by_label) for row, number, item in rows]
