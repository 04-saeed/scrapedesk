"""Entry point of a scraping process.

Each crawl runs in its own process (Scrapy's reactor can only start once per
process, and a crash here cannot take down the dashboard).

    python -m app.engine.worker run <run_id>
    python -m app.engine.worker fetch <request.json> <result.json>
"""

import json
import sys
from pathlib import Path

from scrapy.crawler import CrawlerProcess

from app import config, db, redact, tls, vault
from app.engine import browserguard, guard, proxy
from app.engine.api_spider import ApiSpider
from app.engine.spider import ListingSpider, Outcome, crawl_settings
from app.models import PageSource, ScraperConfig


def crawl(source, outcome: Outcome, fetch_only: bool = False, wait_for: str = "") -> None:
    use_proxy = bool(source.use_proxy and config.PROXY_URL)
    if source.mode == "browser" and use_proxy:
        outcome.error = proxy.check_login(source.start_url)
        if outcome.error:
            return
    tls.apply_to_environment()  # which certificate authorities Fast mode trusts (before any connection)
    budget = guard.new_budget()
    browser_guard = None
    if source.mode == "browser":
        try:
            upstream = browserguard.Upstream.from_url(config.PROXY_URL) if use_proxy else None
        except ValueError as problem:
            outcome.error = str(problem)
            return
        browser_guard = browserguard.GuardProxy(budget, upstream).start()
        budget.local_guard = browser_guard
    try:
        process = CrawlerProcess(crawl_settings(source, fetch_only, browser_guard))
        if source.mode == "api":
            process.crawl(ApiSpider, source=source, outcome=outcome, fetch_only=fetch_only)
        else:
            process.crawl(ListingSpider, source=source, outcome=outcome, fetch_only=fetch_only, wait_for=wait_for)
        process.start()  # blocks until the crawl ends
    finally:
        if browser_guard:
            browser_guard.stop()


MISSING_KEYS = ("The saved API keys did not reach the scraper. Open the scraper, enter the keys again and "
                "save it.")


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


def run(run_id: int) -> None:
    record = db.get_run(run_id)
    source = ScraperConfig.model_validate(record["config"], context={"stored": True})
    source = with_keys(source, read_keys())
    if source is None:
        db.finish_run(run_id, "failed", MISSING_KEYS)
        return
    outcome = Outcome(run_id=run_id)
    try:
        crawl(source, outcome)
    except Exception as error:
        db.finish_run(run_id, "failed", f"The scraper crashed: {error}")
        raise
    db.finish_run(run_id, *outcome.verdict())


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
    Path(result_file).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    redact.install_in_this_process()  # everything printed from here on has secrets hidden
    command, *arguments = sys.argv[1:]
    if command == "run":
        run(int(arguments[0]))
    elif command == "fetch":
        fetch(*arguments)
    else:
        sys.exit(f"Unknown command: {command}")
