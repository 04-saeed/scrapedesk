"""Starts scraping processes, runs the schedule and stops jobs."""

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from app import config, db
from app.engine.extract import NOT_FOUND, looks_like_challenge

log = logging.getLogger("scrapedesk")
FETCH_TIMEOUT = 90


class FetchError(Exception):
    pass


def worker_command(*arguments: str) -> list[str]:
    return [sys.executable, "-m", "app.engine.worker", *arguments]


def worker_environment() -> dict:
    return {**os.environ, "PYTHONUTF8": "1"}  # avoids encoding crashes on Windows


def hide_request_secrets(text: str, source) -> str:
    """config.hide_secrets(), plus this scraper's own API headers/params - an
    Authorization token or API key must never land in a log or error message."""
    text = config.hide_secrets(text)
    values = {**getattr(source, "api_headers", {}), **getattr(source, "api_params", {})}
    for value in values.values():
        if len(value) >= 4:  # shorter strings would blank out ordinary words
            text = text.replace(value, "[hidden]")
    return text


def fetch_page(source, wait_for: str = "") -> dict:
    """Load one page in a worker process. Used by Test, Auto-detect and AI suggest."""
    with tempfile.TemporaryDirectory() as folder:
        request_file, result_file = Path(folder, "request.json"), Path(folder, "result.json")
        request = {"source": source.model_dump(include={
            "start_url", "mode", "obey_robots", "use_proxy", "scroll_times",
            "api_source", "api_headers", "api_params"}), "wait_for": wait_for}
        request_file.write_text(json.dumps(request), encoding="utf-8")
        try:
            finished = subprocess.run(
                worker_command("fetch", str(request_file), str(result_file)), cwd=config.ROOT,
                env=worker_environment(), capture_output=True, timeout=FETCH_TIMEOUT, check=False)
        except subprocess.TimeoutExpired as error:
            raise FetchError("The page took too long to load.") from error
        if not result_file.exists():
            stderr = hide_request_secrets(finished.stderr.decode("utf-8", errors="replace"), source)
            (config.LOG_DIR / "last_test.log").write_text(stderr, encoding="utf-8")
            raise FetchError("The page loader stopped unexpectedly. See data/logs/last_test.log.")
        result = json.loads(result_file.read_text(encoding="utf-8"))

    page = result["page"]
    if page is None:
        raise FetchError(result["error"] or "The page could not be loaded.")
    status = page["status"]
    if status in (401, 403, 429) or (status == 503 and looks_like_challenge(page["html"])):
        raise FetchError("The site refused the request or showed a CAPTCHA. ScrapeDesk doesn't get around these.")
    if status == 404:
        raise FetchError(NOT_FOUND)
    if status >= 400:
        raise FetchError(f"The site returned error {status}.")
    return page


class Dispatcher:
    """A background thread that turns queued runs into worker processes."""

    def __init__(self):
        self.processes: dict[int, subprocess.Popen] = {}
        self.stopping: dict[int, float] = {}
        self.lock = threading.RLock()
        self.halt = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        db.recover_interrupted()
        self.halt.clear()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def shutdown(self) -> None:
        self.halt.set()
        if self.thread:
            self.thread.join(timeout=5)
        with self.lock:
            for process in self.processes.values():
                process.kill()
            self.processes.clear()
        db.recover_interrupted()

    def _loop(self) -> None:
        while not self.halt.wait(0.5):
            try:
                self.tick()
            except Exception:
                log.exception("Dispatcher error")

    def tick(self) -> None:
        with self.lock:
            self._collect_finished()
            self._queue_scheduled()
            self._start_queued()

    def queue(self, scraper: dict, source: str = "manual") -> int:
        """Queue a run, or return the one already waiting for this scraper."""
        with self.lock:
            active = db.active_run(scraper["id"])
            if active:
                return active["id"]
            return db.create_run(scraper["id"], scraper["config"], source)

    def stop(self, run_id: int) -> None:
        with self.lock:
            db.finish_run(run_id, "stopped", "Stopped by you.")
            process = self.processes.get(run_id)
            if process:
                process.terminate()
                self.stopping[run_id] = time.monotonic()

    def stop_and_wait(self, run_id: int, timeout: float = 10) -> None:
        """Like stop(), but blocks until the worker process has actually exited.

        Used before deleting a scraper: its run's log file would otherwise still be
        open on Windows, and the delete would silently leave it behind on disk.
        """
        with self.lock:
            db.finish_run(run_id, "stopped", "Stopped by you.")
            process = self.processes.pop(run_id, None)
            self.stopping.pop(run_id, None)
            if not process:
                return
            process.terminate()
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def _collect_finished(self) -> None:
        for run_id, process in list(self.processes.items()):
            if process.poll() is None:
                if run_id in self.stopping and time.monotonic() - self.stopping[run_id] > 10:
                    process.kill()
                continue
            del self.processes[run_id]
            self.stopping.pop(run_id, None)
            # Does nothing if the worker already recorded its own result.
            db.finish_run(run_id, "failed", "The scraper stopped unexpectedly. Open the log for details.")

    def _queue_scheduled(self) -> None:
        for scraper in db.due_scrapers():
            if db.active_run(scraper["id"]):
                continue  # still running: try again next tick, don't push the schedule forward
            db.create_run(scraper["id"], scraper["config"], "schedule")
            db.set_next_run(scraper["id"], db.now(scraper["config"]["schedule_minutes"]))

    def _start_queued(self) -> None:
        free = config.MAX_CONCURRENT_RUNS - len(self.processes)
        if free <= 0:
            return
        for run_id in db.queued_run_ids(free):
            if not db.mark_running(run_id):
                continue
            with open(config.LOG_DIR / f"run_{run_id}.log", "wb") as log_file:
                self.processes[run_id] = subprocess.Popen(
                    worker_command("run", str(run_id)), cwd=config.ROOT, env=worker_environment(),
                    stdout=log_file, stderr=subprocess.STDOUT)
