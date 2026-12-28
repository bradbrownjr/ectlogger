"""The team library's files, checks and responses (TEAM-ACTIVATION-CALLOUTS.md
5.18). Who may read or change an item is app/teams/access.py, never here.

Training certificates (routers/teams_training.py) use the same checks,
limited to CERTIFICATE_TYPES, and the same storage under
DATA_DIR/team_certificates/<team_id>/; who reads them is access.py too.
Ownership documents (routers/teams_ownership.py) do the same under
DATA_DIR/team_ownership_documents/<team_id>/.

Files live at DATA_DIR/team_library/<team_id>/<stored_name>. DATA_DIR is
copied whole into every backup (app/backup/archive.py), so they are backed
up with the database. Nothing mounts that folder as static files: the only
way to the bytes is the download route, after may_read_library_file. The
stored name is random (secrets.token_hex), so it cannot be guessed, and it
never leaves the server.

Writing a file: the bytes go to a hidden temporary name first, and are
renamed to the stored name only after the row that points at them has
committed (PendingFile). A failed request leaves no row and no file.
Every upload is stored through store_file, which refuses one that would
take the team past TEAM_STORAGE_MB.
Deleting: rows go first; files are unlinked after the commit
(remove_files), the same order release_logo uses for logos, so a failed
commit leaves every file where its row says it is.
"""
import hashlib
import io
import os
import re
import secrets
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.backup import paths
from app.config import settings
from app.teams.constants import TEAMMATE_STAGES

# Tests point these at a temporary folder.
LIBRARY_DIR = paths.DATA_DIR / "team_library"
# Training certificates (routers/teams_training.py): the same checks and
# storage, in a folder of their own so the library's never mixes with a
# member's private files. Also under DATA_DIR, so backed up the same way.
CERTIFICATE_DIR = paths.DATA_DIR / "team_certificates"
# Documents on an equipment item's ownership history (a transfer memo, a bill
# of sale; app/teams/ownership.py): the same checks and storage again, a
# folder of its own, also under DATA_DIR so it is backed up with everything else.
MAINTENANCE_DOCUMENT_DIR = paths.DATA_DIR / "team_maintenance_documents"
OWNERSHIP_DOCUMENT_DIR = paths.DATA_DIR / "team_ownership_documents"
# Files on an activity's notes or after-action report (app/teams/activity_records.py).
ACTIVITY_FILE_DIR = paths.DATA_DIR / "team_activity_files"
AFTER_ACTION_DIR = paths.DATA_DIR / "team_after_actions"

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_RECORD_FILES = 10  # files on one maintenance record or one antenna sweep
UPLOAD_REFUSED = "Upload a PDF, office document, text file or image."
_STORED_NAME = re.compile(r"^[0-9a-f]{32}\.(?:[a-z]{2,4}|s[12]p)$")


# ========== WHAT MAY BE UPLOADED ==========
# The extension decides the type, and the file's first bytes must match it.
# The browser's own Content-Type is ignored: it is whatever the sender says.
# Media types are the IANA registrations, as Python's mimetypes table and
# Debian's /etc/mime.types list them (checked 2026-12-09).
#
# Content checks:
# - PDF starts "%PDF-" (ISO 32000-1, 7.5.2 "File Header").
# - PNG starts with its 8-byte signature (PNG specification, 5.2).
# - JPEG starts with the SOI marker FF D8 then a marker byte FF.
# - Word, Excel and PowerPoint (OOXML, ECMA-376 Part 2) are ZIP packages
#   holding [Content_Types].xml and the main part for their kind. Checked
#   against a workbook openpyxl wrote; the docx and pptx part names are
#   from ECMA-376 and were not checked against a real file.
# - OpenDocument (OASIS ODF 1.2 Part 3, 3.3) is a ZIP package whose
#   "mimetype" member holds the document's media type. From the
#   specification; not checked against a real file.
# - txt, csv and md: no NUL byte (a binary file), and not starting with
#   HTML, SVG or XML markup, so a web page renamed .txt is refused too.
# Downloads are always sent as attachments with nosniff (routers/teams_library.py),
# so even a file that passed these checks is never shown in the browser as a page.

_OOXML_PART = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}
_MARKUP = (b"<!doctype", b"<html", b"<head", b"<body", b"<svg", b"<?xml", b"<script", b"<iframe", b"<object")

LIBRARY_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "txt": "text/plain",
    "csv": "text/csv",
    "md": "text/markdown",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}

# IBIS Touchstone 2.1, pp. 3-4, syntax rules 2 and 4:
# https://ibis.org/touchstone_ver2.1/touchstone_ver2_1.pdf
# ASCII network data traditionally uses .sNp, with N the port count.
# Accept one- and two-port exports as text evidence; do not parse measurements.
ALLOWED_TYPES = {**LIBRARY_TYPES, "s1p": "text/plain", "s2p": "text/plain"}
SWEEP_TYPES = {ext: ALLOWED_TYPES[ext] for ext in ("pdf", "png", "jpg", "jpeg", "csv", "txt", "s1p", "s2p")}

