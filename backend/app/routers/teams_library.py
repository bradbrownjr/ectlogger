"""The library: shared references, and each team's own library (TEAM-ACTIVATION-CALLOUTS.md 5.18).

Shared references are links to public documents outside ECTLogger. Anyone,
signed out included, reads them; only a site admin in admin mode adds,
changes or retires one, and each of those is in the site activity log.

A team's library holds files, links, Markdown pages, and shared references
the team has pinned. Every read goes through access.may_read_library_item
for each item, and every write through access.may_edit_library under the
team's write lock. An item that the viewer may not read answers 404, the
same as one that does not exist. File bytes are sent only by the download
route here, as an attachment.
"""
import json
from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app import schemas as S
from app.audit import field_changes, record_event
from app.models import (
    LibraryReference, TeamAsset, TeamKitGuide, TeamLibraryFile, TeamLibraryItem, TeamLibraryPageVersion, TeamMemberProfile, TeamMembership, User,
)
from app.routers.teams_core import Db, SignedIn, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import library as L
from app.teams.constants import LIBRARY_CATEGORIES, REFERENCE_CATEGORIES
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import display_callsign, display_name

router = APIRouter()

ITEM_NOT_FOUND = "Library item not found."
REFERENCE_NOT_FOUND = "Shared reference not found."


# ========== SHARED REFERENCES ==========

def _reference_response(ref: LibraryReference) -> S.LibraryReferenceResponse:
    return S.LibraryReferenceResponse(
        id=ref.id, title=ref.title, organization=ref.organization, url=ref.url, category=ref.category,
        edition=ref.edition, published_on=ref.published_on, last_reviewed_on=ref.last_reviewed_on,
        applies_to=json.loads(ref.applies_to or "[]"), description=ref.description, status=ref.status,
        superseded_by_id=ref.superseded_by_id, retired=ref.retired_at is not None, updated_at=ref.updated_at,
        version=ref.version,
    )


def _require_reference_admin(user):
    if not A.may_manage_library_references(user):
        raise HTTPException(403, "Only a site administrator in admin mode can change shared references.")


async def _current_reference(db, reference_id) -> LibraryReference:
    ref = await db.scalar(select(LibraryReference).where(
        LibraryReference.id == reference_id, LibraryReference.retired_at.is_(None)))
    if ref is None:
        raise HTTPException(404, REFERENCE_NOT_FOUND)
    return ref


async def _check_superseding_reference(db, superseded_by_id, reference_id=None):
    if superseded_by_id is None:
        return
    if superseded_by_id == reference_id:
        raise HTTPException(400, "A reference cannot replace itself.")
    await _current_reference(db, superseded_by_id)


