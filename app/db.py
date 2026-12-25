"""SQLite storage. Both the web server and the scraping workers use this module."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from app import config, itemquery

SECRET_MARKER = "********"  # what a saved API key looks like in settings; the value is in the secrets table

SCHEMA = """
CREATE TABLE IF NOT EXISTS scrapers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    config      TEXT NOT NULL,              -- JSON, see models.ScraperConfig
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    next_run_at TEXT                        -- NULL when not scheduled
);
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scraper_id  INTEGER NOT NULL REFERENCES scrapers(id) ON DELETE CASCADE,
    config      TEXT NOT NULL,              -- copy of the settings used
    source      TEXT NOT NULL,              -- manual or schedule
    status      TEXT NOT NULL,              -- queued, running, completed, failed, blocked, stopped
    created_at  TEXT NOT NULL,
    started_at  TEXT,
    finished_at TEXT,
    pages       INTEGER NOT NULL DEFAULT 0,
    items       INTEGER NOT NULL DEFAULT 0,
    message     TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS items (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    data   TEXT NOT NULL,                   -- one row as JSON
    hash   TEXT NOT NULL,
    UNIQUE (run_id, hash)                   -- drops exact duplicates
);
CREATE INDEX IF NOT EXISTS runs_by_scraper ON runs (scraper_id, id);
CREATE TABLE IF NOT EXISTS secrets (
    scraper_id INTEGER NOT NULL REFERENCES scrapers(id) ON DELETE CASCADE,
    slot       TEXT NOT NULL,               -- header:<name> or param:<name>
    ciphertext BLOB NOT NULL,               -- encrypted value, see app/vault.py
    created_at TEXT NOT NULL,
    PRIMARY KEY (scraper_id, slot)
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (          -- data files the person uploaded (the file itself is in data/uploads)
    id         TEXT PRIMARY KEY,            -- 32 random hex characters: also the name of the file on disk
    name       TEXT NOT NULL,               -- the name it had on the person's computer, for display only
    size       INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def now(offset_minutes: int = 0) -> str:
    moment = datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)
    return moment.isoformat(timespec="seconds")


@contextmanager
def connect(secure: bool = False, across_threads: bool = False):
    """A connection that commits on success. `secure` overwrites deleted data with zeros, for
    changes that remove saved secrets. `across_threads` is for a generator that streams rows while the web server
    asks a different thread for each piece: the connection is still only ever used by one caller at a time."""
    connection = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=not across_threads)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    itemquery.register(connection)  # fold() and numval(), used to filter and sort results
    if secure:
        connection.execute("PRAGMA secure_delete = ON")
    try:
        with connection:  # commits on success, rolls back on error
            yield connection
    finally:
        connection.close()


def init() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode = WAL")  # lets the dashboard read while a worker writes
        db.executescript(SCHEMA)
    from app import migrations  # after the tables exist; it needs this module and the secret store

    migrations.run()


def _row(row) -> dict | None:
    if row is None:
        return None
    result = dict(row)
    if "config" in result:
        result["config"] = json.loads(result["config"])
    return result


# ---------------------------------------------------------------- scrapers

class PlaintextSecret(ValueError):
    """Settings with a readable API key were about to be saved. Keys go through app/vault.py first."""


def refuse_plaintext_secrets(settings: dict) -> None:
    """The one rule that keeps API keys out of the database's settings: header and parameter values
    are either empty or the marker (the real value is encrypted in the secrets table)."""
    for group in ("api_headers", "api_params"):
        for name, value in (settings.get(group) or {}).items():
            if value not in ("", SECRET_MARKER):
                raise PlaintextSecret(f"'{name}' in {group} is not protected - save it through the secret store.")


def _save_secrets(db, scraper_id: int, secrets: dict[str, bytes]) -> None:
    db.execute("DELETE FROM secrets WHERE scraper_id = ?", (scraper_id,))
    db.executemany("INSERT INTO secrets (scraper_id, slot, ciphertext, created_at) VALUES (?, ?, ?, ?)",
                   [(scraper_id, slot, token, now()) for slot, token in secrets.items()])