# A training certificate: a PDF, or a photo of a paper one (Brad, 2026-12-15).
CERTIFICATE_TYPES = {ext: ALLOWED_TYPES[ext] for ext in ("pdf", "jpg", "jpeg", "png")}
CERTIFICATE_REFUSED = "Upload a PDF, JPG or PNG file."


def _zip_names(data: bytes) -> Optional[zipfile.ZipFile]:
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, ValueError):
        return None


def _content_matches(ext: str, data: bytes) -> bool:
    if ext == "pdf":
        return data.startswith(b"%PDF-")
    if ext == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext in _OOXML_PART:
        package = _zip_names(data)
        if package is None:
            return False
        names = set(package.namelist())
        return "[Content_Types].xml" in names and _OOXML_PART[ext] in names
    if ext in ("odt", "ods", "odp"):
        package = _zip_names(data)
        if package is None:
            return False
        try:
            info = package.getinfo("mimetype")
        except KeyError:
            return False
        # Read only a member this small; never unpack anything else.
        return info.file_size <= 100 and package.read(info).strip() == ALLOWED_TYPES[ext].encode()
    if ext in ("txt", "csv", "md", "s1p", "s2p"):
        if b"\x00" in data:
            return False
        head = data.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
        return not head.startswith(_MARKUP)
    return False


def clean_file_name(name: Optional[str]) -> str:
    """The uploaded name as the download will use it: no folder part, no
    control characters, at most 255 characters with the extension kept."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in unicodedata.normalize("NFC", name) if unicodedata.category(ch)[0] != "C").strip()
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 255 - len(ext) - 1] + "." + ext) if dot and len(ext) <= 10 else name[:255]
    return name


def check_upload(file_name: str, data: bytes, allowed: Optional[dict] = None,
                 refused: str = UPLOAD_REFUSED) -> tuple[str, str]:
    """(extension, content type) for an allowed upload, else refuse it.
    allowed: {extension: content type}, a subset of ALLOWED_TYPES (their
    content checks are the ones above); the library's whole list when None.
    refused: the 415 message naming what may be uploaded."""
    allowed = LIBRARY_TYPES if allowed is None else allowed
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "The file is larger than 20 MB.")
    if not data:
        raise HTTPException(400, "The file is empty.")
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in allowed or ext not in ALLOWED_TYPES or not _content_matches(ext, data):
        raise HTTPException(415, refused)
    return ext, allowed[ext]


async def read_upload(upload) -> bytes:
    """Read at most one byte past the limit, so an oversize file is refused
    without holding all of it."""
    return await upload.read(MAX_FILE_BYTES + 1)


# ========== STORAGE ==========

def file_path(team_id: int, stored_name: str, root: Optional[Path] = None) -> Path:
    """Where a stored file lives. Refuses any name the app did not make.
    root: the folder (CERTIFICATE_DIR for a certificate, OWNERSHIP_DOCUMENT_DIR
    for an ownership document); LIBRARY_DIR when None, read when called so a test's folder applies."""
    if not _STORED_NAME.match(stored_name or ""):
        raise HTTPException(404, "File not found.")
    return (LIBRARY_DIR if root is None else root) / str(int(team_id)) / stored_name


class PendingFile:
    """An upload written to a temporary name, waiting for its row to commit."""

    def __init__(self, team_id: int, ext: str, data: bytes, root: Optional[Path] = None):
        self.stored_name = f"{secrets.token_hex(16)}.{ext}"
        self.size = len(data)
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.final = file_path(team_id, self.stored_name, root)
        self.final.parent.mkdir(parents=True, exist_ok=True)
        self.temp = self.final.with_name(f".{self.stored_name}.part")
        self.temp.write_bytes(data)

    def keep(self) -> None:
        """Call after the commit."""
        os.replace(self.temp, self.final)

    def discard(self) -> None:
        self.temp.unlink(missing_ok=True)


async def stored_bytes(db: AsyncSession, team_id: int) -> int:
    """Everything the team has stored, from the sizes on the rows: library
    files (earlier and draft ones too), certificates, maintenance and sweep
    documents, ownership documents, activity files and incident reports."""
    from app.models import (
        IncidentAfterAction, IncidentAfterActionFile, TeamActivityFile, TeamAntennaSweep, TeamAntennaSweepDocument, TeamAntennaSystem, TeamAsset,
        TeamAssetOwnershipEvent, TeamLibraryFile, TeamLibraryItem, TeamMaintenanceDocument, TeamMaintenanceRecord, TeamMembership,
        TeamTagBoard, TeamTrainingRecord,
    )
    sums = (
        select(func.sum(IncidentAfterActionFile.size)).join(IncidentAfterAction).where(IncidentAfterAction.team_id == team_id),
        select(func.sum(TeamLibraryFile.size)).join(TeamLibraryItem, TeamLibraryItem.id == TeamLibraryFile.item_id)
        .where(TeamLibraryItem.team_id == team_id),
        select(func.sum(TeamTrainingRecord.certificate_size))
        .join(TeamMembership, TeamMembership.id == TeamTrainingRecord.membership_id)
        .where(TeamMembership.team_id == team_id),
        select(func.sum(TeamMaintenanceDocument.size))
        .join(TeamMaintenanceRecord, TeamMaintenanceRecord.id == TeamMaintenanceDocument.record_id)
        .join(TeamAsset, TeamAsset.id == TeamMaintenanceRecord.asset_id).where(TeamAsset.team_id == team_id),
        select(func.sum(TeamAntennaSweepDocument.size))
        .join(TeamAntennaSweep, TeamAntennaSweep.id == TeamAntennaSweepDocument.sweep_id)
        .join(TeamAntennaSystem, TeamAntennaSystem.id == TeamAntennaSweep.system_id)
        .where(TeamAntennaSystem.team_id == team_id),
        select(func.sum(TeamAssetOwnershipEvent.document_size)).where(TeamAssetOwnershipEvent.team_id == team_id),
        select(func.sum(TeamActivityFile.size)).join(TeamTagBoard, TeamTagBoard.id == TeamActivityFile.board_id)
        .where(TeamTagBoard.team_id == team_id),
    )
    row = (await db.execute(select(*(query.scalar_subquery() for query in sums)))).one()
    return sum(int(size or 0) for size in row)