@router.get("/library/references", response_model=list[S.LibraryReferenceResponse])
async def list_references(
    db: Db,
    category: Annotated[str | None, Query(max_length=30)] = None,
    applies_to: Annotated[str | None, Query(max_length=30)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    """The shared references that are not retired, by category then title.
    Public, signed out included. `category` keeps one category, `applies_to`
    one tag (constants.REFERENCE_APPLIES_TO), and `q` matches words in the
    title, organization or description, ignoring case."""
    refs = (await db.scalars(select(LibraryReference).where(LibraryReference.retired_at.is_(None)))).all()
    words = (q or "").casefold().split()
    kept = []
    for ref in refs:
        tags = json.loads(ref.applies_to or "[]")
        text = " ".join(filter(None, (ref.title, ref.organization, ref.description))).casefold()
        if category and ref.category != category:
            continue
        if applies_to and applies_to not in tags:
            continue
        if any(word not in text for word in words):
            continue
        kept.append(ref)
    order = {key: i for i, key in enumerate(REFERENCE_CATEGORIES)}
    kept.sort(key=lambda r: (order.get(r.category, len(order)), r.title.casefold(), r.id))
    return [_reference_response(ref) for ref in kept]


@router.post("/library/references", response_model=S.LibraryReferenceResponse, status_code=201)
async def add_reference(data: S.LibraryReferenceCreate, db: Db, user: SignedIn):
    """Add a shared reference. Site admin in admin mode only."""
    _require_reference_admin(user)
    await _check_superseding_reference(db, data.superseded_by_id)
    values = data.model_dump()
    values["applies_to"] = json.dumps(values["applies_to"])
    ref = LibraryReference(**values, created_by_id=user.id, created_at=datetime.now(timezone.utc))
    db.add(ref)
    await db.flush()
    record_event(db, "library.reference_added", user, target_type="library_reference", target_id=ref.id,
                 target_label=ref.title)
    await db.commit()
    return _reference_response(ref)


@router.patch("/library/references/{reference_id}", response_model=S.LibraryReferenceResponse)
async def update_reference(reference_id: int, data: S.LibraryReferenceUpdate, db: Db, user: SignedIn):
    """Change the supplied fields if `version` is still current (409 when
    someone else saved first). Site admin in admin mode only. A retired
    reference is not found."""
    _require_reference_admin(user)
    ref = await _current_reference(db, reference_id)
    check_version(ref, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    if "applies_to" in values:
        values["applies_to"] = json.dumps(values["applies_to"])
    if "superseded_by_id" in values:
        await _check_superseding_reference(db, values["superseded_by_id"], ref.id)
    changes = field_changes(ref, values, values)
    for field, value in values.items():
        setattr(ref, field, value)
    ref.version += 1
    ref.updated_at = datetime.now(timezone.utc)
    ref.updated_by_id = user.id
    if changes:
        # Field names only; the values are public, but the log names what changed.
        record_event(db, "library.reference_changed", user, target_type="library_reference", target_id=ref.id,
                     target_label=ref.title, details={"fields": sorted(changes)})
    await db.commit()
    return _reference_response(ref)


@router.post("/library/references/{reference_id}/retire", response_model=S.LibraryReferenceResponse)
async def retire_reference(reference_id: int, data: S.TeamVersion, db: Db, user: SignedIn):
    """Hide a shared reference from the list and from new pins. The row is
    kept, so the startup seed never adds it back; a team that pinned it
    still shows it, marked retired. Site admin in admin mode only."""
    _require_reference_admin(user)
    ref = await _current_reference(db, reference_id)
    check_version(ref, data.version)
    now = datetime.now(timezone.utc)
    ref.retired_at = now
    ref.updated_at = now
    ref.updated_by_id = user.id
    ref.version += 1
    record_event(db, "library.reference_retired", user, target_type="library_reference", target_id=ref.id,
                 target_label=ref.title)
    await db.commit()
    return _reference_response(ref)


# ========== TEAM LIBRARY: RESPONSES ==========

def _file_summary(row: TeamLibraryFile) -> S.TeamLibraryFileSummary:
    return S.TeamLibraryFileSummary(id=row.id, file_name=row.file_name, content_type=row.content_type,
                                    size=row.size, uploaded_at=row.uploaded_at, is_current=row.is_current)


async def _people(db, team_id, membership_ids):
    """Owner and deputy names, from this team's roster only."""
    ids = {i for i in membership_ids if i is not None}
    if not ids:
        return {}
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamMembership.team_id == team_id, TeamMembership.id.in_(ids))
    )
    return {m.id: S.TeamLibraryPerson(membership_id=m.id, name=display_name(m, u, p), callsign=display_callsign(m, u, p))
            for m, u, p in rows}


async def _item_responses(db, team_id, access, items, model=S.TeamLibraryItemResponse):
    """One response per item, in the order given. The caller has already
    kept only items this viewer may read."""
    ids = [item.id for item in items]
    files = {}
    if ids:
        for row in (await db.scalars(select(TeamLibraryFile).where(
                TeamLibraryFile.item_id.in_(ids), TeamLibraryFile.is_current.is_(True)))).all():
            files[row.item_id] = row
    ref_ids = {item.reference_id for item in items if item.reference_id is not None}
    refs = {}
    if ref_ids:
        refs = {r.id: r for r in (await db.scalars(select(LibraryReference).where(LibraryReference.id.in_(ref_ids)))).all()}
    people = {}
    if A.may_see_library_people(access):
        people = await _people(db, team_id, [i.owner_membership_id for i in items] + [i.deputy_membership_id for i in items])

    linked = set()
    if ids and A.may_edit_library(access):
        linked = set(await db.scalars(select(TeamKitGuide.item_id).where(TeamKitGuide.item_id.in_(ids))))
    responses = []
    for item in items:
        ref = refs.get(item.reference_id)
        file = files.get(item.id)
        responses.append(model(
            id=item.id, kind=item.kind, title=item.title, category=item.category, description=item.description,
            url=item.url, reference=_reference_response(ref) if ref is not None else None, edition=item.edition,
            effective_on=item.effective_on, review_on=item.review_on,
            owner=people.get(item.owner_membership_id), deputy=people.get(item.deputy_membership_id),
            status=item.status, superseded_by_id=item.superseded_by_id, visibility=item.visibility,
            sort_order=item.sort_order, file=_file_summary(file) if file is not None else None,
            created_at=item.created_at, updated_at=item.updated_at, version=item.version,
            actions=A.library_item_actions(access, item, linked=item.id in linked),
        ))
    return responses


def _saved_by(user) -> Optional[str]:
    return (user.callsign or user.name) if user is not None else None


async def _item_detail(db, team_id, access, item) -> S.TeamLibraryItemDetail:
    detail = (await _item_responses(db, team_id, access, [item], S.TeamLibraryItemDetail))[0]
    if A.may_read_kit_guide(access, item):
        kits = await db.execute(select(TeamAsset.id, TeamAsset.name).join(TeamKitGuide, TeamKitGuide.kit_id == TeamAsset.id)
                                .where(TeamAsset.team_id == team_id, TeamKitGuide.item_id == item.id)
                                .order_by(TeamAsset.name, TeamAsset.id))
        detail.guide_kits = [S.TeamAssetRef(id=key, name=name) for key, name in kits]
    if item.kind == "page":
        detail.body = item.body
    if A.may_see_library_history(access):
        if item.kind == "page":
            rows = (await db.execute(
                select(TeamLibraryPageVersion, User).outerjoin(User, User.id == TeamLibraryPageVersion.saved_by_id)
                .where(TeamLibraryPageVersion.item_id == item.id).order_by(TeamLibraryPageVersion.id.desc())
            )).all()
            detail.page_versions = [
                S.TeamLibraryPageVersionSummary(id=v.id, saved_at=v.saved_at, saved_by=_saved_by(u), is_current=i == 0)
                for i, (v, u) in enumerate(rows)]
        if item.kind == "file":
            rows = (await db.execute(
                select(TeamLibraryFile, User).outerjoin(User, User.id == TeamLibraryFile.uploaded_by_id)
                .where(TeamLibraryFile.item_id == item.id).order_by(TeamLibraryFile.id.desc())
            )).all()
            detail.files = [_file_summary(row).model_copy(update={"uploaded_by": _saved_by(u)}) for row, u in rows]
    return detail


def _sort_key(item):
    order = {key: i for i, key in enumerate(LIBRARY_CATEGORIES)}
    return (order.get(item.category, len(order)), item.sort_order, item.title.casefold(), item.id)


async def _team_item(db, team_id, item_id) -> TeamLibraryItem:
    item = await db.scalar(select(TeamLibraryItem).where(TeamLibraryItem.id == item_id, TeamLibraryItem.team_id == team_id))
    if item is None:
        raise HTTPException(404, ITEM_NOT_FOUND)
    return item


async def _readable_item(db, team, access, item_id) -> TeamLibraryItem:
    item = await _team_item(db, team.id, item_id)
    # An item the viewer may not read looks the same as a missing one.
    if not A.may_read_library_item(access, item):
        raise HTTPException(404, ITEM_NOT_FOUND)
    return item


def _about(item, **extra):
    """Team history details for a library change: the item and its title."""
    return {"item_id": item.id, "title": item.title, **extra}


def _page_version(db, item, user):
    db.add(TeamLibraryPageVersion(item_id=item.id, body=item.body or "", saved_by_id=user.id,
                                  saved_at=datetime.now(timezone.utc)))


async def _commit_item(db):
    """Commit, turning the one-pin-per-team rule into a 409 if two editors
    pinned the same reference at once."""
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "This team's library already has that reference.")


