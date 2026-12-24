"""Entry point of a scraping process.

Each crawl runs in its own process (Scrapy's reactor can only start once per
process, and a crash here cannot take down the dashboard).

    python -m app.engine.worker run <run_id>
    python -m app.engine.worker fetch <request.json> <result.json>
"""

import dataclasses
import json
import sys
from pathlib import Path

from scrapy.crawler import CrawlerProcess

from app import config, db, netguard, profiles, redact, tls, vault
from app.engine import browserguard, guard, proxy
from app.engine.api_spider import ApiSpider
from app.engine.spider import ListingSpider, Outcome, crawl_settings
from app.files import guards, importer, prepare, store
from app.files.limits import Limits
from app.models import PageSource, ScraperConfig

INSPECT_SECONDS = 240  # a preview that takes longer than this is stopped


class ExitAwareCrawlerProcess(CrawlerProcess):
    """Remembers that the process was asked to exit while it was crawling.

    Scrapy answers the first SIGTERM or Ctrl+C with a polite shutdown and then returns from start() exactly as if the crawl
    had ended. Without this the worker could not tell the two apart and would record a result for a crawl that was cut short.
    `_signal_shutdown` is Scrapy's handler for that first request (tests/test_recovery_order.py fails if it stops being used)."""

    def __init__(self, settings, outcome: Outcome):
        super().__init__(settings)
        self.outcome = outcome
        self.crawling = False

    def start(self, *arguments, **keywords):
        self.crawling = True
        try:
            super().start(*arguments, **keywords)
        finally:
            self.crawling = False

    def _signal_shutdown(self, signum, frame):
        if self.crawling:
            self.outcome.terminated = True
        super()._signal_shutdown(signum, frame)


def crawl(source, outcome: Outcome, fetch_only: bool = False, wait_for: str = "") -> None:
    budget = guard.new_budget()
    use_proxy = source.use_proxy
    if use_proxy:
        try:
            route = proxy.current()
            proxy.activate(route)
            proxy.monitor(route, outcome.run_id, budget)
        except (ValueError, vault.VaultError):
            outcome.error = "Proxy unavailable or bandwidth budget exhausted. Check Proxy settings."
            return
    if source.mode == "browser" and use_proxy:
        outcome.error = proxy.check_login(source.start_url)
        if outcome.error:
            return
    tls.apply_to_environment()  # which certificate authorities Fast mode trusts (before any connection)
    if source.profile_id:
        try:
            token, cookies = profiles.for_run(source.profile_id, source.start_url)
        except profiles.ProfileError as error:
            outcome.error = str(error)
            outcome.waiting = "waiting_auth"
            return
        budget.session_cookies = cookies
        budget.session_values = {cookie["value"] for cookie in cookies}
        redact.register(*budget.session_values)
    browser_guard = None
    if source.mode == "browser":
        try:
            upstream = browserguard.Upstream.from_url(config.PROXY_URL) if use_proxy else None
        except ValueError as problem:
            outcome.error = str(problem)
            return
        browser_guard = browserguard.GuardProxy(budget, upstream)
        if source.profile_id:
            browser_guard.session_origin = netguard.parse_url(source.start_url).origin
        browser_guard.start()
        budget.local_guard = browser_guard
    try:
        process = ExitAwareCrawlerProcess(crawl_settings(source, fetch_only, browser_guard), outcome)
        if source.mode == "api":
            process.crawl(ApiSpider, source=source, outcome=outcome, fetch_only=fetch_only)
        else:
            process.crawl(ListingSpider, source=source, outcome=outcome, fetch_only=fetch_only, wait_for=wait_for)
        process.start()  # blocks until the crawl ends
    finally:
        if browser_guard:
            browser_guard.stop()
        if budget.proxy_record:
            budget.proxy_record(budget.proxy_used)
    if budget.exceeded:
        outcome.page = None
        outcome.error = budget.message()
    if source.profile_id:
        if budget.session_status:
            if budget.session_status == "expired":
                outcome.waiting = "waiting_auth"
            outcome.page = None
            outcome.blocked = True
            outcome.error = outcome.blocked_message = (
                "The site denied access. Check your permissions." if budget.session_status == "denied"
                else "Session expired or sign-in required. Reauthenticate in Browser sessions.")
            try:
                profiles.mark(token, budget.session_status)
            except (profiles.ProfileError, vault.VaultError):
                pass  # deleted or replaced while running
        elif outcome.waiting == "waiting_verification":
            try:
                profiles.mark(token, "verification")
            except (profiles.ProfileError, vault.VaultError):
                pass
        elif outcome.error:
            outcome.error = "The signed-in page failed to load. Check your session and site permissions."
        if outcome.page:
            outcome.page = profiles.scrub(outcome.page, budget.session_values)


