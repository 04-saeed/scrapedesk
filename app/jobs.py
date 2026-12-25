"""Starts scraping processes, runs the schedule and stops jobs."""

import hashlib
import hmac
import json
import logging
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from app import config, db, processes, redact, vault
from app.engine import apirequest
from app.engine.extract import NOT_FOUND, looks_like_challenge
from app.files import prepare

log = logging.getLogger("scrapedesk")
FETCH_TIMEOUT = 90
INSPECT_TIMEOUT = 300  # a data file preview: downloading, unpacking and reading the first rows
RATE_LIMITED = ("The server answered HTTP 429 (too many requests). Wait a while and try again, or ask the site for "
                "an official API or data export.")


# What a one-page test sends to its worker (the API headers and parameters go separately, on standard input).
FETCH_FIELDS = {"start_url", "mode", "obey_robots", "use_proxy", "scroll_times", "api_source", "api_embedded_selector",
                "api_method", "api_post_authorized", "api_body_type", "api_body", "api_variables", "api_operation",
                "api_auth_type", "api_auth_name", "restrict_redirects_to_origin", "browser",
                "workflow", "workflow_authorized", "profile_id"}


class FetchError(Exception):
    pass


_CACHE_KEY = secrets.token_bytes(32)  # lives only as long as the app: the previews it names are short-lived too


