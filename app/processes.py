"""Starting scraping workers - and stopping them completely, browser included.

A browser-mode worker is a family of programs: the Python worker, Playwright's driver (node)
and Chromium with its helper processes. Stopping only the worker would leave the rest running.
So that cleanup is reliable - and never touches somebody else's programs - every worker is
started with a random, secret TOKEN in its environment. Everything the worker starts inherits
it, and nothing else on the computer has it. To clean up, ScrapeDesk stops

  * the worker's whole family tree, and
  * any other process that carries this worker's token (a child that outlived its parent),

and nothing else. It never matches by program name, so your own Chrome, Edge or Firefox -
or another Chromium started by anything but ScrapeDesk - is never touched.

Each worker is also written to data/workers/ while it runs. If ScrapeDesk itself is killed,
the next start-up reads those files and cleans up whatever was left behind.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import psutil

from app import config

log = logging.getLogger("scrapedesk")

TOKEN_ENV = "SCRAPEDESK_WORKER_TOKEN"
GRACE_SECONDS = 3.0  # how long programs get to exit after a polite stop before they are forced

# Environment variables that must not reach Chromium (or anything a web page could influence).
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH|PROXY", re.IGNORECASE)


def workers_dir() -> Path:
    return config.DATA_DIR / "workers"


# ---------------------------------------------------------------- the environment of the browser

def browser_environment(environment: dict | None = None) -> dict:
    """The environment Chromium is started with: the worker's, minus anything that looks like a
    key, token, password or proxy setting - plus this worker's cleanup token."""
    source = os.environ if environment is None else environment
    cleaned = {name: value for name, value in source.items() if not _SECRET_NAME.search(name)}
    if source.get(TOKEN_ENV):
        cleaned[TOKEN_ENV] = source[TOKEN_ENV]
    return cleaned


# ---------------------------------------------------------------- starting

@dataclass
class Worker:
    """A running worker: the process, its secret cleanup token, and when it started."""

    process: subprocess.Popen
    token: str
    kind: str
    ident: str
    created: float  # epoch seconds, as psutil reports it
    deadline: float | None = None  # monotonic clock, excludes queue time

    def resources(self) -> dict | None:
        """Aggregate current worker tree usage without exposing PIDs or command lines."""
        if self.process.poll() is not None:
            return None
        try:
            root = psutil.Process(self.process.pid)
            if root.create_time() != self.created:
                return None
            family = [root, *root.children(recursive=True)]
        except (psutil.Error, OSError):
            return None
        rss = count = 0
        cpu = 0.0
        for process in family:
            try:
                memory = process.memory_info().rss
                times = process.cpu_times()
            except (psutil.Error, OSError):
                continue
            rss += memory
            cpu += times.user + times.system
            count += 1
        if count:
            return {"processes": count, "rss_bytes": rss, "cpu_seconds": round(cpu, 2)}
        return None

    def stop(self, grace: float = GRACE_SECONDS) -> list[int]:
        return stop_everything(self.process, self.token, grace)

    def ask_to_stop(self) -> list[psutil.Process]:
        return ask_to_stop(self.process, self.token)

    def clean_up(self) -> list[int]:
        """The worker has exited; stop anything it left behind, and forget its record."""
        left = clean_up_after(self.token, self.created - 1)
        forget(self.kind, self.ident)
        return left


def start(command: list[str], *, kind: str, ident: str | int, environment: dict | None = None,
          **popen_arguments) -> Worker:
    """Start a worker with its own secret token and write its record."""
    token = secrets.token_hex(16)
    process = subprocess.Popen(command, env={**(os.environ if environment is None else environment), TOKEN_ENV: token},
                               **popen_arguments)
    try:
        created = psutil.Process(process.pid).create_time()
    except psutil.Error:  # it already exited
        created = time.time() - 5
    worker = Worker(process, token, kind, str(ident), created)
    _write_record(worker)
    return worker


def feed(worker: Worker, data: bytes) -> None:
    """Write `data` to the worker's standard input and close it, without ever making the caller wait for
    the worker to start reading. This is how a worker receives API keys: not in a file, not on the
    command line, not in its environment."""
    def write() -> None:
        try:
            worker.process.stdin.write(data)
            worker.process.stdin.close()
        except (OSError, ValueError):
            pass  # the worker already exited

    threading.Thread(target=write, name="feed-worker", daemon=True).start()


def _record_path(kind: str, ident: str | int) -> Path:
    return workers_dir() / f"{kind}-{ident}.json"


def _write_record(worker: Worker) -> None:
    try:
        workers_dir().mkdir(parents=True, exist_ok=True)
        _record_path(worker.kind, worker.ident).write_text(json.dumps({
            "pid": worker.process.pid, "created": worker.created, "token": worker.token, "kind": worker.kind,
            "id": worker.ident}), encoding="utf-8")
    except OSError:
        log.warning("Could not write the record of worker %s-%s", worker.kind, worker.ident)


