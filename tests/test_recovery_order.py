"""Start-up and shut-down recovery: a run must be fenced off BEFORE its worker is asked to exit.

A worker that is told to exit usually closes politely and tries to record a result. If the app marks the run
"interrupted" only afterwards, that worker has already written "completed" for a crawl that was cut short (seen as an
API crash-restart run that ended "completed" with one page of three). These tests pin the order down without any timing:
the stand-in worker below always closes politely, so with the old order every run of them fails.
"""

import os
import signal
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import ROOT, TEST_ALLOW_LOCAL
from netsupport import Site, reply

from app import config, db, jobs, processes, vault
from app.engine import worker as worker_module

# What a worker does when Scrapy shuts down cleanly after being asked to exit: it records its result and leaves.
POLITE_WORKER = """
import signal, sys, time
from pathlib import Path
from app import db

run_id, ready = int(sys.argv[1]), Path(sys.argv[2])


def close_politely(*_):
    db.finish_run(run_id, "completed", "")
    sys.exit(0)


signal.signal(signal.SIGTERM, close_politely)
ready.write_text("ready")
while True:
    time.sleep(0.05)
"""


def wait_until(check, timeout=20.0, describe=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("timed out waiting for the condition" + (f"\n{describe()}" if describe else ""))


@pytest.fixture
def running_run():
    vault.reset()
    db.init()
    settings = {"start_url": "https://shop.example.org", "item_selector": "li", "fields": [{"name": "value"}]}
    run = db.create_run(db.create_scraper(settings, None), settings, "manual")
    assert db.mark_running(run)
    yield run
    vault.reset()


def start_polite_worker(run_id: int):
    ready = config.DATA_DIR / "polite-worker.ready"
    environment = {**os.environ, "DATA_DIR": str(config.DATA_DIR), "PYTHONUTF8": "1"}
    worker = processes.start([sys.executable, "-c", POLITE_WORKER, str(run_id), str(ready)], kind="run", ident=run_id,
                             cwd=ROOT, environment=environment)
    try:
        wait_until(ready.exists, 30)
    except BaseException:
        worker.stop(grace=1)
        worker.clean_up()
        raise
    return worker


def test_a_recovered_run_refuses_everything_a_stale_worker_still_writes(running_run):
    run = running_run
    assert db.save_page(run, [{"value": "first"}], 1, "checkpoint-1")
    db.recover_interrupted()
    before = (db.get_run(run), db.meta_get(f"checkpoint:{run}"))
    assert before[0]["status"] == "interrupted"

    # A worker of the earlier session that is still alive now tries to record what it was doing.
    for status in ("completed", "partial", "failed", "blocked"):
        db.finish_run(run, status, "late")
    assert not db.pause_run(run, "paused", "late")
    assert not db.save_page(run, [{"value": "late"}], 2, "checkpoint-2")
    assert not db.add_item(run, {"value": "late"})
    db.set_pages(run, 9)
    db.save_meter(run, {"requests": 99})
    db.record_failure(run, "https://shop.example.org/late", "late")

    assert (db.get_run(run), db.meta_get(f"checkpoint:{run}")) == before
    assert db.all_items(run) == [{"value": "first"}]
    assert db.read_meter(run) is None and list(db.failed_urls(run)) == []


def test_start_up_marks_the_run_interrupted_before_it_asks_a_leftover_worker_to_exit(running_run):
    run = running_run
    leftover = start_polite_worker(run)  # started by an earlier session: this dispatcher does not know it
    dispatcher = jobs.Dispatcher()
    try:
        dispatcher.start()
        restored = db.get_run(run)
        assert (restored["status"], restored["message"]) == (
            "interrupted", "The app closed. Check the source before resuming.")
        assert restored["finished_at"] is None
        assert leftover.process.poll() is not None or not processes.carrying(leftover.token)
        assert db.resume_run(run), "an interrupted run stays resumable"
    finally:
        dispatcher.shutdown()
        leftover.stop(grace=1)
        leftover.clean_up()


def test_shutdown_marks_the_run_interrupted_before_it_asks_a_worker_to_exit(running_run):
    run = running_run
    dispatcher = jobs.Dispatcher()
    dispatcher.workers[run] = worker = start_polite_worker(run)
    try:
        dispatcher.shutdown()
        restored = db.get_run(run)
        assert (restored["status"], restored["message"]) == (
            "interrupted", "The app closed. Check the source before resuming.")
        assert dispatcher.workers == {}
        assert not processes.carrying(worker.token)
    finally:
        worker.stop(grace=1)
        worker.clean_up()


def shop_pages(per_page=3, pages=3, hold=0):
    """A three-page shop. Page `hold` is not answered until `release` is set, so a worker can be stopped mid-request."""
    release = threading.Event()

    def shop(handler):
        number = int(parse_qs(urlsplit(handler.path).query).get("page_number", ["1"])[0])
        if number == hold:
            release.wait(120)
        cards = "".join(f"<article class='product-card'><h3>Gadget {(number - 1) * per_page + n}</h3></article>"
                        for n in range(1, per_page + 1))
        more = f'<a rel="next" href="/shop?page_number={number + 1}">Next</a>' if number < pages else ""
        try:
            reply(handler, 200, f"<html><body><main>{cards}{more}</main></body></html>".encode())
        except OSError:
            pass  # the worker that was waiting for this page has gone
    return Site({"/shop": shop}), release


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a worker outright, so there is no polite close")
def test_a_worker_told_to_exit_does_not_report_a_finished_crawl():
    """The real worker, asked to exit while it waits for page two, leaves the run resumable instead of "completed"."""
    vault.reset()
    db.init()
    site, release = shop_pages(hold=2)
    log_path = config.DATA_DIR / "worker.log"
    settings = {"name": "x", "start_url": f"{site.url}/shop", "mode": "http", "delay": 1, "max_pages": 3,
                "item_selector": "article.product-card", "fields": [{"name": "title", "selector": "h3"}]}
    run = db.create_run(db.create_scraper(settings, None), settings, "manual")
    assert db.mark_running(run)
    environment = {**os.environ, "DATA_DIR": str(config.DATA_DIR), "PYTHONUTF8": "1",
                   "SCRAPEDESK_TEST_ALLOW_LOCAL": ",".join([TEST_ALLOW_LOCAL, site.allow])}

    def describe():
        row = db.get_run(run)
        return (f"run: {row['status']!r} items={row['items']} pages={row['pages']} message={row['message']!r}\n"
                f"asked for: {site.paths()}\nworker log:\n{log_path.read_text(errors='replace')[-1500:]}")

    with open(log_path, "wb") as log_file:
        worker = subprocess.Popen([sys.executable, "-m", "app.engine.worker", "run", str(run)], cwd=ROOT, env=environment,
                                  stdin=subprocess.DEVNULL, stdout=log_file, stderr=subprocess.STDOUT)
    try:
        wait_until(lambda: "/shop?page_number=2" in site.paths(), 90, describe)  # page one is saved, page two is awaited
        assert (db.get_run(run)["status"], db.get_run(run)["items"]) == ("running", 3), describe()
        worker.send_signal(signal.SIGTERM)  # what a stop, a restart or "kill" sends
        wait_until(lambda: "shutting down gracefully" in log_path.read_text(errors="replace"), 20, describe)
        release.set()  # Scrapy finishes the request that was under way, then closes
        try:
            worker.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pytest.fail("the worker did not exit after it was asked to\n" + describe())
        finished = db.get_run(run)
        assert finished["status"] == "interrupted", describe()
        assert finished["items"] < 9, "the crawl was cut short\n" + describe()
        assert finished["message"] == worker_module.TERMINATED_MESSAGE
        assert finished["finished_at"] is None
        assert db.resume_run(run), "the run can be resumed from its last saved page"
    finally:
        release.set()
        if worker.poll() is None:
            worker.kill()
            worker.wait()
        site.stop()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a worker outright, so there is no polite close")
def test_a_crawl_that_ends_by_itself_is_still_recorded_as_completed():
    """The exit watch must not turn a normal finish into "interrupted"."""
    vault.reset()
    db.init()
    site, release = shop_pages()
    settings = {"name": "x", "start_url": f"{site.url}/shop", "mode": "http", "delay": 1, "max_pages": 3,
                "item_selector": "article.product-card", "fields": [{"name": "title", "selector": "h3"}]}
    run = db.create_run(db.create_scraper(settings, None), settings, "manual")
    assert db.mark_running(run)
    environment = {**os.environ, "DATA_DIR": str(config.DATA_DIR), "PYTHONUTF8": "1",
                   "SCRAPEDESK_TEST_ALLOW_LOCAL": ",".join([TEST_ALLOW_LOCAL, site.allow])}
    try:
        result = subprocess.run([sys.executable, "-m", "app.engine.worker", "run", str(run)], cwd=ROOT, env=environment,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        finished = db.get_run(run)
        assert (finished["status"], finished["items"], finished["pages"]) == ("completed", 9, 3), result.stdout[-1500:]
    finally:
        release.set()
        site.stop()
