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

A change to an adopted page's text or an adopted item's file is a draft
beside it (app/teams/library_versions.py). Only the item's `draft`,
`has_draft` and `earlier` fields and the adopted/{version_id} route carry
anything but the version in force, and only to library editors.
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
    LibraryReference, TeamAsset, TeamKitGuide, TeamLibraryFile, TeamLibraryItem, TeamLibraryPageVersion, TeamLibraryVersion,
    TeamMemberProfile, TeamMembership, TeamOpenAction, User,
)
from app.routers.teams_core import Db, SignedIn, Viewer, _support_read, _team_for
from app.teams import access as A
from app.teams import library as L
from app.teams import library_versions as V
from app.teams.constants import LIBRARY_CATEGORIES, REFERENCE_CATEGORIES, TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.members import check_version, load_member, load_team_targets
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


async def _people(db, team_id, membership_ids, access):
    """Owner and deputy names, from this team's roster only. One who is not a
    teammate (they left since) is named only to those who read the whole roster."""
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
            for m, u, p in rows if m.stage in TEAMMATE_STAGES or A.may_see_full_roster(access)}


def _adoption(access, row, model=S.TeamLibraryAdoption, **extra):
    """A version's number and who agreed to it, as this viewer may read them."""
    return model(version_id=row.id, number=row.number, adopted_at=row.adopted_at, effective_on=row.effective_on,
                 approved_by=row.approved_by if A.may_see_library_approval(access) else None,
                 adopted_by=row.adopted_by_label if A.may_see_library_people(access) else None, **extra)


