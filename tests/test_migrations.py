"""Upgrading from a version that saved API keys as plain text: they must end up encrypted, and nowhere else."""

import hashlib
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import keyring
import keyring.backends.fail
import pytest
from conftest import ROOT, free_port
from test_vault import FakeStore

from app import config, db, migrations, vault

HEADER_KEY, PARAM_KEY, OLD_KEY = "demo-SECRET-key-123", "param-SECRET-456", "OLD-removed-key-999"

# The tables exactly as the previous version created them: no secrets table, no metadata, user_version 0.
OLD_SCHEMA = """
CREATE TABLE scrapers (id INTEGER PRIMARY KEY AUTOINCREMENT, config TEXT NOT NULL, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, next_run_at TEXT);
CREATE TABLE runs (id INTEGER PRIMARY KEY AUTOINCREMENT, scraper_id INTEGER NOT NULL REFERENCES scrapers(id)
    ON DELETE CASCADE, config TEXT NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
    started_at TEXT, finished_at TEXT, pages INTEGER NOT NULL DEFAULT 0, items INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '');
CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES runs(id)
    ON DELETE CASCADE, data TEXT NOT NULL, hash TEXT NOT NULL, UNIQUE (run_id, hash));
CREATE INDEX runs_by_scraper ON runs (scraper_id, id);
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "logs").mkdir(parents=True)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "DB_PATH", data / "scrapedesk.db")
    monkeypatch.setattr(config, "LOG_DIR", data / "logs")
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    vault.reset()
    yield data
    vault.reset()


def old_database(data: Path, start_url: str = "https://api.example.test/v1") -> None:
    """A database as the previous version left it, with keys in plain text everywhere they used to end up."""
    api = {"name": "api one", "mode": "api", "start_url": start_url,
           "api_headers": {"X-Demo-Key": HEADER_KEY, "Accept": "application/json"},
           "api_params": {"api_key": PARAM_KEY, "per_page": "50"}}
    html = {"name": "html one", "mode": "http", "start_url": "https://books.example.test/", "api_headers": {}, "api_params": {}}
    connection = sqlite3.connect(data / "scrapedesk.db")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.executescript(OLD_SCHEMA)
    for settings in (api, html):
        connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES (?, 'x', 'x')",
                           (json.dumps(settings),))
    older = {**api, "api_headers": {"X-Demo-Key": OLD_KEY}}
    runs = [(1, api, "ok: fetched https://api.example.test/v1?api_key=" + PARAM_KEY), (1, older, ""), (2, html, "")]
    for scraper_id, settings, message in runs:
        connection.execute("INSERT INTO runs (scraper_id, config, source, status, created_at, message, items) "
                           "VALUES (?, ?, 'manual', 'completed', 'x', ?, 1)", (scraper_id, json.dumps(settings), message))
    rows = [(1, f"https://api.example.test/v1?api_key={PARAM_KEY}&per_page=50&page=1"),
            (2, f"https://api.example.test/v1?api_key={PARAM_KEY}&page=2"),
            (3, "https://books.example.test/?page=2")]
    for index, (run_id, address) in enumerate(rows):
        row = {"name": f"n{index}", "note": "application/json is not a key", "source_url": address, "scraped_at": "t"}
        connection.execute("INSERT INTO items (run_id, data, hash) VALUES (?, ?, ?)", (run_id, json.dumps(row), f"h{index}"))
    connection.commit()
    connection.close()
    logs = data / "logs"
    (logs / "run_1.log").write_text(f"GET https://api.example.test/v1?api_key={PARAM_KEY}\nX-Demo-Key: {HEADER_KEY}\nok\n")
    (logs / "run_2.log").write_text(f"an older key {OLD_KEY} was used\n")
    (logs / "run_3.log").write_text("a log with nothing secret in it: application/json stays\n")
    (logs / "last_test.log").write_text(f"Traceback ... {HEADER_KEY}\n")


def database_bytes(data: Path) -> bytes:
    return b"".join(path.read_bytes() for path in data.glob("scrapedesk.db*"))


def query(sql, *values):
    with sqlite3.connect(config.DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql, values)]


# ---------------------------------------------------------------- what the migration does

def test_old_plain_text_keys_end_up_encrypted_and_nowhere_else(world):
    old_database(world)
    db.init()

    # the settings of the scraper and of every run hold only the placeholder
    for row in query("SELECT config FROM scrapers UNION ALL SELECT config FROM runs"):
        settings = json.loads(row["config"])
        for entries in (settings["api_headers"], settings["api_params"]):
            assert set(entries.values()) <= {vault.MARKER}
    # the keys are in the secrets table, encrypted, and open with the key
    scraper = db.get_scraper(1)["config"]
    revealed = vault.reveal(scraper, 1)
    assert revealed["api_headers"] == {"X-Demo-Key": HEADER_KEY, "Accept": "application/json"}
    assert revealed["api_params"] == {"api_key": PARAM_KEY, "per_page": "50"}
    # nothing readable is left in the database file or its log, in the run records or in the log files
    stored = database_bytes(world)
    assert not any(secret.encode() in stored for secret in (HEADER_KEY, PARAM_KEY, OLD_KEY))
    for name in ("run_1.log", "run_2.log", "last_test.log"):
        text = (world / "logs" / name).read_text()
        assert not any(secret in text for secret in (HEADER_KEY, PARAM_KEY, OLD_KEY)), name
    assert (world / "logs" / "run_1.log").read_text() == "GET https://api.example.test/v1?api_key=[hidden]\nX-Demo-Key: [hidden]\nok\n"
    assert query("SELECT message FROM runs WHERE id = 1")[0]["message"] == "ok: fetched https://api.example.test/v1?api_key=[hidden]"
    assert query("PRAGMA user_version")[0]["user_version"] == migrations.LATEST
    assert query("SELECT * FROM meta WHERE key = ?", migrations.NEEDS_COMPACT) == []  # the file was compacted


def test_scraped_data_and_unrelated_files_are_not_touched(world):
    old_database(world)
    before = (world / "logs" / "run_3.log").read_text()
    db.init()
    rows = [json.loads(row["data"]) for row in query("SELECT data FROM items ORDER BY id")]
    # only the address a row was fetched from loses the key; the scraped fields stay exactly as they were
    assert [row["name"] for row in rows] == ["n0", "n1", "n2"]
    assert all(row["note"] == "application/json is not a key" for row in rows)
    assert rows[0]["source_url"] == "https://api.example.test/v1?page=1"
    assert rows[1]["source_url"] == "https://api.example.test/v1?page=2"
    assert rows[2]["source_url"] == "https://books.example.test/?page=2"
    assert (world / "logs" / "run_3.log").read_text() == before
    assert [row["status"] for row in query("SELECT status FROM runs ORDER BY id")] == ["completed"] * 3
    assert query("SELECT COUNT(*) AS n FROM items")[0]["n"] == 3


def test_no_readable_copy_of_the_old_data_is_made(world):
    old_database(world)
    db.init()
    assert {path.name for path in world.iterdir()} <= {"logs", ".secret_key", "scrapedesk.db", "scrapedesk.db-wal", "scrapedesk.db-shm"}
    assert {path.name for path in (world / "logs").iterdir()} == {"run_1.log", "run_2.log", "run_3.log", "last_test.log"}


def test_the_migration_runs_once(world):
    old_database(world)
    db.init()
    sealed = {row["slot"]: row["ciphertext"] for row in query("SELECT slot, ciphertext FROM secrets")}
    db.init()
    assert {row["slot"]: row["ciphertext"] for row in query("SELECT slot, ciphertext FROM secrets")} == sealed
    # and it is gated by the version number: settings written by hand afterwards are not rewritten behind anyone's back
    with sqlite3.connect(config.DB_PATH) as connection:
        connection.execute("UPDATE scrapers SET config = ? WHERE id = 2", (json.dumps({"api_headers": {"X": "hand-written-1"}}),))
    db.init()
    assert query("SELECT config FROM scrapers WHERE id = 2")[0]["config"] == json.dumps({"api_headers": {"X": "hand-written-1"}})


def test_a_new_database_needs_no_key_and_does_not_touch_the_credential_store(world, monkeypatch):
    store = FakeStore()
    previous = keyring.get_keyring()
    keyring.set_keyring(store)
    try:
        monkeypatch.setattr(config, "SECRET_STORE", "auto")
        db.init()
        assert query("PRAGMA user_version")[0]["user_version"] == migrations.LATEST
        assert not store.items and not (world / ".secret_key").exists()
    finally:
        keyring.set_keyring(previous)


def test_scrapers_without_keys_do_not_create_a_key(world):
    old_database(world)
    with sqlite3.connect(config.DB_PATH) as connection:
        connection.execute("DELETE FROM scrapers WHERE id = 1")
    db.init()
    assert not (world / ".secret_key").exists()


def test_nothing_changes_when_the_secret_store_cannot_be_used(world, monkeypatch):
    old_database(world)
    settings_before = query("SELECT id, config FROM scrapers ORDER BY id")
    snapshots_before = query("SELECT id, config FROM runs ORDER BY id")
    logs_before = {path.name: path.read_bytes() for path in (world / "logs").iterdir()}
    previous = keyring.get_keyring()
    keyring.set_keyring(keyring.backends.fail.Keyring())
    monkeypatch.setattr(config, "SECRET_STORE", "os")
    try:
        with pytest.raises(migrations.MigrationError, match="secret store can't be used"):
            db.init()
    finally:
        keyring.set_keyring(previous)
    assert query("PRAGMA user_version")[0]["user_version"] == 0
    assert query("SELECT id, config FROM scrapers ORDER BY id") == settings_before  # exactly as it was
    assert query("SELECT id, config FROM runs ORDER BY id") == snapshots_before
    assert {path.name: path.read_bytes() for path in (world / "logs").iterdir()} == logs_before
    assert not (world / ".secret_key").exists()
    # fixing the setting and starting again completes the job
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    db.init()
    assert HEADER_KEY.encode() not in database_bytes(world)


def test_an_interrupted_cleanup_is_finished_at_the_next_start(world):
    old_database(world)
    db.init()
    db.meta_set(migrations.NEEDS_COMPACT, "1")  # as if the app had stopped before the file was compacted
    db.init()
    assert db.meta_get(migrations.NEEDS_COMPACT) is None
    assert not (world / "scrapedesk.db-wal").exists() or (world / "scrapedesk.db-wal").stat().st_size == 0


def test_a_file_that_cannot_be_cleaned_is_reported_and_the_rest_goes_on(world, monkeypatch, caplog):
    old_database(world)
    original = Path.read_bytes

    def refuse(path):
        if path.name == "run_1.log":
            raise PermissionError("in use")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with caplog.at_level(logging.WARNING, logger="scrapedesk"):
        db.init()
    assert "run_1.log" in caplog.text and "Delete the file" in caplog.text
    assert HEADER_KEY.encode() not in database_bytes(world)  # the database itself was still migrated
    assert vault.reveal(db.get_scraper(1)["config"], 1)["api_headers"]["X-Demo-Key"] == HEADER_KEY


def test_a_damaged_record_does_not_stop_the_migration(world):
    old_database(world)
    with sqlite3.connect(config.DB_PATH) as connection:
        connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES ('this is not json', 'x', 'x')")
        connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES ('[1, 2]', 'x', 'x')")
    db.init()
    assert vault.reveal(db.get_scraper(1)["config"], 1)["api_headers"]["X-Demo-Key"] == HEADER_KEY
    assert query("SELECT config FROM scrapers WHERE id = 3")[0]["config"] == "this is not json"  # left as it was


# ---------------------------------------------------------------- the whole app, started on an old database

def test_the_app_starts_on_an_old_database_and_the_scraper_still_works(tmp_path):
    port = free_port()
    data = tmp_path / "data"
    (data / "logs").mkdir(parents=True)
    old = f"http://127.0.0.1:{port}/demo/api/businesses"
    # the practice API wants the header X-Demo-Key: demo-secret-key
    old_database(data, start_url=old)
    connection = sqlite3.connect(data / "scrapedesk.db")
    settings = {"name": "practice api", "mode": "api", "start_url": old, "api_item_path": "results", "delay": 0.1,
                "api_fields": [{"name": "name", "path": "name"}, {"name": "city", "path": "city"}],
                "api_headers": {"X-Demo-Key": "demo-secret-key"}, "api_params": {}}
    connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES (?, 'x', 'x')", (json.dumps(settings),))
    connection.commit()
    connection.close()

    environment = {**os.environ, "PORT": str(port), "DATA_DIR": str(data), "OPEN_BROWSER": "0", "HOST": "127.0.0.1"}
    app = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
    try:
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-ScrapeDesk": "1"}, timeout=60, trust_env=False)
        for _ in range(150):
            try:
                client.get("/api/meta").raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise AssertionError("the app did not start on the old database")
        listed = {scraper["id"]: scraper["config"] for scraper in client.get("/api/scrapers").json()}
        assert listed[3]["api_headers"] == {"X-Demo-Key": vault.MARKER}  # the dashboard only ever sees the placeholder
        assert "demo-secret-key" not in json.dumps(listed)
        run_id = client.post("/api/scrapers/3/run").json()["run_id"]
        for _ in range(200):
            run = client.get(f"/api/runs/{run_id}").json()
            if run["status"] not in ("queued", "running"):
                break
            time.sleep(0.3)
        assert (run["status"], run["items"]) == ("completed", 3), run  # the saved key still unlocks the practice API
        assert "demo-secret-key" not in client.get(f"/api/runs/{run_id}/log").json()["log"]
    finally:
        app.terminate()
        output = app.communicate(timeout=30)[0]
    assert "demo-secret-key" not in output and HEADER_KEY not in output
    stored = b"".join(path.read_bytes() for path in data.glob("scrapedesk.db*"))
    assert not any(secret.encode() in stored for secret in ("demo-secret-key", HEADER_KEY, PARAM_KEY, OLD_KEY))


def test_a_database_from_before_data_files_keeps_everything_and_gets_the_new_table(tmp_path):
    """Milestone 2F added one table (`files`). A database made without it must open as it is, keep every scraper, run and
    row byte for byte, show the old run with the new sorting and exports, and take its first upload."""
    port = free_port()
    data = tmp_path / "data"
    (data / "logs").mkdir(parents=True)
    before_2f = re.sub(r"CREATE TABLE IF NOT EXISTS files \(.*?\n\);\n", "", db.SCHEMA, flags=re.DOTALL)
    assert "CREATE TABLE IF NOT EXISTS files" not in before_2f and "CREATE TABLE IF NOT EXISTS items" in before_2f
    settings = {"name": "shop", "mode": "http", "start_url": "https://shop.example.test/", "item_selector": ".product",
                "fields": [{"name": "title", "selector": "h2", "type": "text"}, {"name": "price", "selector": ".price", "type": "text"}]}
    rows = [{"title": f"Item {number}", "price": f"{number}.50"} for number in (1, 2, 3)]
    connection = sqlite3.connect(data / "scrapedesk.db")
    connection.executescript(before_2f)
    connection.execute("PRAGMA user_version = 1")
    connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES (?, 'x', 'x')", (json.dumps(settings),))
    connection.execute("INSERT INTO runs (scraper_id, config, source, status, created_at, started_at, finished_at, pages, items)"
                       " VALUES (1, ?, 'manual', 'completed', 'x', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:05+00:00', 1, 3)",
                       (json.dumps(settings),))
    for row in rows:
        digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        connection.execute("INSERT INTO items (run_id, data, hash) VALUES (1, ?, ?)", (json.dumps(row), digest))
    connection.commit()

    def old_tables(handle) -> list:
        return [tuple(entry) for table in ("scrapers", "runs", "items") for entry in handle.execute(f"SELECT * FROM {table} ORDER BY 1")]

    saved = old_tables(connection)
    connection.close()

    environment = {**os.environ, "PORT": str(port), "DATA_DIR": str(data), "OPEN_BROWSER": "0", "HOST": "127.0.0.1"}
    app = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
    try:
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-ScrapeDesk": "1"}, timeout=60, trust_env=False)
        for _ in range(150):
            try:
                client.get("/api/meta").raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise AssertionError("the app did not start on the database from before data files")
        scrapers = client.get("/api/scrapers").json()
        assert [entry["config"]["name"] for entry in scrapers] == ["shop"]
        assert scrapers[0]["source_label"] == "https://shop.example.test/" and scrapers[0]["config"]["mode"] == "http"
        listed = client.get("/api/runs/1/items", params={"sort": "title", "direction": "desc"}).json()
        assert listed["total"] == 3 and [row["title"] for row in listed["rows"]] == ["Item 3", "Item 2", "Item 1"]
        assert client.get("/api/runs/1/items", params={"q": "Item 2"}).json()["total"] == 1
        exported = client.get("/api/runs/1/export", params={"format": "csv"}).text.lstrip("\ufeff").splitlines()
        assert exported[0].split(",")[:2] == ["title", "price"] and len(exported) == 4
        assert client.get("/api/runs/1/changes").json() == {"previous_run": None}
        assert client.get("/api/files").json() == []
        sent = client.post("/api/files/upload", params={"name": "first.csv"}, content=b"id,city\n1,Irbid\n")
        assert sent.status_code == 201
        assert [entry["name"] for entry in client.get("/api/files").json()] == ["first.csv"]
    finally:
        app.terminate()
        app.communicate(timeout=30)
    connection = sqlite3.connect(data / "scrapedesk.db")
    try:
        tables = {name for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert "files" in tables and {"scrapers", "runs", "items", "secrets", "meta"} <= tables
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1  # nothing was migrated: the table is only added
        assert old_tables(connection) == saved
    finally:
        connection.close()


def test_start_up_explains_a_problem_with_the_secret_store_in_one_sentence(tmp_path):
    data = tmp_path / "data"
    (data / "logs").mkdir(parents=True)
    old_database(data)
    environment = {**os.environ, "DATA_DIR": str(data), "PORT": str(free_port()), "OPEN_BROWSER": "0", "SECRET_STORE": "os",
                   "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring"}  # a computer without a credential store
    finished = subprocess.run([sys.executable, "run.py"], cwd=ROOT, env=environment, capture_output=True, text=True, timeout=60)
    assert finished.returncode != 0
    assert "can't start yet" in finished.stderr and "secret store can't be used" in finished.stderr
    assert "Traceback" not in finished.stderr and HEADER_KEY not in finished.stdout + finished.stderr
    stored = b"".join(path.read_bytes() for path in data.glob("scrapedesk.db*"))
    assert HEADER_KEY.encode() in stored  # nothing was changed: the old data is exactly as it was


def test_start_up_warns_when_the_test_only_exemption_is_on(tmp_path):
    port = free_port()
    environment = {**os.environ, "DATA_DIR": str(tmp_path), "PORT": str(port), "OPEN_BROWSER": "0",
                   "SCRAPEDESK_TEST_ALLOW_LOCAL": "127.0.0.1:4321"}
    app = subprocess.Popen([sys.executable, "-u", "run.py"], cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
    try:
        assert "running at" in app.stdout.readline()  # the normal output is unchanged...
        warning = app.stderr.readline()  # ...and the warning is on the error stream
    finally:
        app.terminate()
        app.wait(timeout=30)
        app.stdout.close()
        app.stderr.close()
    assert "SCRAPEDESK_TEST_ALLOW_LOCAL" in warning and "automated tests only" in warning, warning
