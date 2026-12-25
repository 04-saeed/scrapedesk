"""How API keys travel between the app and the scraping workers: over standard input, never through a file,
the command line or the environment - and what happens when they can't be delivered."""

import io
import json
import sys
from pathlib import Path

import pytest

from app import config, db, jobs, redact, vault
from app.engine import worker
from app.models import PageSource, ScraperConfig

KEY = "demo-secret-key"
OTHER = "second-value-" + "9f3a6b"


@pytest.fixture
def world(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "DB_PATH", data / "scrapedesk.db")
    monkeypatch.setattr(config, "LOG_DIR", data / "logs")
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    vault.reset()
    redact.forget_registered()
    db.init()
    yield data
    vault.reset()
    redact.forget_registered()


def saved_scraper():
    settings = ScraperConfig(name="x", start_url="https://api.example.test/v1", mode="api", api_item_path="r",
                             api_fields=[{"name": "a", "path": "a"}],
                             api_headers={"X-Demo-Key": KEY}, api_params={"token": OTHER}).model_dump()
    clean, encrypted = vault.protect(settings, None)
    return db.get_scraper(db.create_scraper(clean, None, encrypted))


class RecordingWorker:
    """Stands in for processes.start/feed so a test can see what a worker would have been given."""

    def __init__(self, monkeypatch):
        self.started: list[dict] = []
        self.fed: list[bytes] = []
        monkeypatch.setattr(jobs.processes, "start", self.start)
        monkeypatch.setattr(jobs.processes, "feed", lambda worker, data: self.fed.append(data))

    def start(self, command, **kwargs):
        self.started.append({"command": list(command), "environment": dict(kwargs.get("environment") or {}),
                             "stdin": kwargs.get("stdin")})

        class Process:
            pid = 0
            stdin = None

            def poll(self):
                return None

        return jobs.processes.Worker(Process(), "token", "run", "1", 0.0)


# ---------------------------------------------------------------- app -> worker

def test_a_run_gets_its_keys_on_standard_input_and_nowhere_else(world, monkeypatch):
    scraper = saved_scraper()
    recorder = RecordingWorker(monkeypatch)
    dispatcher = jobs.Dispatcher()
    run_id = dispatcher.queue(scraper)
    dispatcher._start_queued()
    assert len(recorder.started) == 1 and recorder.started[0]["stdin"] == jobs.subprocess.PIPE
    assert json.loads(recorder.fed[0]) == {"headers": {"X-Demo-Key": KEY}, "params": {"token": OTHER}}
    where_a_worker_could_look = json.dumps(recorder.started)  # its command line and its environment
    assert KEY not in where_a_worker_could_look and OTHER not in where_a_worker_could_look
    assert KEY not in json.dumps(db.get_run(run_id)["config"])


def test_a_run_whose_keys_cannot_be_unlocked_fails_with_advice_and_starts_nothing(world, monkeypatch):
    scraper = saved_scraper()
    (world / ".secret_key").unlink()
    vault.reset()
    recorder = RecordingWorker(monkeypatch)
    dispatcher = jobs.Dispatcher()
    run_id = dispatcher.queue(scraper)
    dispatcher._start_queued()
    run = db.get_run(run_id)
    assert recorder.started == [] and run["status"] == "failed"
    assert "enter" in run["message"].lower() and KEY not in run["message"]


