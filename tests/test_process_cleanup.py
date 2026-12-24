"""Stopping a scrape must stop everything it started - the browser too - and nothing else."""

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import psutil
import pytest
from conftest import ROOT, TEST_ALLOW_LOCAL, database, free_port
from netsupport import Site, reply
from test_end_to_end import create

from app import config, processes

# A pretend worker: it starts a child, which starts a grandchild (like worker -> Playwright -> Chromium),
# writes all three process ids to the file named on the command line, and then waits.
FAMILY = """
import os, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import subprocess, sys, time; "
    "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)']); print(g.pid, flush=True); time.sleep(300)"],
    stdout=subprocess.PIPE, text=True)
grandchild = child.stdout.readline().strip()
open(sys.argv[1], "w").write(f"{os.getpid()} {child.pid} {grandchild}")
time.sleep(300)
"""

# A pretend worker that leaves a detached child behind and exits at once (a browser that outlived its worker).
ORPHAN_MAKER = """
import subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], start_new_session=(sys.platform != "win32"),
                         creationflags=(0x00000200 if sys.platform == "win32" else 0))
open(sys.argv[1], "w").write(str(child.pid))
"""


@pytest.fixture(autouse=True)
def private_data_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")


def alive(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def wait_until(check, timeout=15.0, describe=None):
    """Poll `check` until it returns something true. `describe` says what was going on when time ran out, so that a
    timeout names its cause instead of only reporting that it happened."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError("timed out waiting for the condition" + (f"\n{describe()}" if describe else ""))


def start_family(tmp_path, name="a", ident=1):
    pid_file = tmp_path / f"{name}.pids"
    worker = processes.start([sys.executable, "-c", FAMILY, str(pid_file)], kind="test", ident=ident)
    pids = wait_until(lambda: pid_file.exists() and pid_file.read_text().count(" ") == 2 and pid_file.read_text())
    return worker, [int(pid) for pid in pids.split()]


def decoy():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])


def test_stopping_a_worker_stops_its_whole_family(tmp_path):
    worker, pids = start_family(tmp_path)
    assert all(alive(pid) for pid in pids)
    worker.stop(grace=1)
    wait_until(lambda: not any(alive(pid) for pid in pids), 10)
    worker.clean_up()
    assert not (processes.workers_dir() / "test-1.json").exists()


def test_a_polite_stop_reaches_the_children_too(tmp_path):
    worker, pids = start_family(tmp_path)
    worker.ask_to_stop()
    wait_until(lambda: not any(alive(pid) for pid in pids), 10)
    worker.stop(grace=1)
    worker.clean_up()


def test_a_child_that_outlived_its_worker_is_found_by_its_token_and_stopped(tmp_path):
    pid_file = tmp_path / "orphan.pid"
    worker = processes.start([sys.executable, "-c", ORPHAN_MAKER, str(pid_file)], kind="test", ident=2)
    worker.process.wait(timeout=20)
    orphan = int(wait_until(lambda: pid_file.exists() and pid_file.read_text()))
    assert alive(orphan)  # the worker is gone, its child is not
    worker.clean_up()
    wait_until(lambda: not alive(orphan), 10)


def test_unrelated_programs_are_never_touched(tmp_path):
    """Other browsers, other workers and anything else that doesn't carry this worker's token survive."""
    other_worker, other_pids = start_family(tmp_path, "other", ident=3)
    plain = decoy()
    named_like_a_browser = None
    if shutil.which("bash"):
        named_like_a_browser = subprocess.Popen(["bash", "-c", "exec -a chromium sleep 300"])
    worker, pids = start_family(tmp_path, "mine", ident=4)
    try:
        worker.stop(grace=1)
        wait_until(lambda: not any(alive(pid) for pid in pids), 10)
        worker.clean_up()
        assert all(alive(pid) for pid in other_pids)  # another scrape that is still running
        assert plain.poll() is None  # any other program
        if named_like_a_browser:
            assert named_like_a_browser.poll() is None  # even one called "chromium"
        assert alive(os.getpid())
    finally:
        other_worker.stop(grace=1)
        for process in (plain, named_like_a_browser):
            if process:
                process.kill()


def test_a_worker_is_started_with_a_secret_token_that_nothing_else_has(tmp_path):
    worker, pids = start_family(tmp_path)
    try:
        holders = {candidate.pid for candidate in processes.carrying(worker.token)}
        assert set(pids) <= holders
        assert os.getpid() not in holders and processes.TOKEN_ENV not in os.environ
        assert len(worker.token) >= 32
    finally:
        worker.stop(grace=1)


def test_a_new_start_cleans_up_what_a_killed_app_left_behind(tmp_path):
    worker, pids = start_family(tmp_path, ident=5)
    worker_record = processes.workers_dir() / "test-5.json"
    assert worker_record.exists()
    # the app is killed without a chance to clean up: nothing stops this family, so it keeps running
    assert all(alive(pid) for pid in pids)
    assert processes.reap_leftovers() == 1  # what the next start-up does
    wait_until(lambda: not any(alive(pid) for pid in pids), 10)
    assert not worker_record.exists()
    worker.process.wait(timeout=10)


def test_start_up_also_finds_a_browser_whose_worker_is_already_dead(tmp_path):
    worker, pids = start_family(tmp_path, ident=6)
    psutil.Process(pids[0]).kill()  # the worker dies; its child and grandchild live on
    worker.process.wait(timeout=10)
    assert alive(pids[1]) and alive(pids[2])
    assert processes.reap_leftovers() == 1
    wait_until(lambda: not (alive(pids[1]) or alive(pids[2])), 10)


def test_a_reused_process_id_is_not_mistaken_for_a_worker():
    innocent = decoy()
    try:
        processes.workers_dir().mkdir(parents=True)
        (processes.workers_dir() / "run-9.json").write_text(json.dumps({
            "pid": innocent.pid, "created": psutil.Process(innocent.pid).create_time() + 1000,
            "token": "nobody-has-this-token", "kind": "run", "id": "9"}))
        processes.reap_leftovers()
        assert innocent.poll() is None  # a different program with the same id: left alone
        assert not (processes.workers_dir() / "run-9.json").exists()
    finally:
        innocent.kill()


def test_damaged_records_do_not_stop_the_start_up_sweep():
    processes.workers_dir().mkdir(parents=True)
    (processes.workers_dir() / "run-1.json").write_text("{not json")
    (processes.workers_dir() / "run-2.json").write_text(json.dumps({"pid": "x"}))
    assert processes.reap_leftovers() == 0
    assert list(processes.workers_dir().glob("*.json")) == []


def test_chromium_is_started_without_keys_and_proxy_settings():
    environment = {"PATH": "/usr/bin", "HOME": "/home/me", "LANG": "en_US.UTF-8", "AI_API_KEY": "sk-secret",
                   "PROXY_URL": "http://u:p@gw:1", "HTTPS_PROXY": "http://x", "GITHUB_TOKEN": "ghp_x",
                   "AWS_SECRET_ACCESS_KEY": "x", "MY_PASSWORD": "x", processes.TOKEN_ENV: "abc123"}
    cleaned = processes.browser_environment(environment)
    assert cleaned == {"PATH": "/usr/bin", "HOME": "/home/me", "LANG": "en_US.UTF-8", processes.TOKEN_ENV: "abc123"}


# ---------------------------------------------------------------- a real browser run, stopped for real

def running_family(token: str):
    return [candidate for candidate in processes.carrying(token)]


def wait_for_browser(server, run_id):
    record = server.database.parent / "workers" / f"run-{run_id}.json"
    token = json.loads(wait_until(lambda: record.exists() and record.read_text(), 20))["token"]
    wait_until(lambda: any("chrom" in candidate.name().lower() or "headless" in candidate.name().lower()
                           for candidate in running_family(token)), 60)
    return token


def test_stopping_a_browser_run_leaves_no_browser_behind(server):
    bystander = decoy()
    try:
        scraper = create(server, "/demo/shop-js", mode="browser", delay=30, max_pages=3)
        run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        token = wait_for_browser(server, run_id)
        family = running_family(token)
        assert len(family) >= 3  # worker, Playwright's driver, Chromium (and its helpers)
        assert server.client.post(f"/api/runs/{run_id}/stop").json()["status"] == "stopped"
        wait_until(lambda: not running_family(token), 30)
        wait_until(lambda: not (server.database.parent / "workers" / f"run-{run_id}.json").exists(), 10)
        assert bystander.poll() is None  # the unrelated program was not touched
    finally:
        bystander.kill()


def test_deleting_a_scraper_with_a_browser_run_stops_the_browser(server):
    scraper = create(server, "/demo/shop-js", mode="browser", delay=30, max_pages=3)
    run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    token = wait_for_browser(server, run_id)
    assert server.client.delete(f"/api/scrapers/{scraper}").status_code == 204
    wait_until(lambda: not running_family(token), 30)


def chromium_missing() -> str:
    """Why a browser run cannot start with this Python, or an empty string. Only a Chromium that Playwright reports and
    that is not there counts: if the check itself fails, the test runs and its own messages say what is wrong. Asked in
    a separate process, so that a Playwright already running in this one cannot get in the way."""
    probe = "from playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n    print(p.chromium.executable_path)"
    try:
        answer = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = answer.stdout.strip().splitlines()
    if answer.returncode == 0 and lines and not Path(lines[-1]).exists():
        return f"Chromium is not installed for this Python. Run: {sys.executable} -m playwright install chromium"
    return ""


def shop_that_outlives_the_app(per_page=6, pages=3, hold=2):
    """A three-page shop of its own for a browser run to scrape while the app is crashed and restarted. The practice shop
    lives inside the app and goes down with it, and a browser run whose page cannot be loaded gives up at once and ends
    itself ("partial" or "failed"). Here page `hold` is held back until `release` is set, so the run is certain to be
    waiting for it when the app dies. Same markup as the practice shop: six products a page and a rel="next" link."""
    release = threading.Event()

    def shop(handler):
        number = int(parse_qs(urlsplit(handler.path).query).get("page_number", ["1"])[0])
        if number == hold:
            release.wait(120)
        first = (number - 1) * per_page + 1
        cards = "".join(f'<article class="product-card"><h3>Gadget {n}</h3></article>' for n in range(first, first + per_page))
        more = f'<a rel="next" href="/shop?page_number={number + 1}">Next</a>' if number < pages else ""
        try:
            reply(handler, 200, (f"<!doctype html><html><body><main>{cards}"
                                 f"<p>Page {number} of {pages} {more}</p></main></body></html>").encode())
        except OSError:
            pass  # the browser that was waiting for this page was stopped, exactly as intended
    return Site({"/shop": shop}), release


def start_app(folder: Path, fake_services_port: int, *, port=None, allow=()):
    port = port or free_port()
    environment = {**os.environ, "DATA_DIR": str(folder), "PORT": str(port), "OPEN_BROWSER": "0", "HOST": "127.0.0.1",
                   "ALLOWED_HOSTS": "127.0.0.1,localhost"}
    if allow:  # other local sites the app may scrape: the exemption only the automated tests have (app/netguard.py)
        environment["SCRAPEDESK_TEST_ALLOW_LOCAL"] = ",".join([TEST_ALLOW_LOCAL, *allow])
    process = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment)
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-ScrapeDesk": "1"}, timeout=60, trust_env=False)

    def ready():
        assert process.poll() is None, "the app exited while starting"
        try:
            return client.get("/api/meta").status_code == 200
        except httpx.HTTPError:
            return False

    try:
        wait_until(ready, 40)
    except BaseException:  # never leave an app running behind a failed start
        process.kill()
        process.wait()
        raise
    return process, client, port


@pytest.mark.parametrize("mode,initial,total", [("http", 6, 18), ("api", 3, 8), ("browser", 6, 18)])
def test_crash_restart_preserves_committed_page(tmp_path, fake_services, mode, initial, total):
    if mode == "browser" and (missing := chromium_missing()):
        pytest.skip(missing)
    data = tmp_path / "recovery"
    # The abandoned worker goes on running until the restarted app retires it, and the run must come back "interrupted"
    # whatever the worker does while it is asked to exit: the app marks the run interrupted BEFORE it asks, so a worker that
    # closes politely cannot record a result (tests/test_recovery_order.py tests that order without any timing). A browser
    # run would end itself while the app is down, or not, depending on how long its first page took, so it scrapes a shop
    # that stays up and holds page 2.
    site, release = shop_that_outlives_the_app() if mode == "browser" else (None, None)
    allow = [site.allow] if site else []
    try:
        app, client, port = start_app(data, fake_services, allow=allow)
    except BaseException:
        if site:
            site.stop()
        raise
    try:
        shop = f"{site.url}/shop" if site else f"http://127.0.0.1:{port}/demo/shop"
        settings = {"start_url": shop, "delay": 4, "mode": mode,
                    "max_pages": 3, "item_selector": "article.product-card",
                    "fields": [{"name": "title", "selector": "h3"}]}
        if mode == "api":
            settings = {"start_url": f"http://127.0.0.1:{port}/demo/api/businesses-cursor",
                        "mode": "api", "delay": 4, "max_pages": 3, "api_item_path": "results",
                        "api_headers": {"X-Demo-Key": "demo-secret-key"},
                        "api_fields": [{"name": "name", "path": "name"}],
                        "api_pagination": "cursor_path", "api_page_param": "cursor",
                        "api_cursor_path": "next_cursor"}
        scraper = client.post("/api/scrapers", json=settings).json()["id"]
        rid = client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        path = f"/api/runs/{rid}"

        def describe():
            """The run as the dashboard shows it and the end of its worker's log, where the cause of a timeout is."""
            try:
                run = client.get(path).json()
                seen = f"status={run['status']!r} items={run['items']} pages={run['pages']} message={run['message']!r}"
            except Exception as error:  # the app itself is not answering
                seen = f"the app did not answer ({type(error).__name__})"
            log = data / "logs" / f"run_{rid}.log"
            tail = log.read_text(encoding="utf-8", errors="replace")[-1500:].strip() if log.exists() else "(no worker log)"
            asked = f"\nthe shop was asked for: {site.paths()}" if site else ""
            return f"run {rid}: {seen}{asked}\nend of the worker's log:\n{tail}"

        def first_page_saved():
            run = client.get(path).json()
            assert run["status"] in ("queued", "running"), "the run ended before its first page was saved\n" + describe()
            return run["items"] == initial

        wait_until(first_page_saved, 60, describe)
        record = data / "workers" / f"run-{rid}.json"
        token = json.loads(record.read_text())["token"]
        if mode == "browser":
            names = [p.name() for p in running_family(token)]
            assert any("chrom" in name.lower() or "headless" in name.lower() for name in names), (
                f"the run should be using Chromium, but its processes are only: {names}")
        with database(data / "scrapedesk.db") as conn:
            first = conn.execute("SELECT id,data FROM items WHERE run_id=? ORDER BY id", (rid,)).fetchall()
            assert len(first) == initial
            checkpoint = conn.execute("SELECT 1 FROM meta WHERE key=?", (f"checkpoint:{rid}",)).fetchone()
            assert bool(checkpoint) == (mode != "browser"), (
                "HTTP and API runs commit a checkpoint with every page; a browser run has none and starts again from page one")
        if site:
            def page_two_asked_for():
                assert client.get(path).json()["status"] in ("queued", "running"), "the run ended before page 2\n" + describe()
                return any(asked.startswith("/shop?page_number=2") for asked in site.paths())
            wait_until(page_two_asked_for, 60, describe)  # now the worker waits for page 2, as it would on a slow site
        begin = time.monotonic()
        app.kill()
        app.wait(timeout=15)
        client.close()
        app, client, _ = start_app(data, fake_services, port=port, allow=allow)
        wait_until(lambda: not running_family(token), 30,
                   lambda: "still running after the restart: " + ", ".join(f"{p.pid} {p.name()}" for p in running_family(token)))
        restored = client.get(path).json()
        assert (restored["status"], restored["items"]) == ("interrupted", initial), describe()
        assert not record.exists()
        ready = time.monotonic()
        if release:
            release.set()  # the shop answers every page at once from here on
        client.post(path + "/resume").raise_for_status()
        wait_until(lambda: client.get(path).json()["status"] not in ("queued", "running"), 90, describe)
        result = client.get(path).json()
        assert (result["status"], result["pages"], result["items"]) == ("completed", 3, total), describe()
        # A browser run starts again from page one and must discard exactly the page it had committed; the others never replay.
        duplicates = initial if mode == "browser" else 0
        assert result["meter"] and result["meter"]["duplicates"] == duplicates, result["meter"]
        with database(data / "scrapedesk.db") as conn:
            stored = conn.execute("SELECT value FROM meta WHERE key=?", (f"duplicates:{rid}",)).fetchone()
            assert (int(stored[0]) if stored else 0) == duplicates, "the dashboard's count and the stored count must agree"
            rows = conn.execute("SELECT id,data FROM items WHERE run_id=? ORDER BY id", (rid,)).fetchall()
            assert rows[:initial] == first and len(rows) == total
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        if site:  # what the browser run asked the shop for: page one twice (it starts again), page three once
            shop_paths = [requested for requested in site.paths() if requested.startswith("/shop")]
            assert [shop_paths.count(page) for page in ("/shop", "/shop?page_number=3")] == [2, 1], shop_paths
        print(mode, "restart seconds", round(ready - begin, 3), "resume seconds", round(time.monotonic() - ready, 3))
    finally:
        client.close()
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=20)
        if site:
            release.set()
            site.stop()