# ========== TEAM LIBRARY: READS ==========

@router.get("/{team_id}/library", response_model=S.TeamLibraryList)
async def team_library(team_id: int, db: Db, user: Viewer):
    """The items this viewer may read, by category, then sort_order, then
    title. Each has its current file's name, size and type (file items),
    the pinned reference (reference items), owner and deputy (directory
    viewers only), and `actions`. `may_edit` says whether to offer Add."""
    team, access = await _team_for(db, team_id, user)
    items = (await db.scalars(select(TeamLibraryItem).where(TeamLibraryItem.team_id == team.id))).all()
    readable = sorted((i for i in items if A.may_read_library_item(access, i)), key=_sort_key)
    response = S.TeamLibraryList(items=await _item_responses(db, team.id, access, readable),
                                 may_edit=A.may_edit_library(access))
    if A.note_library_support_read(db, access, user, team, readable, "library"):
        await db.commit()
    return response


@router.get("/{team_id}/library/{item_id}", response_model=S.TeamLibraryItemDetail)
async def team_library_item(team_id: int, item_id: int, db: Db, user: Viewer):
    """One item, with a page's body. Library editors also get the history:
    `page_versions` (no bodies) and `files` (every upload), newest first."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    detail = await _item_detail(db, team.id, access, item)
    # Public pages can still carry a private kit list for a support reader.
    if detail.guide_kits:
        await _support_read(db, access, user, team, "library item and kits", lambda a: A.may_read_kit_guide(a, item))
    elif A.note_library_support_read(db, access, user, team, [item], "library item"):
        await db.commit()
    return detail


@router.get("/{team_id}/library/{item_id}/versions/{version_id}", response_model=S.TeamLibraryPageVersionResponse)
async def team_library_page_version(team_id: int, item_id: int, version_id: int, db: Db, user: Viewer):
    """One saved body of a page. Library editors only."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    if not A.may_see_library_history(access):
        raise HTTPException(403, "Only library editors can see earlier versions.")
    rows = (await db.execute(
        select(TeamLibraryPageVersion, User).outerjoin(User, User.id == TeamLibraryPageVersion.saved_by_id)
        .where(TeamLibraryPageVersion.item_id == item.id).order_by(TeamLibraryPageVersion.id.desc())
    )).all()
    for index, (version, account) in enumerate(rows):
        if version.id == version_id:
            return S.TeamLibraryPageVersionResponse(id=version.id, saved_at=version.saved_at, saved_by=_saved_by(account),
                                                    is_current=index == 0, body=version.body)
    raise HTTPException(404, "Version not found.")