MISSING_KEYS = ("The saved API keys did not reach the scraper. Open the scraper, enter the keys again and "
                "save it.")
TERMINATED_MESSAGE = "The worker was stopped before it finished. Rows already saved are kept. Resume to continue."


def read_keys() -> dict | None:
    """The API headers and parameters the app sent on standard input - the only way they reach a worker.
    None if nothing was sent (a worker started by hand)."""
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        keys = json.loads(sys.stdin.read() or "null")
    except ValueError:
        return None
    return keys if isinstance(keys, dict) else None


def with_keys(source, keys: dict | None):
    """`source` with its real header and parameter values, and every one of them registered so that
    nothing this process prints can contain them. Returns None if a saved value is still missing."""
    if keys is not None:
        source = source.model_copy(update={"api_headers": dict(keys.get("headers") or {}),
                                           "api_params": dict(keys.get("params") or {})})
    values = [*source.api_headers.values(), *source.api_params.values()]
    redact.register(*(part for value in values for part in redact.secret_parts(value)))
    return None if vault.MARKER in values else source


def import_file(run_id: int, source, outcome: Outcome) -> None:
    """A scraper that reads a data file: no browser, no crawler. A watchdog stops the import if it uses more memory or
    time than the limits in .env allow."""
    limits = Limits.current()

    def trip(message: str) -> None:
        db.finish_run(run_id, "failed", message)
        guards.exit_now()

    watchdog = guards.Watchdog(limits, trip)
    watchdog.start()
    try:
        result = importer.run_import(run_id, source, prepare.Options.from_settings(source), limits)
    finally:
        watchdog.stop()
    if result.stopped:  # the run was paused, stopped or recovered while this worker was still reading: it says nothing
        outcome.terminated = True
        return
    outcome.pages = 1 if result.opened else 0
    outcome.rows = result.saved
    outcome.error = result.error
    notes = " ".join(result.notes)
    outcome.note = (result.summary() + (" " + notes if notes else ""))[:497]


