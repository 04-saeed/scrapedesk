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

from app import config, db
from app.engine import proxy
from app.engine.api_spider import ApiSpider
from app.engine.spider import ListingSpider, Outcome, crawl_settings
from app.models import PageSource, ScraperConfig


def crawl(source, outcome: Outcome, fetch_only: bool = False, wait_for: str = "") -> None:
    if source.mode == "browser" and source.use_proxy and config.PROXY_URL:
        outcome.error = proxy.check_login(source.start_url)
        if outcome.error:
            return
    process = CrawlerProcess(crawl_settings(source, fetch_only))
    if source.mode == "api":
        process.crawl(ApiSpider, source=source, outcome=outcome, fetch_only=fetch_only)
    else:
        process.crawl(ListingSpider, source=source, outcome=outcome, fetch_only=fetch_only, wait_for=wait_for)
    process.start()  # blocks until the crawl ends


def run(run_id: int) -> None:
    record = db.get_run(run_id)
    source = ScraperConfig.model_validate(record["config"])
    outcome = Outcome(run_id=run_id)
    try:
        crawl(source, outcome)
    except Exception as error:
        db.finish_run(run_id, "failed", f"The scraper crashed: {error}")
        raise
    db.finish_run(run_id, *outcome.verdict())


def fetch(request_file: str, result_file: str) -> None:
    request = json.loads(Path(request_file).read_text(encoding="utf-8"))
    source = PageSource.model_validate(request["source"])
    outcome = Outcome()
    crawl(source, outcome, fetch_only=True, wait_for=request.get("wait_for", ""))
    result = {"page": outcome.page, "error": outcome.error, "blocked": outcome.blocked}
    Path(result_file).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    if command == "run":
        run(int(arguments[0]))
    elif command == "fetch":
        fetch(*arguments)
    else:
        sys.exit(f"Unknown command: {command}")