def test_a_test_fetch_passes_keys_on_standard_input_only(server, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setenv("SCRAPEDESK_APP_PORT", server.url.rsplit(":", 1)[1])  # the practice site is the app under test
    seen = {}
    real_start = jobs.processes.start

    def spy(command, **kwargs):
        seen["command"] = list(command)
        seen["request file"] = Path(command[-2]).read_text(encoding="utf-8")
        seen["environment"] = dict(kwargs.get("environment") or {})
        seen["stdin"] = kwargs.get("stdin")
        return real_start(command, **kwargs)

    monkeypatch.setattr(jobs.processes, "start", spy)
    source = PageSource(start_url=server.url + "/demo/api/businesses", mode="api",
                        api_headers={"X-Demo-Key": KEY}, api_params={"unused": OTHER})
    page = jobs.fetch_page(source)
    assert json.loads(page["html"])["results"]  # the practice API answered, so the worker did receive the key
    assert seen["stdin"] == jobs.subprocess.PIPE
    assert "api_headers" not in seen["request file"] and "api_params" not in seen["request file"]
    for place, content in seen.items():
        assert KEY not in str(content) and OTHER not in str(content), place


def test_a_failed_test_fetch_does_not_leave_the_key_in_last_test_log(server, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    (tmp_path / "logs").mkdir()
    monkeypatch.setattr(jobs, "worker_command", lambda *arguments: [
        sys.executable, "-c", f"import sys; print('boom: key was {KEY}', file=sys.stderr); sys.exit(1)"])
    with pytest.raises(jobs.FetchError, match="last_test.log"):
        jobs.fetch_page(PageSource(start_url="https://api.example.test/", mode="api", api_headers={"X-Demo-Key": KEY}))
    text = (tmp_path / "logs" / "last_test.log").read_text()
    assert KEY not in text and "boom" in text


# ---------------------------------------------------------------- inside the worker

def test_the_worker_reads_keys_from_standard_input(monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"headers": {"A": "one-1234"}, "params": {}})))
    assert worker.read_keys() == {"headers": {"A": "one-1234"}, "params": {}}


@pytest.mark.parametrize("given", ["", "not json", "[1, 2]", "null"])
def test_missing_or_damaged_input_means_no_keys(monkeypatch, given):
    monkeypatch.setattr(sys, "stdin", io.StringIO(given))
    assert worker.read_keys() is None


def test_a_worker_started_in_a_terminal_does_not_wait_for_keys(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

        def read(self, *args):
            raise AssertionError("must not wait for typing")

    monkeypatch.setattr(sys, "stdin", Terminal())
    assert worker.read_keys() is None


def test_the_worker_uses_the_delivered_keys_and_hides_them_from_its_own_output(world):
    redact.forget_registered()
    source = ScraperConfig(name="x", start_url="https://api.example.test/", mode="api", api_item_path="r",
                           api_fields=[{"name": "a", "path": "a"}], api_headers={"X": vault.MARKER}, api_params={"k": vault.MARKER})
    ready = worker.with_keys(source, {"headers": {"X": KEY}, "params": {"k": OTHER}})
    assert ready.api_headers == {"X": KEY} and ready.api_params == {"k": OTHER}
    assert redact.redact(f"sent {KEY} and {OTHER}") == "sent [hidden] and [hidden]"


def test_the_worker_will_not_run_with_a_placeholder_instead_of_a_key(world):
    source = ScraperConfig(name="x", start_url="https://api.example.test/", mode="api", api_item_path="r",
                           api_fields=[{"name": "a", "path": "a"}], api_headers={"X": vault.MARKER})
    assert worker.with_keys(source, None) is None
    assert worker.with_keys(source, {"headers": {"X": vault.MARKER}, "params": {}}) is None


def test_a_run_without_delivered_keys_fails_clearly(world, monkeypatch):
    scraper = saved_scraper()
    run_id = jobs.Dispatcher().queue(scraper)
    db.mark_running(run_id)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    worker.run(run_id)
    run = db.get_run(run_id)
    assert run["status"] == "failed" and run["message"] == worker.MISSING_KEYS


# ---------------------------------------------------------------- messages that are saved

def test_a_run_message_is_cleaned_before_it_is_saved(world):
    scraper = saved_scraper()
    run_id = jobs.Dispatcher().queue(scraper)
    db.finish_run(run_id, "failed", "Could not load https://api.example.test/v1?api_key=abcd1234efgh&page=2")
    assert db.get_run(run_id)["message"] == "Could not load https://api.example.test/v1?api_key=[hidden]&page=2"


def test_values_known_to_the_process_are_hidden_in_a_saved_message(world):
    scraper = saved_scraper()
    run_id = jobs.Dispatcher().queue(scraper)
    redact.register("walrus-secret-5521")
    db.finish_run(run_id, "failed", "The scraper crashed: walrus-secret-5521 was refused")
    assert db.get_run(run_id)["message"] == "The scraper crashed: [hidden] was refused"