def create_scraper(settings: dict, next_run_at: str | None, secrets: dict[str, bytes] | None = None) -> int:
    """Save a new scraper. `settings` must already be protected (see vault.protect)."""
    refuse_plaintext_secrets(settings)
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO scrapers (config, created_at, updated_at, next_run_at) VALUES (?, ?, ?, ?)",
            (json.dumps(settings, ensure_ascii=False), now(), now(), next_run_at),
        )
        _save_secrets(db, cursor.lastrowid, secrets or {})
        return cursor.lastrowid


def update_scraper(scraper_id: int, settings: dict, next_run_at: str | None,
                   secrets: dict[str, bytes] | None = None) -> None:
    """Save changes. `secrets` is the complete set of encrypted values after the change (None = untouched)."""
    refuse_plaintext_secrets(settings)
    with connect(secure=secrets is not None) as db:
        db.execute(
            "UPDATE scrapers SET config = ?, updated_at = ?, next_run_at = ? WHERE id = ?",
            (json.dumps(settings, ensure_ascii=False), now(), next_run_at, scraper_id),
        )
        if secrets is not None:
            _save_secrets(db, scraper_id, secrets)


def get_scraper(scraper_id: int) -> dict | None:
    with connect() as db:
        return _row(db.execute("SELECT * FROM scrapers WHERE id = ?", (scraper_id,)).fetchone())


def list_scrapers() -> list[dict]:
    with connect() as db:
        scrapers = [_row(r) for r in db.execute("SELECT * FROM scrapers ORDER BY id DESC")]
        for scraper in scrapers:
            scraper["last_run"] = _row(db.execute(
                "SELECT id, status, items, created_at, finished_at FROM runs "
                "WHERE scraper_id = ? ORDER BY id DESC LIMIT 1", (scraper["id"],)).fetchone())
    return scrapers


def delete_scraper(scraper_id: int) -> None:
    with connect(secure=True) as db:  # its saved keys go too (ON DELETE CASCADE), overwritten
        db.execute("DELETE FROM meta WHERE key=?", (f"clean-recipe:{scraper_id}",))
        for prefix in ("meter:", "duplicates:"):
            db.execute("DELETE FROM meta WHERE key IN (SELECT ? || id FROM runs WHERE scraper_id=?)",
                       (prefix, scraper_id))
        db.execute("DELETE FROM meta WHERE key IN (SELECT 'proxy-usage:' || id FROM runs WHERE scraper_id=?)",
                   (scraper_id,))
        db.execute("DELETE FROM meta WHERE key GLOB 'failure:*' AND "
                   "substr(key,9,instr(substr(key,9),':')-1) IN "
                   "(SELECT CAST(id AS TEXT) FROM runs WHERE scraper_id=?)", (scraper_id,))
        db.execute("DELETE FROM meta WHERE key IN (SELECT 'verified:' || id FROM runs WHERE scraper_id = ?)",
                   (scraper_id,))
        db.execute("DELETE FROM meta WHERE key IN (SELECT 'checkpoint:' || id FROM runs WHERE scraper_id = ?)",
                   (scraper_id,))
        db.execute("DELETE FROM scrapers WHERE id = ?", (scraper_id,))


# ---------------------------------------------------------------- secrets and metadata

def credential_snapshot(scraper_id: int) -> tuple[str | None, dict[str, bytes]]:
    """Read the destination and encrypted slots from one SQLite snapshot."""
    with connect() as db:
        rows = db.execute(
            "SELECT json_extract(s.config, '$.start_url'), k.slot, k.ciphertext "
            "FROM scrapers s JOIN secrets k ON k.scraper_id=s.id WHERE s.id=?",
            (scraper_id,),
        ).fetchall()
    return (rows[0][0] if rows else None), {r[1]: bytes(r[2]) for r in rows}


def secret_rows(scraper_id: int) -> dict[str, bytes]:
    with connect() as db:
        return {r["slot"]: bytes(r["ciphertext"]) for r in
                db.execute("SELECT slot, ciphertext FROM secrets WHERE scraper_id = ?", (scraper_id,))}


def meta_get(key: str) -> str | None:
    with connect() as db:
        row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def meta_set(key: str, value: str) -> None:
    with connect() as db:
        db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                   (key, value))