@router.get("/{team_id}/library/{item_id}/files/{file_id}")
async def download_library_file(team_id: int, item_id: int, file_id: int, db: Db, user: Viewer):
    """The file's bytes, as an attachment named as uploaded. The current
    file for anyone who may read the item; a replaced one for library
    editors only. The type is the one stored at upload, and the response
    is never shown inline or cached."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    row = await db.scalar(select(TeamLibraryFile).where(TeamLibraryFile.id == file_id, TeamLibraryFile.item_id == item.id))
    if row is None:
        raise HTTPException(404, "File not found.")
    if not A.may_read_library_file(access, item, row):
        raise HTTPException(403, "Only library editors can download an earlier file.")
    path = L.file_path(team.id, row.stored_name)
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    if A.note_support_read(db, access, user, team, "library file",
                           rule=lambda x: A.may_read_library_file(x, item, row)):
        await db.commit()
    return FileResponse(path, media_type=row.content_type, headers={
        "Content-Disposition": L.content_disposition(row.file_name),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


# ========== TEAM LIBRARY: WRITES ==========

def _parse_file_item(data: str) -> S.TeamLibraryFileItemCreate:
    try:
        return S.TeamLibraryFileItemCreate.model_validate_json(data)
    except ValidationError as exc:
        raise HTTPException(422, jsonable_encoder(exc.errors(include_url=False, include_context=False)))


async def create_library_item(db, team, access, user, data: S.TeamLibraryItemCreate):
    """Write an item, first page version and history in the caller's team transaction."""
    if not A.may_edit_library(access):
        raise HTTPException(403, "You do not have permission to edit this library.")
    values = data.model_dump()
    await L.check_item_links(db, team.id, values)
    now = datetime.now(timezone.utc)
    item = TeamLibraryItem(team_id=team.id, **values, created_by_id=user.id, created_at=now)
    db.add(item)
    await db.flush()
    if item.kind == "page":
        _page_version(db, item, user)
    record_team_history(db, team.id, "library.item_added", user, details=_about(item))
    return item