def run(run_id: int) -> None:
    record = db.get_run(run_id)
    source = ScraperConfig.model_validate(record["config"], context={"stored": True})
    source = with_keys(source, read_keys())
    if source is None:
        db.finish_run(run_id, "failed", MISSING_KEYS)
        return
    outcome = Outcome(run_id=run_id, collect_failures=True)
    if source.mode in ("http", "api") and not source.detail_depth and source.max_pages > 1:
        token = db.meta_get(f"checkpoint:{run_id}")
        outcome.persist_pages = vault.store_name() != "none"
        if token:
            try:
                state = json.loads(vault.decrypt(token))
                if state["run"] != run_id or state["mode"] != source.mode:
                    raise ValueError
                if source.mode == "api" and state["url"] and (
                        state["headers"] != source.api_headers or state["params"] != source.api_params):
                    db.pause_run(run_id, "interrupted", "API settings changed. Restore the original credentials or stop.")
                    return
                outcome.resume = state
                outcome.pages = state["pages"]
                outcome.rows = state["rows"]
            except (ValueError, KeyError, vault.VaultError):
                db.pause_run(run_id, "interrupted", "Cannot unlock this checkpoint. Restore the original key.")
                return
    try:
        if source.mode == "file":
            import_file(run_id, source, outcome)
        else:
            crawl(source, outcome)
    except Exception as error:
        db.finish_run(run_id, "failed", "Signed-in worker stopped." if source.profile_id else f"The scraper crashed: {error}")
        raise
    if outcome.terminated:
        # Told to exit mid-crawl (the app closed, or somebody stopped this worker). What was saved is real, but the crawl
        # did not finish, so it is not a result: leave the run resumable. A run the app already ended or paused (Stop,
        # Pause, the time limit, start-up recovery) keeps that status, because only a queued or running run is changed.
        db.pause_run(run_id, "interrupted", TERMINATED_MESSAGE)
        return
    status, message = outcome.verdict()
    if outcome.waiting == "waiting_verification" and db.meta_get(f"verified:{run_id}"):
        db.finish_run(run_id, "blocked", "Verification was requested again. Use a permitted API or dataset.")
    elif outcome.waiting:
        db.pause_run(run_id, outcome.waiting, outcome.error or message)
    else:
        db.finish_run(run_id, "partial" if status == "completed" and outcome.error else status, message)


def inspect(request_file: str, result_file: str) -> None:
    """Preview a data file: what it is, its choices, its columns and its first rows. Runs apart from the dashboard
    because the file is not trusted."""
    request = json.loads(Path(request_file).read_text(encoding="utf-8"))
    options = prepare.Options(**request["options"])
    keys = read_keys()
    if keys is not None:
        options.headers, options.params = dict(keys.get("headers") or {}), dict(keys.get("params") or {})
    secrets = [part for value in (*options.headers.values(), *options.params.values())
               for part in redact.secret_parts(value)]
    redact.register(*secrets)
    limits = dataclasses.replace(Limits.current(), seconds=INSPECT_SECONDS)
    target = Path(result_file)

    def write(answer: dict) -> None:
        target.write_text(json.dumps(redact.redact_data(answer, extra=secrets)), encoding="utf-8")

    def trip(message: str) -> None:
        write({"ok": False, "error": {"message": message, "code": "too_large"}})
        guards.exit_now()

    watchdog = guards.Watchdog(limits, trip)
    watchdog.start()
    work = store.work_folder("inspect")
    try:
        answer = prepare.inspect(options, work, limits)
    except Exception as error:  # a reader met something it was not written for: say so, don't crash the preview
        answer = {"ok": False, "error": {"message": f"The preview failed ({type(error).__name__}). The file may be damaged.",
                                         "code": "damaged"}}
    finally:
        watchdog.stop()
        prepare.clean_up(work)
    write(answer)


def fetch(request_file: str, result_file: str) -> None:
    request = json.loads(Path(request_file).read_text(encoding="utf-8"))
    source = PageSource.model_validate(request["source"], context={"stored": True})
    source = with_keys(source, read_keys())
    outcome = Outcome()
    if source is None:
        outcome.error = MISSING_KEYS
    else:
        crawl(source, outcome, fetch_only=True, wait_for=request.get("wait_for", ""))
    result = {"page": outcome.page, "error": redact.redact(outcome.error or "") or None, "blocked": outcome.blocked,
              "rate_limited": redact.redact(outcome.rate_limited)}
    payload = json.dumps(result)
    if request["source"].get("profile_id"):
        payload = vault.seal_private(payload)
    Path(result_file).write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    redact.install_in_this_process()  # everything printed from here on has secrets hidden
    command, *arguments = sys.argv[1:]
    if command == "run":
        run(int(arguments[0]))
    elif command == "fetch":
        fetch(*arguments)
    elif command == "inspect":
        inspect(*arguments)
    else:
        sys.exit(f"Unknown command: {command}")