def reset_secrets(check_key: str, check_value: str) -> None:
    """A new encryption key was made: whatever was saved with the old one can never be opened again."""
    with connect(secure=True) as db:
        db.execute("DELETE FROM secrets")
        db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                   (check_key, check_value))


def due_scrapers() -> list[dict]:
    with connect() as db:
        rows = db.execute("SELECT * FROM scrapers WHERE next_run_at IS NOT NULL AND next_run_at <= ?", (now(),))
        return [_row(r) for r in rows]


def queue_due(scraper_id: int) -> int | None:
    """Claim the current schedule under the same write lock as the job insert."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        stamp = now()
        row = db.execute(
            "SELECT config FROM scrapers WHERE id=? AND next_run_at<=? "
            "AND NOT EXISTS (SELECT 1 FROM runs WHERE scraper_id=? AND status IN "
            "('queued','running','paused','interrupted','waiting_auth','waiting_verification'))",
            (scraper_id, stamp, scraper_id)).fetchone()
        if not row:
            return None
        settings = json.loads(row["config"])
        refuse_plaintext_secrets(settings)
        job = db.execute("INSERT INTO runs(scraper_id, config, source, status, created_at) "
                         "VALUES (?, ?, 'schedule', 'queued', ?)", (scraper_id, row["config"], stamp))
        interval = settings.get("schedule_minutes", 0)
        settings["schedule_once"] = None
        db.execute("UPDATE scrapers SET config=?, next_run_at=? WHERE id=?",
                   (json.dumps(settings, ensure_ascii=False), now(interval) if interval else None, scraper_id))
        return job.lastrowid


def set_next_run(scraper_id: int, next_run_at: str | None) -> None:
    with connect() as db:
        db.execute("UPDATE scrapers SET next_run_at = ? WHERE id = ?", (next_run_at, scraper_id))


# ---------------------------------------------------------------- runs

def create_run(scraper_id: int, settings: dict, source: str) -> int:
    refuse_plaintext_secrets(settings)
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO runs (scraper_id, config, source, status, created_at) VALUES (?, ?, ?, 'queued', ?)",
            (scraper_id, json.dumps(settings, ensure_ascii=False), source, now()),
        )
        return cursor.lastrowid


def retry_failed(run_id: int) -> int | None:
    """Claim a fresh job only if the failed run still describes this scraper."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT r.scraper_id, r.config, s.config FROM runs r JOIN scrapers s ON s.id=r.scraper_id "
            "WHERE r.id=? AND r.status='failed' AND NOT EXISTS (SELECT 1 FROM runs a "
            "WHERE a.scraper_id=r.scraper_id AND a.status IN "
            "('queued','running','paused','interrupted','waiting_auth','waiting_verification'))",
            (run_id,),
        ).fetchone()
        if not row or json.loads(row[1]) != json.loads(row[2]):
            return None
        refuse_plaintext_secrets(json.loads(row[2]))
        return db.execute(
            "INSERT INTO runs (scraper_id, config, source, status, created_at) VALUES (?, ?, 'manual', 'queued', ?)",
            (row[0], row[2], now()),
        ).lastrowid


def get_run(run_id: int) -> dict | None:
    with connect() as db:
        return _row(db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone())


def list_runs(scraper_id: int | None = None, limit: int = 100) -> list[dict]:
    query = "SELECT * FROM runs" + (" WHERE scraper_id = ?" if scraper_id else "") + " ORDER BY id DESC LIMIT ?"
    values = (scraper_id, limit) if scraper_id else (limit,)
    with connect() as db:
        return [_row(r) for r in db.execute(query, values)]


def run_index(before: int | None, datasets: bool, search: str, limit: int) -> list[dict]:
    """Small keyset pages without full scraper configurations."""
    clauses = ["items > 0"] if datasets else []
    values = []
    if before is not None:
        clauses.append("id < ?")
        values.append(before)
    if search:
        clauses.append("instr(lower(json_extract(config, '$.name')), lower(?)) > 0")
        values.append(search)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT id, status, items, created_at, json_extract(config, '$.name') AS name FROM runs"
            + where + " ORDER BY id DESC LIMIT ?", [*values, limit])]


