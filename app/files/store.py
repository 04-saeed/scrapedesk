"""Where uploaded files and short-lived downloads live on disk.

Uploads are kept until the person deletes them (never by ScrapeDesk on its own): data/uploads/<32 hex characters>.
The name on disk is chosen by ScrapeDesk, never taken from the person's file name, so a name like ../../x can't
point anywhere. Downloads made to preview a remote file are kept for an hour in data/cache (at most three), so
that changing a setting in the preview doesn't download the file again. Import work happens in data/tmp, which is
emptied when the app starts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import time
import unicodedata
from pathlib import Path

from app import config, db
from app.files.errors import FileProblem
from app.files.limits import megabytes

ID = re.compile(r"[0-9a-f]{32}")
MAX_NAME = 120
CACHE_ENTRIES = 3
CACHE_SECONDS = 3600


def display_name(raw: str, default: str = "file") -> str:
    """A file name safe to show and to put in a download header: no folders, no control characters, not too long."""
    name = unicodedata.normalize("NFC", raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(character for character in name if character.isprintable() and character not in '<>:"|?*\u202e')
    name = re.sub(r"\s+", " ", name).strip(" .")
    if len(name) > MAX_NAME:
        stem, dot, extension = name.rpartition(".")
        name = (stem[: MAX_NAME - len(extension) - 1] + dot + extension) if dot and len(extension) < 12 else name[:MAX_NAME]
    return name or default


def valid_id(file_id: str) -> bool:
    return bool(ID.fullmatch(file_id or ""))


def path_for(file_id: str) -> Path:
    """The file on disk for an upload id. Only ids ScrapeDesk made are accepted."""
    if not valid_id(file_id):
        raise FileProblem("That isn't an uploaded file.", "missing")
    return config.UPLOAD_DIR / file_id


def locate(file_id: str) -> tuple[Path, dict]:
    record = db.get_file(file_id) if valid_id(file_id) else None
    if not record:
        raise FileProblem("The uploaded file is no longer there. Upload it again.", "missing")
    path = path_for(file_id)
    if not path.is_file():
        raise FileProblem(f"The uploaded file '{record['name']}' is missing from the data folder. Upload it again.",
                          "missing")
    return path, record


class Upload:
    """A file arriving in pieces. Counts what comes, refuses more than the limit, and only becomes a stored file
    (and a database record) when finish() is called."""

    def __init__(self, name: str, limit: int):
        config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.name = display_name(name)
        self.limit = limit
        self.file_id = secrets.token_hex(16)
        self.partial = config.UPLOAD_DIR / f"{self.file_id}.part"
        self.handle = open(self.partial, "wb")
        self.size = 0
        self.digest = hashlib.sha256()

    def write(self, chunk: bytes) -> None:
        self.size += len(chunk)
        if self.size > self.limit:
            self.abort()
            raise FileProblem(f"The file is bigger than the limit of {megabytes(self.limit)} (MAX_UPLOAD_MB in the .env "
                              "file). It was not saved.", "too_large")
        self.handle.write(chunk)
        self.digest.update(chunk)

    def finish(self) -> dict:
        self.handle.close()
        if self.size == 0:
            self.abort()
            raise FileProblem("The file is empty.", "missing")
        os.replace(self.partial, path_for(self.file_id))
        try:
            return db.add_file(self.file_id, self.name, self.size, self.digest.hexdigest())
        except BaseException:
            path_for(self.file_id).unlink(missing_ok=True)
            raise

    def abort(self) -> None:
        try:
            self.handle.close()
        finally:
            self.partial.unlink(missing_ok=True)


class InUse(Exception):
    def __init__(self, scrapers: list[dict]):
        self.scrapers = scrapers
        names = ", ".join(f"'{scraper['name']}'" for scraper in scrapers)
        super().__init__(f"This file is used by {names}. Change or delete that scraper first.")


def delete(file_id: str) -> None:
    """Remove an uploaded file, only when the person asked and no saved scraper reads it."""
    if not valid_id(file_id) or not db.get_file(file_id):
        raise FileProblem("That file isn't there.", "missing")
    using = db.scrapers_using_file(file_id)
    if using:
        raise InUse(using)
    path_for(file_id).unlink(missing_ok=True)
    db.delete_file_row(file_id)


def listing() -> list[dict]:
    files = db.list_files()
    for record in files:
        record["used_by"] = db.scrapers_using_file(record["id"])
        record["present"] = path_for(record["id"]).is_file()
    return files


def leftovers() -> list[str]:
    """Parts of uploads that never finished (the app closed mid-upload): safe to remove, nobody can use them."""
    removed = []
    if config.UPLOAD_DIR.is_dir():
        for entry in config.UPLOAD_DIR.glob("*.part"):
            entry.unlink(missing_ok=True)
            removed.append(entry.name)
    return removed


# ---------------------------------------------------------------- working space

def clean_temp() -> None:
    """Empty data/tmp: whatever is there was left by an import that did not finish."""
    if config.TEMP_DIR.is_dir():
        for entry in config.TEMP_DIR.iterdir():
            shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else entry.unlink(missing_ok=True)


def work_folder(prefix: str) -> Path:
    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    folder = config.TEMP_DIR / f"{prefix}-{secrets.token_hex(6)}"
    folder.mkdir()
    return folder


# ---------------------------------------------------------------- downloads kept for a short time

def cache_entry(token: str) -> Path:
    if not valid_id(token):
        raise FileProblem("That isn't a download ScrapeDesk made.", "missing")
    return config.CACHE_DIR / token


def cache_get(token: str) -> tuple[Path, dict] | None:
    folder = cache_entry(token)
    data, meta = folder / "data.bin", folder / "meta.json"
    if not data.is_file() or not meta.is_file():
        return None
    try:
        info = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - info.get("created", 0) > CACHE_SECONDS:
        shutil.rmtree(folder, ignore_errors=True)
        return None
    return data, info


def cache_put(token: str, downloaded: Path, info: dict) -> Path:
    folder = cache_entry(token)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    shutil.move(str(downloaded), str(folder / "data.bin"))  # may be on another drive than the work folder
    (folder / "meta.json").write_text(json.dumps({**info, "created": time.time()}), encoding="utf-8")
    prune_cache()
    return folder / "data.bin"


def clear_cache() -> None:
    """Remove every kept download. Their names are keyed to the running app, so after a restart nothing could find
    them again, and a download made with a login should not sit on disk longer than it is useful."""
    if config.CACHE_DIR.is_dir():
        for entry in config.CACHE_DIR.iterdir():
            shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else entry.unlink(missing_ok=True)


def prune_cache() -> None:
    """Keep the newest few downloads, and none older than an hour."""
    if not config.CACHE_DIR.is_dir():
        return
    entries = []
    for folder in config.CACHE_DIR.iterdir():
        if not folder.is_dir():
            continue
        try:
            created = json.loads((folder / "meta.json").read_text(encoding="utf-8")).get("created", 0)
        except (OSError, ValueError):
            created = 0
        entries.append((created, folder))
    entries.sort(reverse=True)
    for index, (created, folder) in enumerate(entries):
        if index >= CACHE_ENTRIES or time.time() - created > CACHE_SECONDS:
            shutil.rmtree(folder, ignore_errors=True)