@pytest.mark.skipif(sys.platform == "win32", reason="kills the app with SIGKILL")
def test_a_force_killed_app_leaves_no_browser_after_the_next_start(tmp_path, fake_services):
    if missing := chromium_missing():
        pytest.skip(missing)
    data = tmp_path / "appdata"
    site, release = shop_that_outlives_the_app(hold=1)  # the first page is held, so the run is still waiting for it
    allow = [site.allow]
    try:
        app, client, port = start_app(data, fake_services, allow=allow)
    except BaseException:
        site.stop()
        raise
    second = None
    try:
        settings = {"name": "x", "start_url": f"{site.url}/shop", "mode": "browser", "delay": 30, "max_pages": 3,
                    "item_selector": "article.product-card", "fields": [{"name": "title", "selector": "h3"}]}
        scraper = client.post("/api/scrapers", json=settings).json()["id"]
        run_id = client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        record = data / "workers" / f"run-{run_id}.json"
        token = json.loads(wait_until(lambda: record.exists() and record.read_text(), 20))["token"]
        wait_until(lambda: any("chrom" in c.name().lower() or "headless" in c.name().lower() for c in running_family(token)), 60)
        wait_until(lambda: "/shop" in site.paths(), 30)  # the browser is waiting for the held first page
        os.kill(app.pid, signal.SIGKILL)  # no chance to clean up
        app.wait(timeout=10)
        assert running_family(token), "the worker and its browser were expected to be orphaned"
        second, client2, _ = start_app(data, fake_services, allow=allow)  # the next start-up
        wait_until(lambda: not running_family(token), 30)
        restored = client2.get(f"/api/runs/{run_id}").json()
        # Cut short by the crash, so resumable. Not "failed" or "stopped" (nobody stopped it) and never a finished result.
        assert (restored["status"], restored["items"]) == ("interrupted", 0)
        assert "The app closed" in restored["message"]
    finally:
        release.set()
        site.stop()
        if app.poll() is None:
            app.kill()
        if second is not None:
            second.terminate()
            second.wait(timeout=20)