def active_run(scraper_id: int) -> dict | None:
    with connect() as db:
        return _row(db.execute(
            "SELECT * FROM runs WHERE scraper_id = ? AND status IN "
            "('queued', 'running', 'paused', 'interrupted', 'waiting_auth', 'waiting_verification') LIMIT 1",
            (scraper_id,)).fetchone())


def queued_run_ids(limit: int) -> list[int]:
    with connect() as db:
        rows = db.execute("SELECT id FROM runs WHERE status = 'queued' ORDER BY id LIMIT ?", (limit,))
        return [r["id"] for r in rows]


def mark_running(run_id: int) -> bool:
    with connect() as db:
        cursor = db.execute(
            "UPDATE runs SET status = 'running', started_at = ? WHERE id = ? AND status = 'queued'",
            (now(), run_id))
        return cursor.rowcount == 1


RESUMABLE = ("paused", "interrupted", "waiting_auth", "waiting_verification")


def pause_run(run_id: int, status="paused", message="Paused by you.") -> bool:
    from app import redact
    if status not in RESUMABLE:
        raise ValueError("Invalid pause state")
    with connect() as db:
        return db.execute("UPDATE runs SET status=?, message=? WHERE id=? AND status IN ('queued','running')",
                          (status, redact.redact(message)[:500], run_id)).rowcount == 1


def resume_run(run_id: int, profile_id=None) -> bool:
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        verifying = db.execute("SELECT 1 FROM runs WHERE id=? AND status='waiting_verification'", (run_id,)).fetchone()
        changed = db.execute(
            "UPDATE runs SET status='queued', message='', finished_at=NULL, "
            "config=CASE WHEN ? IS NULL THEN config ELSE json_set(config,'$.profile_id',?) END WHERE id=? "
            "AND status IN ('paused','interrupted','waiting_auth','waiting_verification') "
            "AND NOT EXISTS (SELECT 1 FROM runs r WHERE r.scraper_id=runs.scraper_id "
            "AND r.id<>runs.id AND r.status IN ('running','queued'))", (profile_id, profile_id, run_id)).rowcount == 1
        if changed and verifying:
            db.execute("INSERT INTO meta(key,value) VALUES (?, '1')", (f"verified:{run_id}",))
        return changed


def finish_run(run_id: int, status: str, message: str = "") -> None:
    """Set the final status. A run that already finished is left alone. The message is shown in the
    dashboard, so anything in it that looks like a key or password is hidden first."""
    from app import redact

    with connect() as db:
        allowed = ("queued", "running", *RESUMABLE) if status == "stopped" else ("queued", "running")
        changed = db.execute(
            "UPDATE runs SET status = ?, message = ?, finished_at = ? "
            f"WHERE id = ? AND status IN ({','.join('?' for _ in allowed)})",
            (status, redact.redact(message)[:500], now(), run_id, *allowed)).rowcount
        if changed:
            db.execute("DELETE FROM meta WHERE key = ?", (f"verified:{run_id}",))
            db.execute("DELETE FROM meta WHERE key = ?", (f"checkpoint:{run_id}",))


def set_pages(run_id: int, pages: int) -> None:
    with connect() as db:
        db.execute("UPDATE runs SET pages = ? WHERE id = ? AND status = 'running'", (pages, run_id))


def recover_interrupted() -> None:
    """Resume only on explicit request, particularly for searches or POST requests."""
    with connect() as db:
        db.execute(
            "UPDATE runs SET status = 'interrupted', message = 'The app closed. Check the source before resuming.' "
            "WHERE status IN ('queued', 'running')")


# ---------------------------------------------------------------- items

# Metadata ScrapeDesk stamps on every row, not data the user configured - two rows
# are the same for deduplication purposes if their actual fields match, even if
# they were fetched from a different URL or a second apart.
STAMPED_FIELDS = {"source_url", "scraped_at"}


def _item_values(row: dict):
    data = json.dumps(row, ensure_ascii=False)
    dedup_key = {k: v for k, v in row.items() if k not in STAMPED_FIELDS}
    digest = hashlib.sha256(json.dumps(dedup_key, sort_keys=True).encode()).hexdigest()
    return data, digest