def forget(kind: str, ident: str | int) -> None:
    _record_path(kind, ident).unlink(missing_ok=True)


# ---------------------------------------------------------------- finding what belongs to a worker

def _family(process: subprocess.Popen | None) -> list[psutil.Process]:
    """The worker and everything it started, as they are right now."""
    if process is None:
        return []
    try:
        root = psutil.Process(process.pid)
        return [root, *root.children(recursive=True)]
    except psutil.Error:
        return []


def carrying(token: str, started_after: float = 0.0) -> list[psutil.Process]:
    """Every process that has this exact token in its environment. Nothing else qualifies."""
    found = []
    me = os.getpid()
    for candidate in psutil.process_iter():
        try:
            if candidate.pid == me or candidate.create_time() < started_after:
                continue
            if candidate.environ().get(TOKEN_ENV) == token:
                found.append(candidate)
        except (psutil.Error, OSError):  # gone already, or not ours to look at
            continue
    return found


def _each(processes: list[psutil.Process], action: str) -> None:
    for candidate in processes:
        try:
            getattr(candidate, action)()
        except psutil.Error:
            pass


def _unique(*groups: list[psutil.Process]) -> list[psutil.Process]:
    seen, result = set(), []
    for group in groups:
        for candidate in group:
            if candidate.pid not in seen:
                seen.add(candidate.pid)
                result.append(candidate)
    return result


# ---------------------------------------------------------------- stopping

def ask_to_stop(process: subprocess.Popen | None, token: str) -> list[psutil.Process]:
    """Politely stop the worker's whole family without waiting. Returns who was asked."""
    family = _unique(_family(process), carrying(token))
    _each(family, "terminate")
    return family


def stop_everything(process: subprocess.Popen | None, token: str, grace: float = GRACE_SECONDS) -> list[int]:
    """Stop the worker, its whole family and any straggler that carries the token. Returns the
    process ids that did not leave when asked and had to be forced. Blocks for up to `grace`
    seconds (plus a moment for the forced ones)."""
    family = _unique(_family(process), carrying(token))
    _each(family, "terminate")
    _, alive = psutil.wait_procs(family, timeout=grace)
    forced = [candidate.pid for candidate in alive]
    _each(alive, "kill")
    psutil.wait_procs(alive, timeout=GRACE_SECONDS)
    stragglers = carrying(token)  # started while we were stopping the others
    _each(stragglers, "kill")
    psutil.wait_procs(stragglers, timeout=GRACE_SECONDS)
    if process is not None:
        try:
            process.wait(timeout=GRACE_SECONDS)  # reap it, so it doesn't linger as a zombie
        except subprocess.TimeoutExpired:
            log.warning("Worker %s did not exit", process.pid)
    leftover = carrying(token)
    if leftover:
        log.warning("Could not stop %s process(es) of a finished scrape: %s", len(leftover),
                    ", ".join(str(candidate.pid) for candidate in leftover))
    return forced + [candidate.pid for candidate in stragglers]


def clean_up_after(token: str, started_after: float = 0.0) -> list[int]:
    """A worker has exited. Stop anything it left behind (a browser that outlived it)."""
    left = carrying(token, started_after)
    if not left:
        return []
    log.warning("Cleaning up %s process(es) left behind by a finished worker", len(left))
    return stop_everything(None, token, grace=1.0)


def reap_leftovers() -> int:
    """At start-up: stop workers (and their browsers) that an earlier ScrapeDesk left running,
    for example because it was killed. Returns how many records were cleaned up."""
    cleaned = 0
    folder = workers_dir()
    if not folder.exists():
        return 0
    for record_file in folder.glob("*.json"):
        try:
            record = json.loads(record_file.read_text(encoding="utf-8"))
            token, pid = str(record["token"]), int(record["pid"])
        except (OSError, ValueError, KeyError):
            record_file.unlink(missing_ok=True)
            continue
        still_there = None
        try:
            candidate = psutil.Process(pid)
            if abs(candidate.create_time() - float(record.get("created", 0))) < 1.0:
                still_there = candidate  # the same process, not a new one that reused the id
        except psutil.Error:
            pass
        if still_there is not None or carrying(token):
            log.warning("Stopping a worker left over from an earlier session (%s)", record_file.stem)
            _stop_record(still_there, token)
            cleaned += 1
        record_file.unlink(missing_ok=True)
    return cleaned


def _stop_record(root: psutil.Process | None, token: str) -> None:
    family = _unique([root] if root else [], list(root.children(recursive=True)) if root else [], carrying(token))
    _each(family, "terminate")
    _, alive = psutil.wait_procs(family, timeout=GRACE_SECONDS)
    _each(alive, "kill")
    psutil.wait_procs(alive, timeout=GRACE_SECONDS)
    _each(carrying(token), "kill")
