"""
HamDB.org's weekly callbook file, kept on this server so a callsign lookup
takes about a millisecond and needs no internet. services/hamdb.py looks here
first and asks the live site only about callsigns the file doesn't have.

The file (https://hamdb.org/downloads, read 2027-01-01): SQLite, 39 MB to
download, 125 MB unpacked, active licences only, no street addresses. HamDB asks
clients to read manifest.json once a week and download only when its sha256
changes. Free to use with credit to HamDB.org (the About dialog has it); the
data may not be sold.

It lives in backend/cache/, not backend/data/: backups copy all of data/, and
this can always be downloaded again.
"""
import asyncio
import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
import time
import urllib.request
from contextlib import closing
from pathlib import Path
from typing import Optional

from app.logger import logger

BASE_URL = "https://downloads.hamdb.org"
FILE_NAME = "hamdb_lite.sqlite.gz"
CACHE_DIR = Path(__file__).resolve().parents[2] / "cache" / "hamdb"

# A little under a week, so the daily job's drift doesn't make it eight days
CHECK_AFTER_SECONDS = 7 * 24 * 3600 - 3600
# Eight times today's size: stops a bad file from filling the disk
MAX_UNPACKED_BYTES = 1024 ** 3
CHUNK = 1024 * 1024

_QUERY = "SELECT fname, name, status, city, state, country FROM callsigns WHERE call = ?"


def _db_path() -> Path:
    return CACHE_DIR / "hamdb_lite.sqlite"


def _stamp_path() -> Path:
    """Holds the installed file's sha256; its modified time is the last check."""
    return CACHE_DIR / "hamdb_lite.sha256"


def _read(path: Path, callsign: str) -> Optional[tuple]:
    # immutable: nothing writes to an installed file, it is only replaced whole.
    # Opened per lookup so a replacement is picked up without a restart.
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        return db.execute(_QUERY, (callsign,)).fetchone()


def find(callsign: str) -> Optional[dict]:
    """The record for a callsign, with the live API's field names, or None when
    the file is missing, unreadable, or doesn't have it."""
    path = _db_path()
    if not path.exists():
        return None
    try:
        row = _read(path, callsign)
    except sqlite3.Error as exc:
        logger.warning("HAMDB", f"Could not read {path}: {exc}")
        return None
    return dict(zip(("fname", "name", "status", "addr2", "state", "country"), row)) if row else None


def _open_url(name: str, timeout: int):
    request = urllib.request.Request(f"{BASE_URL}/{name}", headers={"User-Agent": "ECTLogger"})
    return urllib.request.urlopen(request, timeout=timeout)


def _published_sha256() -> str:
    with _open_url("manifest.json", 30) as response:
        return json.load(response)["files"]["sqlite_gz"]["sha256"]


def _install(sha256: str) -> None:
    """Download, check and swap in the file. The old one stays in use until the
    new one has passed every check, and for good if it doesn't."""
    with tempfile.TemporaryDirectory(dir=CACHE_DIR) as scratch:
        packed, unpacked = Path(scratch) / "new.gz", Path(scratch) / "new.sqlite"
        digest = hashlib.sha256()
        with _open_url(FILE_NAME, 60) as response, open(packed, "wb") as out:
            while chunk := response.read(CHUNK):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != sha256:
            raise ValueError("the download does not match its published checksum")
        with gzip.open(packed) as source, open(unpacked, "wb") as out:
            while chunk := source.read(CHUNK):
                out.write(chunk)
                if out.tell() > MAX_UNPACKED_BYTES:
                    raise ValueError("the unpacked file is far larger than expected")
        _read(unpacked, "W1AW")  # raises if the table or a column is not what we read
        os.replace(unpacked, _db_path())


def _refresh() -> bool:
    db, stamp = _db_path(), _stamp_path()
    installed = stamp.read_text().strip() if db.exists() and stamp.exists() else None
    if installed and time.time() - stamp.stat().st_mtime < CHECK_AFTER_SECONDS:
        return False
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    sha256 = _published_sha256()
    if sha256 != installed:
        _install(sha256)
    stamp.write_text(sha256)  # also marks the time of this check
    return sha256 != installed


async def refresh(enabled: bool) -> bool:
    """Called once a day. Installs the newest file when a check is due; returns
    whether it did. A failure is logged and tried again the next day."""
    if not enabled:
        return False
    try:
        if await asyncio.to_thread(_refresh):
            logger.info("HAMDB", f"Installed a new callbook file at {_db_path()}")
            return True
    except Exception as exc:
        logger.warning("HAMDB", f"Callbook file not updated: {type(exc).__name__}: {exc}")
    return False