def count_duplicates(db, run_id, count):
    if count:
        db.execute("INSERT INTO meta(key,value) VALUES (?,?) ON CONFLICT(key) "
                   "DO UPDATE SET value=value+excluded.value", (f"duplicates:{run_id}", str(count)))


def save_meter(run_id, snapshot):
    with connect() as db:
        db.execute("PRAGMA busy_timeout=100")
        db.execute("INSERT OR REPLACE INTO meta(key,value) SELECT ?,? FROM runs WHERE id=? AND status='running'",
                   (f"meter:{run_id}", json.dumps(snapshot), run_id))


def latest_rows(run_id):
    with connect() as db:
        return [json.loads(row[0]) for row in db.execute(
            "SELECT data FROM items WHERE run_id=? ORDER BY id DESC LIMIT 3", (run_id,))]


def read_meter(run_id):
    with connect() as db:
        entries = dict(db.execute("SELECT key,value FROM meta WHERE key IN (?,?)",
                                  (f"meter:{run_id}", f"duplicates:{run_id}")))
    snapshot = json.loads(entries.get(f"meter:{run_id}", "null"))
    if snapshot:
        snapshot["duplicates"] = int(entries.get(f"duplicates:{run_id}", 0))
    return snapshot


def save_page(run_id: int, rows: list, pages: int, token: str) -> bool:
    """Commit this page and the encrypted continuation together, or neither."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM runs WHERE id=? AND status='running'", (run_id,)).fetchone():
            return False
        count = db.executemany(
            "INSERT INTO items (run_id, data, hash) VALUES (?, ?, ?) ON CONFLICT(run_id, hash) DO NOTHING",
            ((run_id, *_item_values(row)) for row in rows)).rowcount
        count_duplicates(db, run_id, len(rows) - count)
        db.execute("UPDATE runs SET pages=?, items=items+? WHERE id=?", (pages, count, run_id))
        db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (f"checkpoint:{run_id}", token))
        return True


def add_item(run_id: int, row: dict) -> bool:
    data, digest = _item_values(row)
    with connect() as db:
        # A cancellation or cascade delete can win the race with the worker.
        # Test the parent in the INSERT itself so no deletion can slip between
        # checking the run and writing the item.
        added = db.execute(
            "INSERT INTO items (run_id, data, hash) "
            "SELECT id, ?, ? FROM runs WHERE id = ? AND status = 'running' "
            "AND items < COALESCE(json_extract(config, '$.max_items'), 100000) "
            "ON CONFLICT(run_id, hash) DO NOTHING", (data, digest, run_id)
        ).rowcount == 1
        if added:
            db.execute("UPDATE runs SET items = items + 1 WHERE id = ?", (run_id,))
        elif db.execute("SELECT 1 FROM runs JOIN items ON items.run_id=runs.id "
                        "WHERE runs.id=? AND status='running' AND hash=?", (run_id, digest)).fetchone():
            count_duplicates(db, run_id, 1)
    return added


class RunNotRunning(Exception):
    """The run was paused, stopped or recovered while its worker was still writing. Nothing more may be saved."""


def add_items(run_id: int, rows: list[dict], dedupe: str = "exact", key_fields: tuple[str, ...] = (),
              first_ordinal: int = 0) -> int:
    """Save many rows at once (a file import). Returns how many were new.

    dedupe: "exact" drops a row identical to one saved before (as add_item does), "key" drops a row whose key
    columns match one saved before (the first one is kept), "none" keeps every row.

    Like save_page and add_item this writes only while the run is running, so a worker that was told to stop, or whose
    run was marked interrupted when the app started again, cannot add to it. It raises RunNotRunning then."""
    records = []
    for offset, row in enumerate(rows):
        if dedupe == "none":
            data = json.dumps(row, ensure_ascii=False)
            digest = hashlib.sha256(f"row {first_ordinal + offset}".encode()).hexdigest()
        elif dedupe == "key":
            data = json.dumps(row, ensure_ascii=False)
            digest = hashlib.sha256(json.dumps([row.get(name, "") for name in key_fields],
                                               ensure_ascii=False).encode()).hexdigest()
        else:
            data, digest = _item_values(row)
        records.append((run_id, data, digest))
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM runs WHERE id=? AND status='running'", (run_id,)).fetchone():
            raise RunNotRunning(run_id)
        added = db.executemany("INSERT INTO items (run_id, data, hash) VALUES (?, ?, ?) "
                               "ON CONFLICT(run_id, hash) DO NOTHING", records).rowcount
        count_duplicates(db, run_id, len(records) - added)
        db.execute("UPDATE runs SET items = items + ? WHERE id = ?", (added, run_id))
    return added


def record_failure(run_id: int, url: str, reason: str):
    entry = json.dumps({"url": url, "reason": reason}, ensure_ascii=False)
    key = f"failure:{run_id}:" + hashlib.sha256(entry.encode()).hexdigest()
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO meta(key,value) SELECT ?,? FROM runs WHERE id=? AND status='running'",
                   (key, entry, run_id))


def failed_urls(run_id: int):
    with connect() as db:
        for row in db.execute("SELECT value FROM meta WHERE key GLOB ? ORDER BY rowid", (f"failure:{run_id}:*",)):
            yield json.loads(row["value"])


def item_filter(run_id: int, search: str):
    where, values = "run_id = ?", [run_id]
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where += " AND EXISTS (SELECT 1 FROM json_each(items.data) WHERE value LIKE ? ESCAPE '\\')"
        values.append(f"%{escaped}%")
    return where, values


def _filtered(run_id: int, search: str, conditions) -> tuple[str, list]:
    """The WHERE clause for a run's rows: the text search over every column, and conditions on single columns."""
    where, values = item_filter(run_id, search)
    extra, extra_values = itemquery.where(list(conditions))
    if extra:
        where += f" AND {extra}"
        values += extra_values
    return where, values


