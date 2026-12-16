"""One-time changes to existing data when a new version of ScrapeDesk needs them.

The database's `PRAGMA user_version` records which have been applied, so each runs once and a
fresh database skips them. They run when the app starts (db.init), before anything else uses
the data, and either finish completely or leave the database as it was.

Version 1 - API keys out of the settings
----------------------------------------
Earlier versions saved the values of a scraper's API headers and parameters as plain text in
the scraper's settings, in the copy of those settings stored with every run, and sometimes in
the run log, a run's message and the source_url of API rows. This moves them into the
encrypted secrets table (app/vault.py) and removes them from everywhere else:

* scraper settings and run snapshots: the value becomes the marker ********
* run logs, last_test.log and run messages: values and key-like text are replaced by [hidden]
* source_url of saved rows: the configured parameters are removed from the address
* afterwards the file is compacted so no old copy stays inside the database file

No readable backup of the old data is made - a backup would defeat the purpose. If you copied
the database or the data folder earlier, those copies still hold the old keys; replace the keys
at the website that issued them if that matters.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from app import config, db, redact

log = logging.getLogger("scrapedesk")

LATEST = 1
NEEDS_COMPACT = "needs_compact"  # in the meta table until the database file has been compacted

GROUPS = ("api_headers", "api_params")


class MigrationError(Exception):
    """The data could not be migrated; the message says what to do."""


@dataclass
class Findings:
    """What was found for one scraper: secret values and the names of its parameters."""

    values: set[str] = field(default_factory=set)
    param_names: set[str] = field(default_factory=set)
    run_ids: set[int] = field(default_factory=set)


@dataclass
class Report:
    keys_moved: int = 0
    runs_cleaned: int = 0
    rows_cleaned: int = 0
    files_cleaned: int = 0
    problems: list[str] = field(default_factory=list)


def _plain(settings: dict) -> dict[str, dict[str, str]]:
    """The header and parameter values in settings that are readable (not empty, not the marker)."""
    found: dict[str, dict[str, str]] = {}
    for group in GROUPS:
        entries = settings.get(group) if isinstance(settings, dict) else None
        if isinstance(entries, dict):
            kept = {name: value for name, value in entries.items()
                    if isinstance(name, str) and isinstance(value, str) and value not in ("", db.SECRET_MARKER)}
            if kept:
                found[group] = kept
    return found


def _hide_in(settings: dict) -> dict:
    """The settings with every readable header and parameter value replaced by the marker."""
    hidden = dict(settings)
    for group, entries in _plain(settings).items():
        hidden[group] = {name: (db.SECRET_MARKER if name in entries else value)
                         for name, value in settings[group].items()}
    return hidden


def _load(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _prepare_secret_store() -> None:
    """If readable keys are saved, make sure the secret store works and has a key *before* the migration
    starts changing anything (making a key writes to the database, which the migration transaction would block)."""
    connection = sqlite3.connect(config.DB_PATH, timeout=30)
    try:
        if connection.execute("PRAGMA user_version").fetchone()[0] >= 1:
            return
        needed = any(_plain(_load(text) or {}) for (text,) in connection.execute("SELECT config FROM scrapers"))
    finally:
        connection.close()
    if needed:
        from app import vault

        try:
            vault.ready()
        except vault.VaultError as problem:
            raise MigrationError(
                "ScrapeDesk found API keys saved as plain text and must encrypt them before it can start, but the "
                f"secret store can't be used: {problem}") from problem


def run() -> Report | None:
    """Apply what has not been applied yet. Returns what was done, or None if nothing was needed."""
    report = None
    _prepare_secret_store()
    connection = sqlite3.connect(config.DB_PATH, timeout=30, isolation_level=None)  # we control the transaction
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")  # freed pages are overwritten, not left behind
        connection.execute("BEGIN IMMEDIATE")  # no other process changes anything until we are done
        try:
            if connection.execute("PRAGMA user_version").fetchone()[0] < 1:
                report = _move_keys_to_the_vault(connection)
            connection.execute(f"PRAGMA user_version = {LATEST}")
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
    finally:
        connection.close()
    _compact_if_needed()
    if report and (report.keys_moved or report.runs_cleaned or report.rows_cleaned or report.files_cleaned):
        log.warning("Saved API keys were encrypted: %d key(s) moved into the secret store, %d run record(s), "
                    "%d result row(s) and %d file(s) cleaned.", report.keys_moved, report.runs_cleaned,
                    report.rows_cleaned, report.files_cleaned)
    for problem in (report.problems if report else []):
        log.warning(problem)
    return report


# ---------------------------------------------------------------- version 1

def _move_keys_to_the_vault(connection: sqlite3.Connection) -> Report:
    report = Report()
    scrapers = {r["id"]: r for r in connection.execute("SELECT id, config FROM scrapers")}
    findings: dict[int, Findings] = {}
    new_settings: dict[int, dict] = {}
    vault_work: list[tuple[int, dict[str, dict[str, str]]]] = []

    for scraper_id, row in scrapers.items():
        settings = _load(row["config"])
        plain = _plain(settings) if settings else {}
        if plain:
            found = findings.setdefault(scraper_id, Findings())
            for group, entries in plain.items():
                found.values.update(entries.values())
                if group == "api_params":
                    found.param_names.update(entries)
            new_settings[scraper_id] = _hide_in(settings)
            vault_work.append((scraper_id, plain))

    new_snapshots: dict[int, dict] = {}
    snapshot_owner: dict[int, int] = {}
    for row in connection.execute("SELECT id, scraper_id, config FROM runs"):
        snapshot = _load(row["config"])
        snapshot_owner[row["id"]] = row["scraper_id"]
        plain = _plain(snapshot) if snapshot else {}
        if plain:
            found = findings.setdefault(row["scraper_id"], Findings())
            for group, entries in plain.items():
                found.values.update(entries.values())
                if group == "api_params":
                    found.param_names.update(entries)
            found.run_ids.add(row["id"])
            new_snapshots[row["id"]] = _hide_in(snapshot)

    if not findings:
        return report  # nothing readable anywhere: no key is made, nothing changes

    # 1. Encrypt first (the key exists already, see _prepare_secret_store): nothing has changed yet if this fails.
    from app import vault

    encrypted: dict[int, dict[str, bytes]] = {}
    try:
        for scraper_id, plain in vault_work:
            slots = {}
            for group, entries in plain.items():
                for name, value in entries.items():
                    slots[vault.slot(group, name)] = vault.encrypt(value)
            encrypted[scraper_id] = slots
    except vault.VaultError as problem:
        raise MigrationError(f"The saved API keys could not be encrypted: {problem}") from problem

    # 2. The database, inside the open transaction.
    for scraper_id, settings in new_settings.items():
        connection.execute("UPDATE scrapers SET config = ? WHERE id = ?",
                           (json.dumps(settings, ensure_ascii=False), scraper_id))
        for slot, token in encrypted[scraper_id].items():
            connection.execute(
                "INSERT INTO secrets (scraper_id, slot, ciphertext, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (scraper_id, slot) DO UPDATE SET ciphertext = excluded.ciphertext",
                (scraper_id, slot, token, db.now()))
            report.keys_moved += 1
    for run_id, snapshot in new_snapshots.items():
        connection.execute("UPDATE runs SET config = ? WHERE id = ?",
                           (json.dumps(snapshot, ensure_ascii=False), run_id))
        report.runs_cleaned += 1

    every_value = sorted({value for found in findings.values() for value in found.values})
    for scraper_id, found in findings.items():
        _clean_messages(connection, scraper_id, found, report)
        _clean_rows(connection, scraper_id, found, report)

    # 3. Files. Done before the commit: if we are interrupted, the next start repeats all of it.
    logs = [config.LOG_DIR / "last_test.log"]
    for run_id, owner in snapshot_owner.items():
        if owner in findings:
            logs.append(config.LOG_DIR / f"run_{run_id}.log")
    for path in logs:
        _clean_file(path, every_value, report)

    connection.execute("INSERT INTO meta (key, value) VALUES (?, '1') ON CONFLICT (key) DO UPDATE SET value = '1'",
                       (NEEDS_COMPACT,))
    return report


def _clean_messages(connection: sqlite3.Connection, scraper_id: int, found: Findings, report: Report) -> None:
    for row in connection.execute("SELECT id, message FROM runs WHERE scraper_id = ? AND message != ''",
                                  (scraper_id,)).fetchall():
        cleaned = redact.redact(row["message"], extra=found.values)
        if cleaned != row["message"]:
            connection.execute("UPDATE runs SET message = ? WHERE id = ?", (cleaned, row["id"]))


def _clean_rows(connection: sqlite3.Connection, scraper_id: int, found: Findings, report: Report) -> None:
    """Only the source_url of a saved row can hold a key (the address it was fetched from). The other
    fields are the data that was scraped and are never changed."""
    runs = [r["id"] for r in connection.execute("SELECT id FROM runs WHERE scraper_id = ?", (scraper_id,))]
    for run_id in runs:
        last_id = 0
        while True:
            rows = connection.execute("SELECT id, data FROM items WHERE run_id = ? AND id > ? ORDER BY id LIMIT 500",
                                      (run_id, last_id)).fetchall()
            if not rows:
                break
            for row in rows:
                last_id = row["id"]
                data = _load(row["data"])
                address = data.get("source_url") if data else None
                if not isinstance(address, str) or "?" not in address:
                    continue
                cleaned = redact.redact(redact.strip_query_parameters(address, found.param_names), extra=found.values)
                if cleaned != address:
                    data["source_url"] = cleaned
                    connection.execute("UPDATE items SET data = ? WHERE id = ?",
                                       (json.dumps(data, ensure_ascii=False), row["id"]))
                    report.rows_cleaned += 1


def _clean_file(path: Path, values: list[str], report: Report) -> None:
    """Hide the values in a log file. Bytes that aren't valid text are kept exactly as they are."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return
    except OSError as problem:
        report.problems.append(f"Could not read {path.name} to remove saved API keys from it ({problem}). "
                               "Delete the file if it matters.")
        return
    text = raw.decode("utf-8", errors="surrogateescape")
    cleaned = redact.redact(text, extra=values)
    if cleaned == text:
        return
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(cleaned.encode("utf-8", errors="surrogateescape"))
        os.replace(temporary, path)
        report.files_cleaned += 1
    except OSError as problem:
        temporary.unlink(missing_ok=True)
        report.problems.append(f"Could not clean {path.name} of saved API keys ({problem}). Delete the file "
                               "if it matters.")


# ---------------------------------------------------------------- compacting

def _compact_if_needed() -> None:
    """Rewrite the database file so deleted settings (the old plain-text keys) are not left inside it,
    then empty the write-ahead log. Repeats at the next start if it was interrupted or the database was busy."""
    if db.meta_get(NEEDS_COMPACT) != "1":
        return
    connection = sqlite3.connect(config.DB_PATH, timeout=60, isolation_level=None)
    try:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("VACUUM")
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("DELETE FROM meta WHERE key = ?", (NEEDS_COMPACT,))
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError as problem:
        log.warning("Cleaning up the database file after encrypting the API keys was postponed (%s). "
                    "It is retried the next time ScrapeDesk starts.", problem)
    finally:
        connection.close()