async def _version_facts(db, item_ids):
    """({item id: its version in force}, the items with a draft), without any
    page's text."""
    if not item_ids:
        return {}, set()
    v = TeamLibraryVersion
    rows = (await db.execute(
        select(v.id, v.item_id, v.number, v.state, v.adopted_at, v.effective_on, v.approved_by, v.adopted_by_label)
        .where(v.item_id.in_(item_ids), v.state.in_(("adopted", "draft"))))).all()
    return {row.item_id: row for row in rows if row.state == "adopted"}, {row.item_id for row in rows if row.state == "draft"}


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
        people = await _people(db, team_id, [i.owner_membership_id for i in items] + [i.deputy_membership_id for i in items],
                               access)
    # The item that replaced one, only when the viewer may read it: a staff item is not hinted at.
    replaced_by = {item.superseded_by_id for item in items if item.superseded_by_id is not None}
    if replaced_by:
        found = await db.scalars(select(TeamLibraryItem).where(
            TeamLibraryItem.team_id == team_id, TeamLibraryItem.id.in_(replaced_by)))
        replaced_by = {row.id for row in found if A.may_read_library_item(access, row)}

    linked = set()
    if ids and A.may_edit_library(access):
        linked = set(await db.scalars(select(TeamKitGuide.item_id).where(TeamKitGuide.item_id.in_(ids))))
    adopted, drafted = await _version_facts(db, ids)
    editor = A.may_see_library_drafts(access)
    # The viewer's own confirmations, never anyone else's.
    asked = [item for item in items if A.may_confirm_library_item(access, item)]
    own = await V.confirmations_of(db, asked, access.membership_id) if asked else {}
    responses = []
    for item in items:
        ref = refs.get(item.reference_id)
        file = files.get(item.id)
        confirmed, number = own.get(item.id, {}).get(access.membership_id, (None, None))
        responses.append(model(
            id=item.id, kind=item.kind, title=item.title, category=item.category, description=item.description,
            url=item.url, reference=_reference_response(ref) if ref is not None else None, edition=item.edition,
            effective_on=item.effective_on, review_on=item.review_on,
            owner=people.get(item.owner_membership_id), deputy=people.get(item.deputy_membership_id),
            status=item.status,
            superseded_by_id=item.superseded_by_id if item.superseded_by_id in replaced_by else None, visibility=item.visibility,
            sort_order=item.sort_order, file=_file_summary(file) if file is not None else None,
            adoption=_adoption(access, adopted[item.id]) if item.id in adopted else None,
            has_draft=item.id in drafted if editor else None,
            confirm_requested=item.confirm_requested if editor else None,
            confirmation=S.TeamLibraryOwnConfirmation(
                confirmed_at=confirmed.confirmed_at if confirmed is not None else None, number=number,
                recorded_by=confirmed.recorded_by_label if confirmed is not None else None) if item in asked else None,
            created_at=item.created_at, updated_at=item.updated_at,
            # Saving a draft moves it, so only those who may see drafts are sent it. Only a change needs it.
            version=item.version if editor else None,
            actions=dict(A.library_item_actions(access, item, linked=item.id in linked),
                         adopt=A.may_adopt_library_item(access, item, item.id in drafted)),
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
    draft = await V.draft_of(db, item) if A.may_see_library_drafts(access) else None
    if draft is not None:
        file = await db.get(TeamLibraryFile, draft.file_id) if draft.file_id is not None else None
        detail.draft = S.TeamLibraryDraft(number=draft.number, body=draft.body, updated_at=draft.updated_at,
                                          updated_by=draft.updated_by_label,
                                          file=_file_summary(file) if file is not None else None)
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
            # The draft's file is on the draft, not in the history.
            waiting = draft.file_id if draft is not None else None
            detail.files = [_file_summary(row).model_copy(update={"uploaded_by": _saved_by(u)})
                            for row, u in rows if row.id != waiting]
        replaced = (await V.versions_of(db, [item.id], states=("replaced",))).get(item.id, [])
        by_id = {file.id: file for file in detail.files or []}
        detail.earlier = [_adoption(access, row, S.TeamLibraryEarlierVersion, file=by_id.get(row.file_id))
                          for row in replaced]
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


@router.get("/{team_id}/library/{item_id}/adopted/{version_id}", response_model=S.TeamLibraryAdoptedText)
async def team_library_adopted_version(team_id: int, item_id: int, version_id: int, db: Db, user: Viewer):
    """An adopted version of a page, as it was adopted. Library editors only."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    if not A.may_see_library_history(access):
        raise HTTPException(403, "Only library editors can see earlier versions.")
    row = await db.get(TeamLibraryVersion, version_id)
    if row is None or row.item_id != item.id or row.state == "draft" or item.kind != "page":
        raise HTTPException(404, "Version not found.")
    return _adoption(access, row, S.TeamLibraryAdoptedText, body=row.body or "")


@router.get("/{team_id}/library/{item_id}/files/{file_id}")
async def download_library_file(team_id: int, item_id: int, file_id: int, db: Db, user: Viewer):
    """The file's bytes, as an attachment named as uploaded. The current
    file for anyone who may read the item; a replaced one, or the draft
    waiting to replace it, for library editors only. The type is the one
    stored at upload, and the response is never shown inline or cached."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    row = await db.scalar(select(TeamLibraryFile).where(TeamLibraryFile.id == file_id, TeamLibraryFile.item_id == item.id))
    if row is None:
        raise HTTPException(404, "File not found.")
    draft = await V.draft_of(db, item)
    is_draft = draft is not None and draft.file_id == row.id
    if is_draft and not A.may_read_library_file(access, item, row, is_draft=True):
        raise HTTPException(404, "File not found.")  # nobody else is told there is a draft
    if not A.may_read_library_file(access, item, row, is_draft=is_draft):
        raise HTTPException(403, "Only library editors can download an earlier file.")
    path = L.file_path(team.id, row.stored_name)
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    if A.note_support_read(db, access, user, team, "library file",
                           rule=lambda x: A.may_read_library_file(x, item, row, is_draft=is_draft)):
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
    status = values.pop("status")
    item = TeamLibraryItem(team_id=team.id, **values, status="draft", created_by_id=user.id, created_at=now)
    db.add(item)
    await db.flush()
    if item.kind == "page":
        _page_version(db, item, user)
    await V.change_status(db, item, status, user)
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

    pending = await L.store_file(db, team.id, ext, content)
    try:
        status = values.pop("status")
        item = TeamLibraryItem(team_id=team.id, kind="file", **values, status="draft", created_by_id=user.id,
                               created_at=datetime.now(timezone.utc))
        db.add(item)
        await db.flush()
        db.add(L.file_row(item.id, file_name, content_type, pending, user))
        await db.flush()
        await V.change_status(db, item, status, user)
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
    A new body for a draft item is kept as a new page version. For an item in
    force it is saved as the draft beside it: `body` still answers what is in
    force, and `draft` what waits. The other fields apply at once. Making a
    page or file adopted here records who and when; adopt also takes who
    approved it."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, data.version)
    values = data.model_dump(exclude_unset=True, exclude={"version"})
    own = {"url": "link", "body": "page", "reference_id": "reference"}
    for field, kind in own.items():
        if field in values and item.kind != kind:
            raise HTTPException(400, f"A {item.kind} item has no {field.replace('_id', '').replace('_', ' ')}.")
    await L.check_item_links(db, team.id, values, item)

    # Taken before the status moves: a body sent with "adopted" on a draft item is what is adopted.
    body = values.pop("body", None)
    status = values.pop("status", item.status)
    direct = body is not None and (not V.in_force(item) or status == "draft")
    if direct:
        values["body"] = body
    ask = values.pop("confirm_requested", item.confirm_requested)
    compared = {**values, "status": status, "confirm_requested": ask}
    changes = field_changes(item, compared, compared)
    if V.in_force(item) and status == "draft":
        await V.change_status(db, item, status, user)
    for field, value in values.items():
        setattr(item, field, value)
    await db.flush()
    await V.change_status(db, item, status, user)
    if "effective_on" in changes:
        # A correction to the date of what is in force; the draft gets its own when adopted.
        await db.execute(update(TeamLibraryVersion).where(
            TeamLibraryVersion.item_id == item.id, TeamLibraryVersion.state == "adopted")
            .values(effective_on=item.effective_on))
    await V.ask_to_confirm(db, item, ask)
    drafted = body is not None and not direct and await V.save_page_draft(db, item, body, user)
    item.version += 1
    if changes or not drafted:
        # Members see when an item was updated, so a saved draft leaves it alone.
        item.updated_at = datetime.now(timezone.utc)
        item.updated_by_id = user.id
    if "body" in changes:
        _page_version(db, item, user)
    if changes:
        record_team_history(db, team.id, "library.item_changed", user, details=_about(item, fields=sorted(changes)))
    if drafted:
        record_team_history(db, team.id, "library.draft_saved", user, details=_about(item))
    await _commit_item(db)
    return await _item_detail(db, team.id, access, item)


@router.post("/{team_id}/library/{item_id}/file", response_model=S.TeamLibraryItemDetail)
async def replace_library_file(
    team_id: int, item_id: int, db: Db, user: Viewer,
    file: Annotated[UploadFile, File(description="PDF, office document, text file or image, 20 MB at most")],
    version: Annotated[int, Form(ge=1, description="The item's version")],
):
    """Replace a file item's file (multipart: `file` and `version`). On a
    draft item the earlier file is kept as history for library editors. On an
    item in force the new file waits as the draft beside it, in place of any
    draft file there."""
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, version)
    if item.kind != "file":
        raise HTTPException(400, "Only a file item has a file to replace.")
    file_name = L.clean_file_name(file.filename)
    content = await L.read_upload(file)
    ext, content_type = L.check_upload(file_name, content)

    pending = await L.store_file(db, team.id, ext, content)
    dropped = []
    try:
        row = L.file_row(item.id, file_name, content_type, pending, user)
        if V.in_force(item):
            dropped = await V.save_file_draft(db, item, row, user)
        else:
            await db.execute(update(TeamLibraryFile).where(TeamLibraryFile.item_id == item.id)
                             .values(is_current=False))
            db.add(row)
            item.updated_at = datetime.now(timezone.utc)
            item.updated_by_id = user.id
        item.version += 1
        record_team_history(db, team.id, "library.draft_saved" if V.in_force(item) else "library.file_replaced", user,
                            details=_about(item))
        await db.commit()
    except BaseException:
        pending.discard()
        raise
    pending.keep()
    L.remove_files(dropped)
    return await _item_detail(db, team.id, access, item)


# ========== TEAM LIBRARY: ADOPT OR DISCARD A DRAFT ==========

async def _versioned_item(db, team_id, item_id, user, version):
    team, access = await _team_for(db, team_id, user, A.may_edit_library, write=True)
    item = await _team_item(db, team.id, item_id)
    check_version(item, version)
    if item.kind not in V.VERSIONED_KINDS:
        raise HTTPException(400, "Only a page or file has versions.")
    return team, access, item


@router.post("/{team_id}/library/{item_id}/adopt", response_model=S.TeamLibraryItemDetail)
async def adopt_library_item(team_id: int, item_id: int, data: S.TeamLibraryAdopt, db: Db, user: Viewer):
    """Put the draft in force: the one beside the adopted version, or an item
    never adopted. Members read it from now on, and the version it replaces
    stays readable by library editors. A left-out effective date keeps the
    item's own on a first adoption, and is not recorded otherwise."""
    team, access, item = await _versioned_item(db, team_id, item_id, user, data.version)
    if item.status == "adopted" and await V.draft_of(db, item) is None:
        raise HTTPException(409, V.NO_DRAFT)
    keep = item.status == "draft" and "effective_on" not in data.model_fields_set
    row = await V.adopt(db, item, user, approved_by=data.approved_by, ask_again=data.ask_again,
                        effective_on=item.effective_on if keep else data.effective_on)
    item.version += 1
    item.updated_at = datetime.now(timezone.utc)
    item.updated_by_id = user.id
    record_team_history(db, team.id, "library.adopted", user, details=_about(item, number=row.number))
    await db.commit()
    return await _item_detail(db, team.id, access, item)


@router.delete("/{team_id}/library/{item_id}/draft", response_model=S.TeamLibraryItemDetail)
async def discard_library_draft(team_id: int, item_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Delete the draft beside an adopted page or file. What is in force is untouched."""
    team, access, item = await _versioned_item(db, team_id, item_id, user, data.version)
    paths = await V.discard_draft(db, item)
    item.version += 1
    record_team_history(db, team.id, "library.draft_discarded", user, details=_about(item))
    await db.commit()
    L.remove_files(paths)
    return await _item_detail(db, team.id, access, item)


# ========== TEAM LIBRARY: READ AND UNDERSTOOD ==========

@router.post("/{team_id}/library/{item_id}/confirm", response_model=S.TeamLibraryItemDetail)
async def confirm_library_item(team_id: int, item_id: int, data: S.TeamLibraryConfirm, db: Db, user: Viewer):
    """The signed-in member has read this version and understood it. 409 when
    a newer version has been adopted since they opened it."""
    team, access = await _team_for(db, team_id, user, write=True)
    item = await _readable_item(db, team, access, item_id)
    if not A.may_confirm_library_item(access, item):
        raise HTTPException(403, "This item isn't asking you to confirm that you have read it.")
    await V.confirm(db, item, access.membership_id, data.version_id)
    await db.commit()
    return await _item_detail(db, team.id, access, item)


async def _confirmations(db, team_id, access, item) -> S.TeamLibraryConfirmations:
    version = await V.adopted_of(db, item)
    given = (await V.confirmations_of(db, [item])).get(item.id, {})
    people = []
    for member, account, profile, target, *_ in (await load_team_targets(db, team_id)).values():
        if member.stage not in TEAMMATE_STAGES:
            continue
        row, number = given.get(member.id, (None, None))
        people.append(S.TeamLibraryConfirmationPerson(
            member=S.TeamLibraryPerson(membership_id=member.id, name=display_name(member, account, profile),
                                       callsign=display_callsign(member, account, profile)),
            confirmed_at=row.confirmed_at if row is not None else None, number=number,
            recorded_by=row.recorded_by_label if row is not None else None,
            may_record=row is None and A.may_record_library_confirmation(access, item, target, member.user_id is not None)))
    people.sort(key=lambda p: (p.confirmed_at is not None, (p.member.name or p.member.callsign or "").casefold(),
                               p.member.membership_id))
    confirmed = sum(p.confirmed_at is not None for p in people)
    return S.TeamLibraryConfirmations(version_id=version.id, number=version.number, confirmed=confirmed,
                                      not_confirmed=len(people) - confirmed,
                                      people=people if A.may_see_library_people(access) else None)


@router.get("/{team_id}/library/{item_id}/confirmations", response_model=S.TeamLibraryConfirmations)
async def library_confirmations(team_id: int, item_id: int, db: Db, user: Viewer):
    """Which teammates have confirmed reading an item, those who haven't
    first. Staff only, while the item is asking."""
    team, access = await _team_for(db, team_id, user)
    item = await _readable_item(db, team, access, item_id)
    if not A.may_see_library_confirmations(access, item):
        raise HTTPException(403, "Only team staff can see who has read this, while the team is being asked.")
    return await _confirmations(db, team.id, access, item)


@router.post("/{team_id}/library/{item_id}/confirmations/{membership_id}", response_model=S.TeamLibraryConfirmations)
async def record_library_confirmation(team_id: int, item_id: int, membership_id: int, data: S.TeamLibraryConfirm,
                                      db: Db, user: Viewer):
    """Staff write down that a member with no account has read the version in
    force. The row names who recorded it."""
    team, access = await _team_for(db, team_id, user, write=True)
    item = await _readable_item(db, team, access, item_id)
    if not A.may_see_library_confirmations(access, item):
        raise HTTPException(403, "Only team staff can record this, while the team is being asked.")
    member, _, _, target = await load_member(db, team.id, membership_id, access)
    if not A.may_record_library_confirmation(access, item, target, member.user_id is not None):
        raise HTTPException(403, "Members with an account confirm this themselves.")
    if await V.confirm(db, item, member.id, data.version_id, recorded_by=user):
        record_team_history(db, team.id, "library.confirmation_recorded", user, member, details=_about(item))
    await db.commit()
    return await _confirmations(db, team.id, access, item)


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
    await db.execute(update(TeamOpenAction).where(TeamOpenAction.library_item_id == item.id)
                     .values(library_item_id=None))
    await V.delete_versions(db, item)
    await db.execute(delete(TeamLibraryPageVersion).where(TeamLibraryPageVersion.item_id == item.id))
    await db.execute(delete(TeamLibraryFile).where(TeamLibraryFile.item_id == item.id))
    record_team_history(db, team.id, "library.item_removed", user, details=_about(item))
    await db.delete(item)
    await db.commit()
    L.remove_files(paths)
    return Response(status_code=204)
