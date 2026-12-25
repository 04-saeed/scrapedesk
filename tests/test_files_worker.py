"""File scrapers through the real machinery of a run: the dispatcher starts a worker process, the worker imports the file, and
the answers (the run's status and message, its rows, its log) are what the dashboard shows.

Nothing here talks to a live website; remote files come from throw-away servers on this computer. The login key used in these
tests is made of letters nobody would put in a message by accident, so finding it anywhere is a failure."""

import json
import subprocess
import sys
import time

import pytest
from conftest import ROOT
from netsupport import Site, reply

from app import config, db, vault
from app.demo import datafiles as practice
from app.files import store
from app.jobs import Dispatcher
from app.models import ScraperConfig

KEY = "zk-4f9d1c7e-VAULT-b8a2e5"  # a login key


@pytest.fixture
def machinery(monkeypatch):
    """A dispatcher whose workers use this test's own data folder (and not the person's)."""
    monkeypatch.setenv("DATA_DIR", str(config.DATA_DIR))
    (config.DATA_DIR / "logs").mkdir(exist_ok=True)
    db.init()
    dispatcher = Dispatcher()
    yield dispatcher
    dispatcher.shutdown()


def upload(content: bytes, name: str) -> str:
    sender = store.Upload(name, 10 ** 10)
    sender.write(content)
    return sender.finish()["id"]


def scraper_for(**settings) -> dict:
    """Saved the way the app saves it: login keys are encrypted and replaced by a marker."""
    model = ScraperConfig(name="file test", mode="file", **settings)
    clean, keys = vault.protect(model.model_dump(), None)
    return db.get_scraper(db.create_scraper(clean, None, keys))


def finish(dispatcher: Dispatcher, scraper: dict, timeout: float = 90) -> dict:
    run_id = dispatcher.queue(scraper)
    deadline = time.time() + timeout
    while time.time() < deadline:
        dispatcher.tick()
        run = db.get_run(run_id)
        if run["status"] not in ("queued", "running") and run_id not in dispatcher.workers:
            return run
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish: {db.get_run(run_id)}")


def log_of(run: dict) -> str:
    return (config.LOG_DIR / f"run_{run['id']}.log").read_text(encoding="utf-8", errors="replace")


def everything_written(run: dict) -> str:
    """Every place the key could end up: the run, its rows, its log, the saved scraper and the whole database file."""
    parts = [json.dumps(run), json.dumps(db.all_items(run["id"])), log_of(run), json.dumps(db.get_scraper(run["scraper_id"]))]
    parts.append(config.DB_PATH.read_bytes().decode("latin-1"))
    for wal in config.DATA_DIR.glob("scrapedesk.db-*"):
        parts.append(wal.read_bytes().decode("latin-1"))
    return "\n".join(parts)


# ---------------------------------------------------------------- an uploaded file

def test_an_uploaded_file_is_imported_by_a_worker_process(machinery):
    file_id = upload(practice.csv_bytes(), "permits.csv")
    run = finish(machinery, scraper_for(file_id=file_id))
    assert run["status"] == "completed", run
    assert (run["items"], run["pages"]) == (40, 1)
    assert run["message"].startswith("Read 40 rows; saved 40.") and "formula" in run["message"]  # what the file held is told
    rows = db.all_items(run["id"])
    assert rows[0]["permit_id"] == "P-0001" and rows[0]["source_url"] == "upload:permits.csv"
    assert len(log_of(run)) < 2000  # an import is quiet: no page-by-page chatter


def test_the_choices_of_the_scraper_reach_the_worker(machinery):
    file_id = upload(practice.xlsx_bytes(), "permits.xlsx")
    run = finish(machinery, scraper_for(file_id=file_id, file_sheet="Permits",
                                        file_columns=[{"source": "permit_id", "name": "ID"},
                                                      {"source": "status", "name": "State"}],
                                        file_filters=[{"column": "State", "op": "equals", "value": "Open"}]))
    assert run["status"] == "completed", run
    rows = db.all_items(run["id"])
    assert rows and {row["State"] for row in rows} == {"Open"} and list(rows[0]) == ["ID", "State", "source_url", "scraped_at"]
    assert run["items"] == len(rows) < 40


def test_a_file_that_is_gone_fails_the_run_with_a_clear_message(machinery):
    file_id = upload(practice.csv_bytes(), "gone.csv")
    scraper = scraper_for(file_id=file_id)
    store.path_for(file_id).unlink()  # the data folder was tidied by hand
    db.delete_file_row(file_id)
    run = finish(machinery, scraper)
    assert run["status"] == "failed" and "uploaded file" in run["message"].lower() and not db.all_items(run["id"])