def get_items(run_id: int, search: str = "", offset: int = 0, limit: int = 50, conditions=(),
              sort: str | None = None, direction: str = "asc", numeric: bool = False) -> tuple[int, list[dict]]:
    """A page of a run's rows: filtered (a text search over every column, and conditions on single columns) and
    sorted by one column (saved order by default). Returns how many rows match and the page."""
    where, values = _filtered(run_id, search, conditions)
    order, order_values = itemquery.order_by(sort, direction, numeric)
    with connect() as db:
        total = db.execute(f"SELECT COUNT(*) FROM items WHERE {where}", values).fetchone()[0]
        rows = db.execute(f"SELECT data FROM items WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",
                          [*values, *order_values, limit, offset])
        return total, [json.loads(r["data"]) for r in rows]


def iter_items(run_id: int, search: str = "", conditions=(), sort: str | None = None, direction: str = "asc",
               numeric: bool = False, chunk: int = 1000):
    """All of a run's rows that match, one at a time, so an export of a million rows never sits in memory."""
    where, values = _filtered(run_id, search, conditions)
    order, order_values = itemquery.order_by(sort, direction, numeric)
    with connect(across_threads=True) as db:
        cursor = db.execute(f"SELECT data FROM items WHERE {where} ORDER BY {order}", [*values, *order_values])
        while batch := cursor.fetchmany(chunk):
            for row in batch:
                yield json.loads(row["data"])


def count_items(run_id: int) -> int:
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM items WHERE run_id = ?", (run_id,)).fetchone()[0]