@router.post("/{team_id}/library", response_model=S.TeamLibraryItemDetail, status_code=201)
async def add_library_item(team_id: int, data: S.TeamLibraryItemCreate, db: Db, user: Viewer):
    """Add a link, page or pinned shared reference. Team administrators and
    library editors. A team pins a reference once (409 the second time)."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await create_library_item(db, team, access, user, data)
    await _commit_item(db)
    return await _item_detail(db, team.id, access, item)


@router.post("/{team_id}/library/files", response_model=S.TeamLibraryItemDetail, status_code=201)
async def add_library_file(
    team_id: int, db: Db, user: Viewer,
    file: Annotated[UploadFile, File(description="PDF, office document, text file or image, 20 MB at most")],
    data: Annotated[str, Form(description="The item's fields as JSON (TeamLibraryFileItemCreate)")],
):
    """Upload a file as a new item (multipart: `file` and `data`). Team
    administrators and library editors. 415 for a type not on the list or
    whose content does not match its extension, 413 over 20 MB."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    fields = _parse_file_item(data)
    file_name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, content_type = L.check_upload(file_name, content)
    values = fields.model_dump()
    await L.check_item_links(db, team.id, values)

    pending = L.PendingFile(team.id, ext, content)
    try:
        item = TeamLibraryItem(team_id=team.id, kind="file", **values, created_by_id=user.id,
                               created_at=datetime.now(timezone.utc))
        db.add(item)
        await db.flush()
        db.add(L.file_row(item.id, file_name, content_type, pending, user))
        record_team_history(db, team.id, "library.item_added", user, details=_about(item))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    return await _item_detail(db, team.id, access, item)


@router.patch("/{team_id}/library/{item_id}", response_model=S.TeamLibraryItemDetail)
async def update_library_item(team_id: int, item_id: int, data: S.TeamLibraryItemUpdate, db: Db, user: Viewer):
    """Change the supplied fields if `version` is current (409 otherwise).
    A changed page body is kept as a new page version."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    own = {"url": "link", "body": "page", "reference_id": "reference"}
    for field, kind in own.items():
        if field in values and item.kind != kind:
            raise HTTPException(400, f"A {item.kind} item has no {field.replace('_id', '').replace('_', ' ')}.")
    await L.check_item_links(db, team.id, values, item_id=item.id)

    changes = field_changes(item, values, values)
    for field, value in values.items():
        setattr(item, field, value)
    item.version += 1
    item.updated_at = datetime.now(timezone.utc)
    item.updated_by_id = user.id
    if "body" in changes:
        _page_version(db, item, user)
    if changes:
        record_team_history(db, team.id, "library.item_changed", user, details=_about(item, fields=sorted(changes)))
    await _commit_item(db)
    return await _item_detail(db, team.id, access, item)


@router.post("/{team_id}/library/{item_id}/file", response_model=S.TeamLibraryItemDetail)
async def replace_library_file(
    team_id: int, item_id: int, db: Db, user: Viewer,
    file: Annotated[UploadFile, File(description="PDF, office document, text file or image, 20 MB at most")],
    version: Annotated[int, Form(ge=1, description="The item's version")],
):
    """Replace a file item's file (multipart: `file` and `version`). The
    earlier file is kept as history for library editors."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, version)
    if item.kind != "file":
        raise HTTPException(400, "Only a file item has a file to replace.")
    file_name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, content_type = L.check_upload(file_name, content)

    pending = L.PendingFile(team.id, ext, content)
    try:
        await db.execute(update(TeamLibraryFile).where(TeamLibraryFile.item_id == item.id)
                         .values(is_current=False))
        db.add(L.file_row(item.id, file_name, content_type, pending, user))
        item.version += 1
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
        record_team_history(db, team.id, "library.file_replaced", user, details=_about(item))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    return await _item_detail(db, team.id, access, item)


@router.delete("/{team_id}/library/{item_id}", status_code=204)
async def delete_library_item(team_id: int, item_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Remove an item, its files and its page versions (`version` in the
    body, as other Teams deletes take it). The files are deleted from disk
    only after the removal commits."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, data.version)
    linked = await db.scalar(select(TeamKitGuide.id).where(TeamKitGuide.item_id == item.id))
    if not A.may_remove_library_item(access, linked is not None):
        raise HTTPException(409, "Unlink this guide from its kits before deleting it.")
    stored = (await db.scalars(select(TeamLibraryFile.stored_name).where(TeamLibraryFile.item_id == item.id))).all()
    paths = [L.file_path(team.id, name) for name in stored]

    # SQLite here enforces no foreign key, so clear and delete the dependents by hand.
    await db.execute(update(TeamLibraryItem).where(TeamLibraryItem.superseded_by_id == item.id)
                     .values(superseded_by_id=None))
    await db.execute(delete(TeamLibraryPageVersion).where(TeamLibraryPageVersion.item_id == item.id))
    await db.execute(delete(TeamLibraryFile).where(TeamLibraryFile.item_id == item.id))
    record_team_history(db, team.id, "library.item_removed", user, details=_about(item))
    await db.delete(item)
    await db.commit()
    L.remove_files(paths)
    return Response(status_code=204)