def test_a_file_with_nothing_in_it_fails_the_run_and_says_so(machinery):
    file_id = upload(b"id,city\n", "empty.csv")
    run = finish(machinery, scraper_for(file_id=file_id))
    assert run["status"] == "failed" and "no data rows" in run["message"] and run["items"] == 0


def test_a_file_that_breaks_half_way_ends_partial_with_what_was_read_and_says_so(machinery):
    # Every scraper that saved rows and then met a problem ends "partial" (the app's word for it), with the reason.
    cut = b'[{"id": 1, "city": "Amman"}, {"id": 2, "city": "Irbid"}, {"id": 3, "city": "Zar'
    run = finish(machinery, scraper_for(file_id=upload(cut, "cut.json")))
    assert run["status"] == "partial" and run["items"] == 2
    assert run["message"].startswith("Stopped early:") and "can't be read" in run["message"]


def test_every_practice_format_runs_through_a_worker(machinery):
    formats = {"permits.csv": practice.csv_bytes(), "permits.tsv": practice.tsv_bytes(),
               "permits.xlsx": practice.xlsx_bytes(), "permits.json": practice.json_bytes(),
               "permits.xml": practice.xml_bytes(), "permits.zip": practice.zip_bytes(),
               "permits.csv.gz": practice.gzip_bytes(), "permits.pdf": practice.pdf_bytes()}
    counts = {}
    for name, content in formats.items():
        run = finish(machinery, scraper_for(file_id=upload(content, name)))
        assert run["status"] == "completed", (name, run)
        counts[name] = run["items"]
    assert counts == {name: 100 if name.endswith(".pdf") else 40 for name in formats}


# ---------------------------------------------------------------- a file on the web, with a login key

def protected_csv(site_requests: list):
    def route(handler):
        site_requests.append({"path": handler.path, "key": handler.headers.get("X-Demo-Key", "")})
        if handler.headers.get("X-Demo-Key") != KEY:
            return reply(handler, 401, b"no key")
        reply(handler, 200, practice.csv_bytes(), "text/csv")
    return route