async def store_file(db: AsyncSession, team_id: int, ext: str, data: bytes, root: Optional[Path] = None, *,
                     replacing: int = 0) -> PendingFile:
    """Write a checked upload, or refuse it when the team would pass its
    total. The caller holds the team's write lock, so two uploads can't both
    take the last of the room. replacing: the size of a file this one
    replaces and deletes."""
    limit = settings.team_storage_mb
    if await stored_bytes(db, team_id) - replacing + len(data) > limit * 1024 * 1024:
        raise HTTPException(413, f"This file would take the team past the {limit} MB it can store. Remove files the "
                                 "team no longer needs, or ask the person who runs this site for more room.")
    return PendingFile(team_id, ext, data, root)


async def check_file_count(db: AsyncSession, column, record_id: int, what: str) -> None:
    """Refuse one more file on a record that already has MAX_RECORD_FILES.
    column: the document table's key to that record."""
    if await db.scalar(select(func.count()).where(column == record_id)) >= MAX_RECORD_FILES:
        raise HTTPException(409, f"A {what} holds up to {MAX_RECORD_FILES} files.")


def remove_files(paths_to_remove: Iterable[Path]) -> None:
    """Unlink files whose rows are already committed as gone."""
    for path in paths_to_remove:
        path.unlink(missing_ok=True)


def file_row(item_id: int, file_name: str, content_type: str, pending: PendingFile, user):
    from app.models import TeamLibraryFile
    return TeamLibraryFile(
        item_id=item_id, file_name=file_name, stored_name=pending.stored_name, content_type=content_type,
        size=pending.size, sha256=pending.sha256, uploaded_by_id=user.id, uploaded_at=datetime.now(timezone.utc),
        is_current=True,
    )


def content_disposition(file_name: str) -> str:
    """attachment, with an ASCII fallback name and the real name encoded as
    RFC 6266 section 4.3 / RFC 5987 describe (filename*=UTF-8''...)."""
    from urllib.parse import quote
    fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in file_name) or "download"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(file_name, safe='')}"


# ========== CHECKS ON AN ITEM'S REFERENCES ==========

async def check_item_links(db: AsyncSession, team_id: int, values: dict, item=None) -> None:
    """owner, deputy and superseded_by must belong to this team, and a
    pinned reference must be a shared reference that is not retired. Only
    the keys present in values are checked. A new owner or deputy is a
    teammate: an applicant or a former member gets the answer an unknown id
    does. item: the one being changed, whose present owner may stay."""
    from app.models import LibraryReference, TeamLibraryItem, TeamMembership

    item_id = item.id if item is not None else None
    for key in ("owner_membership_id", "deputy_membership_id"):
        if values.get(key) is not None and (item is None or values[key] != getattr(item, key)):
            found = await db.scalar(select(TeamMembership.id).where(
                TeamMembership.id == values[key], TeamMembership.team_id == team_id,
                TeamMembership.stage.in_(TEAMMATE_STAGES)))
            if found is None:
                raise HTTPException(400, "Choose someone on this team's roster.")
    if values.get("superseded_by_id") is not None:
        if values["superseded_by_id"] == item_id:
            raise HTTPException(400, "An item cannot replace itself.")
        found = await db.scalar(select(TeamLibraryItem.id).where(
            TeamLibraryItem.id == values["superseded_by_id"], TeamLibraryItem.team_id == team_id))
        if found is None:
            raise HTTPException(400, "Choose an item in this team's library.")
    if values.get("reference_id") is not None:
        found = await db.scalar(select(LibraryReference.id).where(
            LibraryReference.id == values["reference_id"], LibraryReference.retired_at.is_(None)))
        if found is None:
            raise HTTPException(400, "Choose a shared reference.")
        pinned = select(TeamLibraryItem.id).where(
            TeamLibraryItem.team_id == team_id, TeamLibraryItem.reference_id == values["reference_id"])
        if item_id is not None:
            pinned = pinned.where(TeamLibraryItem.id != item_id)
        if await db.scalar(pinned) is not None:
            raise HTTPException(409, "This team's library already has that reference.")