def cache_token(options: "prepare.Options") -> str:
    """A name for the downloaded copy of a remote file, the same for the same address, parameters and headers and
    different for anything else. It is a keyed hash, so it reveals nothing about a key that is part of the request."""
    description = json.dumps([options.url, sorted(options.params.items()), sorted(options.headers.items())])
    return hmac.new(_CACHE_KEY, description.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def worker_command(*arguments: str) -> list[str]:
    return [sys.executable, "-m", "app.engine.worker", *arguments]


def worker_environment() -> dict:
    return {**os.environ, "PYTHONUTF8": "1", "DATA_DIR": str(config.DATA_DIR.resolve())}


def fetch_page(source, wait_for: str = "") -> dict:
    """Load one page in a worker process. Used by Test, Auto-detect and AI suggest.

    `source` carries the real API headers and parameters (the caller resolved any saved ones). They
    reach the worker on its standard input; the request file holds everything else."""
    secret_values = [part for value in (*source.api_headers.values(), *source.api_params.values())
                     for part in redact.secret_parts(value)]
    keys = json.dumps({"headers": source.api_headers, "params": source.api_params}).encode("utf-8")
    with tempfile.TemporaryDirectory() as folder:
        request_file, result_file = Path(folder, "request.json"), Path(folder, "result.json")
        request = {"source": source.model_dump(include=FETCH_FIELDS), "wait_for": wait_for}
        request_file.write_text(json.dumps(request), encoding="utf-8")
        worker = processes.start(worker_command("fetch", str(request_file), str(result_file)), kind="fetch",
                                 ident=uuid.uuid4().hex[:12], cwd=config.ROOT, environment=worker_environment(),
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                _, stderr_bytes = worker.process.communicate(input=keys, timeout=FETCH_TIMEOUT)
            except subprocess.TimeoutExpired as error:
                worker.stop()  # the worker and the browser it started
                raise FetchError("The page took too long to load.") from error
        finally:
            worker.clean_up()
        if not result_file.exists():
            stderr = redact.redact(stderr_bytes.decode("utf-8", errors="replace"), extra=secret_values)
            if source.profile_id:
                raise FetchError("Could not open the signed-in page. Check the browser session.")
            (config.LOG_DIR / "last_test.log").write_text(stderr, encoding="utf-8")
            raise FetchError("The page loader stopped unexpectedly. See data/logs/last_test.log.")
        payload = result_file.read_text(encoding="utf-8")
        if source.profile_id:
            try:
                payload = vault.decrypt(payload)
            except vault.VaultError:
                raise FetchError("Could not read the signed-in preview.") from None
        result = json.loads(payload)

    page = result["page"]
    if page is None:
        raise FetchError(redact.redact(result["error"] or "The page could not be loaded.", extra=secret_values))
    status = page["status"]
    if status == 429 or (status == 503 and result.get("rate_limited")):
        raise FetchError(redact.redact(result.get("rate_limited") or RATE_LIMITED, extra=secret_values))
    if source.mode == "api" and status in (401, 403):
        challenge = (page.get("headers") or {}).get("www-authenticate", "")
        raise FetchError(redact.redact(apirequest.credentials_message(status, source.api_auth_type, challenge),
                                       extra=secret_values))
    if status in (401, 403) or (status == 503 and looks_like_challenge(page["html"])):
        raise FetchError("The site refused the request or showed a CAPTCHA. ScrapeDesk doesn't get around these.")
    if status == 404:
        raise FetchError(NOT_FOUND)
    if status >= 400:
        raise FetchError(f"The site returned error {status}.")
    return page


def inspect_file(options: "prepare.Options") -> dict:
    """Preview a data file in a worker process (the file is not trusted, so it is never read inside the dashboard).
    `options` carries the real login headers and parameters; they reach the worker on its standard input."""
    secret_values = [part for value in (*options.headers.values(), *options.params.values())
                     for part in redact.secret_parts(value)]
    keys = json.dumps({"headers": options.headers, "params": options.params}).encode("utf-8")
    with tempfile.TemporaryDirectory() as folder:
        request_file, result_file = Path(folder, "request.json"), Path(folder, "result.json")
        request_file.write_text(json.dumps({"options": options.without_secrets()}), encoding="utf-8")
        worker = processes.start(worker_command("inspect", str(request_file), str(result_file)), kind="inspect",
                                 ident=uuid.uuid4().hex[:12], cwd=config.ROOT, environment=worker_environment(),
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                _, stderr_bytes = worker.process.communicate(input=keys, timeout=INSPECT_TIMEOUT)
            except subprocess.TimeoutExpired as error:
                worker.stop()
                raise FetchError("Reading the file took too long, so it was stopped.") from error
        finally:
            worker.clean_up()
        if not result_file.exists():
            stderr = redact.redact(stderr_bytes.decode("utf-8", errors="replace"), extra=secret_values)
            (config.LOG_DIR / "last_test.log").write_text(stderr, encoding="utf-8")
            raise FetchError("The file reader stopped unexpectedly. See data/logs/last_test.log.")
        return json.loads(result_file.read_text(encoding="utf-8"))


class Dispatcher:
    """A background thread that turns queued runs into worker processes."""

    def __init__(self):
        self.workers: dict[int, processes.Worker] = {}
        self.stopping: dict[int, float] = {}
        self.lock = threading.RLock()
        self.halt = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        # Order matters. Mark the runs of the earlier session interrupted FIRST: a leftover worker that is asked to exit
        # may close politely and try to record a result, and a run that is no longer "running" refuses that write (and
        # every row or page it would still save). Reaping first let it report "completed" for a crawl that was cut short.
        db.recover_interrupted()
        processes.reap_leftovers()  # workers (and browsers) an earlier session left running
        self.halt.clear()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def shutdown(self) -> None:
        self.halt.set()
        if self.thread:
            self.thread.join(timeout=5)
        with self.lock:
            # Same rule as start(): mark the runs interrupted before the workers are asked to exit, so a worker that
            # closes politely cannot record a finished crawl for work that was cut short.
            db.recover_interrupted()
            for run_id, worker in list(self.workers.items()):
                worker.stop(grace=2)
                worker.clean_up()
            self.workers.clear()
        db.recover_interrupted()  # a run queued while this was happening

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
        """Mark the run stopped and ask its worker, and the browser it started, to exit."""
        with self.lock:
            db.finish_run(run_id, "stopped", "Stopped by you.")
            worker = self.workers.get(run_id)
            if worker:
                worker.ask_to_stop()
                self.stopping[run_id] = time.monotonic()

    def resources(self, run_id: int) -> dict | None:
        with self.lock:
            worker = self.workers.get(run_id)
        return worker.resources() if worker else None

    def pause(self, run_id: int) -> bool:
        with self.lock:
            if not db.pause_run(run_id):
                return False
            self._retire(run_id)
            return True

    def resume(self, run_id: int, profile_id=None) -> bool:
        with self.lock:
            run = db.get_run(run_id)
            if not run or run["status"] not in db.RESUMABLE:
                return False
            self._retire(run_id)
            return db.resume_run(run_id, profile_id)

    def _retire(self, run_id: int, timeout=10) -> None:
        worker = self.workers.get(run_id)
        if worker:
            worker.stop(grace=min(timeout, processes.GRACE_SECONDS))
            if worker.process.poll() is None:
                raise RuntimeError("Worker still closing. Try again shortly.")
            worker.clean_up()
            self.workers.pop(run_id, None)
        self.stopping.pop(run_id, None)

    def stop_and_wait(self, run_id: int, timeout: float = 10) -> None:
        """Like stop(), but blocks until the worker process has actually exited.

        Used before deleting a scraper: its run's log file would otherwise still be
        open on Windows, and the delete would silently leave it behind on disk.
        """
        with self.lock:
            db.finish_run(run_id, "stopped", "Stopped by you.")
            self._retire(run_id, timeout)

    def _collect_finished(self) -> None:
        for run_id, worker in list(self.workers.items()):
            if worker.process.poll() is None:
                now = time.monotonic()
                if run_id not in self.stopping and worker.deadline is not None and now >= worker.deadline:
                    db.finish_run(run_id, "stopped", "Time limit reached. Rows already saved are available.")
                    self.stopping[run_id] = now
                    worker.ask_to_stop()
                elif run_id in self.stopping and now - self.stopping[run_id] > 10:
                    worker.stop(grace=0)  # asked politely, nothing happened: force it
                continue
            del self.workers[run_id]
            self.stopping.pop(run_id, None)
            worker.clean_up()  # a browser can outlive a worker that crashed
            # Does nothing if the worker already recorded its own result.
            db.pause_run(run_id, "interrupted", "The worker exited unexpectedly. Check the log before resuming.")

    def _queue_scheduled(self) -> None:
        for scraper in db.due_scrapers():
            db.queue_due(scraper["id"])

    def _start_queued(self) -> None:
        free = config.MAX_CONCURRENT_RUNS - len(self.workers)
        if free <= 0:
            return
        for run_id in db.queued_run_ids(free):
            if not db.mark_running(run_id):
                continue
            run = db.get_run(run_id)
            if run is None:
                continue  # removed after the queue claim
            try:  # the saved keys of this scraper, decrypted just now, for this worker only
                keys = vault.worker_payload(run["config"], run["scraper_id"])
            except vault.VaultError as problem:
                db.finish_run(run_id, "failed", str(problem))
                continue
            cfg = run["config"]
            if cfg.get("mode") in ("http", "api") and not cfg.get("detail_depth") and cfg.get("max_pages", 1) > 1:
                try:
                    vault.seal_private("")  # initialize once, under the dispatch lock
                except vault.VaultError:
                    pass  # a public scraper can still run with row-level recovery
            try:
                with open(config.LOG_DIR / f"run_{run_id}.log", "ab") as log_file:
                    worker = processes.start(
                        worker_command("run", str(run_id)), kind="run", ident=run_id, cwd=config.ROOT,
                        environment=worker_environment(), stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL if run["config"].get("profile_id") else log_file,
                        stderr=subprocess.STDOUT)
            except OSError:
                db.finish_run(run_id, "failed", "Could not start the worker. Check disk space and folder permissions.")
                continue
            self.workers[run_id] = worker
            if limit := run["config"].get("max_runtime_seconds"):
                worker.deadline = time.monotonic() + limit
            processes.feed(worker, json.dumps(keys).encode("utf-8"))