def test_a_login_key_reaches_the_worker_but_is_never_written_anywhere(machinery, allow):
    asked: list = []
    site = Site({"/data.csv": protected_csv(asked), "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    scraper = scraper_for(start_url=f"{site.url}/data.csv", api_auth_type="api_key_header", api_auth_name="X-Demo-Key",
                          api_headers={"X-Demo-Key": KEY})
    assert KEY not in json.dumps(scraper), "the saved scraper holds only a marker"
    run = finish(machinery, scraper)
    assert run["status"] == "completed" and run["items"] == 40, run
    assert [request["key"] for request in asked if request["path"] == "/data.csv"] == [KEY]  # it was used
    assert KEY not in everything_written(run)
    assert {row["source_url"] for row in db.all_items(run["id"])} == {f"{site.url}/data.csv"}


def test_a_refused_login_fails_the_run_without_repeating_the_key(machinery, allow):
    asked: list = []
    site = Site({"/data.csv": protected_csv(asked), "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    wrong = KEY + "-wrong"
    scraper = scraper_for(start_url=f"{site.url}/data.csv", api_auth_type="api_key_header", api_auth_name="X-Demo-Key",
                          api_headers={"X-Demo-Key": wrong})
    run = finish(machinery, scraper)
    assert run["status"] == "failed" and "401" in run["message"] and "login" in run["message"].lower(), run
    assert wrong not in everything_written(run) and KEY not in everything_written(run)


def test_a_web_file_that_will_not_stop_is_cut_off_by_the_time_guard(machinery, allow, monkeypatch):
    """A server that keeps a download going for ever: the worker stops after MAX_IMPORT_SECONDS and says why."""
    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "text/csv")
        handler.end_headers()
        try:
            handler.wfile.write(b"id,city\n")
            for number in range(600):
                handler.wfile.write(f"{number},Amman\n".encode())
                handler.wfile.flush()
                time.sleep(0.4)
        except OSError:
            pass  # the worker hung up: exactly what should happen

    site = Site({"/drip.csv": drip, "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    monkeypatch.setenv("MAX_IMPORT_SECONDS", "10")
    started = time.monotonic()
    run = finish(machinery, scraper_for(start_url=f"{site.url}/drip.csv"), timeout=60)
    assert run["status"] == "failed", run
    assert "more than 10 seconds" in run["message"] and "MAX_IMPORT_SECONDS" in run["message"]
    assert time.monotonic() - started < 40, "it should stop soon after the limit, not when the server gives up"
    assert not machinery.workers, "the worker process is gone"


# ---------------------------------------------------------------- the preview command

def run_inspect(request: dict, tmp_path, keys: dict | None = None, prefix: str = "", timeout: float = 120) -> dict:
    """The `inspect` command of the worker, started the way the dashboard starts it."""
    request_file, result_file = tmp_path / "request.json", tmp_path / "result.json"
    request_file.write_text(json.dumps(request), encoding="utf-8")
    command = [sys.executable, "-c", prefix + "import sys; from app.engine import worker; "
               "worker.inspect(sys.argv[1], sys.argv[2])", str(request_file), str(result_file)]
    environment = {**__import__("os").environ, "DATA_DIR": str(config.DATA_DIR), "PYTHONUTF8": "1"}
    finished = subprocess.run(command, cwd=ROOT, env=environment, input=json.dumps(keys or {}).encode(),
                              capture_output=True, timeout=timeout)
    answer = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else None
    return {"answer": answer, "code": finished.returncode, "out": finished.stdout.decode(errors="replace"),
            "err": finished.stderr.decode(errors="replace")}


def test_the_preview_command_reads_an_uploaded_file(tmp_path):
    db.init()
    file_id = upload(practice.csv_bytes(), "permits.csv")
    got = run_inspect({"options": {"file_id": file_id}}, tmp_path)
    answer = got["answer"]
    assert got["code"] == 0 and answer["ok"] and answer["kind"] == "csv"
    assert [column["name"] for column in answer["columns"]][:2] == ["permit_id", "address.street"] or \
        answer["columns"][0]["name"] == "permit_id"
    assert len(answer["rows"]) == 40 and answer["rows"][0][0] == "P-0001"


def test_the_preview_command_says_so_when_it_cannot_read_a_file(tmp_path):
    db.init()
    got = run_inspect({"options": {"file_id": upload(b"\x00\x01\x02\x03" * 100, "junk.bin")}}, tmp_path)
    assert got["code"] == 0 and got["answer"]["ok"] is False and got["answer"]["error"]["message"]


def test_the_preview_command_uses_a_login_key_but_keeps_it_out_of_its_answer_and_output(tmp_path, allow):
    asked: list = []
    site = Site({"/data.csv": protected_csv(asked), "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    # the key is not in the request file (see jobs.inspect_file): it arrives on the standard input
    got = run_inspect({"options": {"url": f"{site.url}/data.csv"}}, tmp_path,
                      keys={"headers": {"X-Demo-Key": KEY}, "params": {}})
    assert got["answer"]["ok"], got
    assert [r["key"] for r in asked if r["path"] == "/data.csv"] == [KEY]
    assert KEY not in json.dumps(got)
    assert KEY not in (tmp_path / "request.json").read_text(encoding="utf-8")


def test_a_preview_login_that_is_refused_is_explained_without_the_key(tmp_path, allow):
    asked: list = []
    site = Site({"/data.csv": protected_csv(asked), "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    wrong = KEY + "-wrong"
    got = run_inspect({"options": {"url": f"{site.url}/data.csv"}}, tmp_path,
                      keys={"headers": {"X-Demo-Key": wrong}, "params": {}})
    assert got["answer"]["ok"] is False and "401" in got["answer"]["error"]["message"]
    assert wrong not in json.dumps(got) and KEY not in json.dumps(got)


def test_a_preview_that_takes_too_long_writes_an_answer_and_stops(tmp_path, allow):
    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "text/csv")
        handler.end_headers()
        try:
            handler.wfile.write(b"id,city\n")
            for number in range(600):
                handler.wfile.write(f"{number},Amman\n".encode())
                handler.wfile.flush()
                time.sleep(0.4)
        except OSError:
            pass

    site = Site({"/drip.csv": drip, "/robots.txt": lambda handler: reply(handler, 404)})
    allow(site)
    started = time.monotonic()
    got = run_inspect({"options": {"url": f"{site.url}/drip.csv"}}, tmp_path,
                      prefix="from app.engine import worker as _w; _w.INSPECT_SECONDS = 3; ")
    assert got["code"] == 2 and got["answer"]["ok"] is False and got["answer"]["error"]["code"] == "too_large"
    assert "more than 3 seconds" in got["answer"]["error"]["message"]
    assert time.monotonic() - started < 30