def first_item(run_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT data FROM items WHERE run_id = ? ORDER BY id LIMIT 1", (run_id,)).fetchone()
        return json.loads(row["data"]) if row else None


def all_items(run_id: int) -> list[dict]:
    return list(iter_items(run_id))


def comparison_history(scraper_id: int, before_id: int) -> list[dict]:
    with connect() as db:
        return [dict(row) for row in db.execute(
            "SELECT id, finished_at, items FROM runs WHERE scraper_id=? AND id<? AND status='completed' "
            "ORDER BY id DESC LIMIT 500", (scraper_id, before_id))]


def previous_completed_run(scraper_id: int, before_id: int) -> dict | None:
    with connect() as db:
        return _row(db.execute(
            "SELECT * FROM runs WHERE scraper_id = ? AND id < ? AND status = 'completed' "
            "ORDER BY id DESC LIMIT 1", (scraper_id, before_id)).fetchone())


# ---------------------------------------------------------------- uploaded files

def add_file(file_id: str, name: str, size: int, sha256: str) -> dict:
    with connect() as db:
        db.execute("INSERT INTO files (id, name, size, sha256, created_at) VALUES (?, ?, ?, ?, ?)",
                   (file_id, name, size, sha256, now()))
    return get_file(file_id)


def get_file(file_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
        return dict(row) if row else None


def list_files() -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM files ORDER BY created_at DESC, id")]


def delete_file_row(file_id: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM files WHERE id = ?", (file_id,))


def scrapers_using_file(file_id: str) -> list[dict]:
    """The scrapers that read this uploaded file: {id, name}."""
    with connect() as db:
        found = []
        for row in db.execute("SELECT id, config FROM scrapers"):
            settings = json.loads(row["config"])
            if settings.get("file_id") == file_id:
                found.append({"id": row["id"], "name": settings.get("name", "")})
        return found


# ---------------------------------------------------------------- overview

def stats() -> dict:
    with connect() as db:
        db.execute("BEGIN")
        by_status = {r["status"]: r["n"] for r in
                     db.execute("SELECT status, COUNT(*) AS n FROM runs GROUP BY status")}
        judged = sum(by_status.get(s, 0) for s in ("completed", "partial", "failed", "blocked"))
        engines = [dict(row) for row in db.execute("""
            SELECT CASE json_extract(config, '$.mode')
                     WHEN 'api' THEN 'API' WHEN 'browser' THEN 'Browser' WHEN 'file' THEN 'Data file'
                     WHEN 'http' THEN 'Static HTML' ELSE 'Other' END AS engine,
                   COUNT(*) AS runs, SUM(pages) AS pages
            FROM runs WHERE started_at IS NOT NULL GROUP BY engine ORDER BY runs DESC, engine
        """)]
        average = db.execute("""
            SELECT ROUND(AVG(strftime('%s', finished_at) - strftime('%s', started_at)), 1)
            FROM runs WHERE finished_at >= started_at
        """).fetchone()[0]
        usage = dict(db.execute("""
            SELECT COALESCE(SUM(CASE WHEN key GLOB 'proxy-usage:*' THEN json_extract(value,'$.bytes') END),0) AS proxy_bytes,
                   COALESCE(SUM(CASE WHEN key GLOB 'ai-usage:*' THEN json_extract(value,'$.requests') END),0) AS ai_requests,
                   SUM(json_extract(value,'$.estimated_usd')) AS priced_usd
            FROM meta WHERE (key GLOB 'proxy-usage:*' OR key GLOB 'ai-usage:*') AND json_valid(value)
        """).fetchone())
        api = db.execute("""
            WITH metered AS (
                SELECT json_extract(m.value, '$.api_attempts') AS attempts,
                       json_extract(r.config, '$.api_usd_per_1000') AS rate
                FROM runs r JOIN meta m ON m.key = 'meter:' || r.id
                WHERE json_valid(m.value) AND json_extract(r.config, '$.mode') = 'api'
            )
            SELECT COALESCE(SUM(attempts), 0),
                   COALESCE(SUM(CASE WHEN rate IS NULL THEN attempts END), 0),
                   SUM(attempts * rate / 1000.0)
            FROM metered WHERE attempts > 0
        """).fetchone()
        usage.update(api_attempts=api[0], api_unpriced_attempts=api[1], api_estimated_usd=api[2])
        if api[2] is not None:
            usage["priced_usd"] = (usage["priced_usd"] or 0) + api[2]
        return {
            "by_status": by_status, "engines": engines, "average_seconds": average, "usage": usage,
            "scrapers": db.execute("SELECT COUNT(*) FROM scrapers").fetchone()[0],
            "runs": sum(by_status.values()),
            "items": db.execute("SELECT COUNT(*) FROM items").fetchone()[0],
            "success_rate": round(100 * by_status.get("completed", 0) / judged) if judged else None,
            "activity": [dict(r) for r in db.execute(
                "SELECT finished_at, items, status FROM runs WHERE finished_at >= ?", (now(-15 * 24 * 60),))],
        }
