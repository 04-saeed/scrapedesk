"""Explicit opt-in only. Run pytest -s tests/live_sources.py with authorized internet access.

Every case checks the site's robots.txt first and is skipped, not forced, when it is not permitted. To keep a record of what
really happened set SCRAPEDESK_LIVE_REPORT to a file name: each case then adds one row (source, engine, fields, pages,
records, seconds, expected, actual, pass/fail or not run, known limitations). A case that did not run is written as "not run",
never as a pass.
"""
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import pytest

from app import __version__, config, netguard

REPORT = os.getenv("SCRAPEDESK_LIVE_REPORT", "")
COLUMNS = ("Source", "Engine", "Fields", "Pages", "Records", "Seconds", "Expected", "Actual", "Result", "Known limitations")
ENGINES = {"http": "Fast (HTTP)", "browser": "Browser (Chromium)", "api": "JSON/API"}


def cell(value):
    return " ".join(str(value).replace("|", "/").split())


def source_of(url):
    """The address without user name, query or fragment, so a key in a query can never reach the report."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}{parts.path}"


def record(url, engine, fields, expected, limitations, *, run=None, seconds=None, result="fail", actual=""):
    row = [source_of(url), ENGINES.get(engine, engine), ", ".join(fields),
           run["pages"] if run else "-", run["items"] if run else "-",
           "-" if seconds is None else f"{seconds:.1f}", expected, actual or (run["status"] if run else "-"), result,
           limitations]
    print("LIVE", *row, sep=" | ")
    if not REPORT:
        return
    path = Path(REPORT)
    if not path.exists() or not path.read_text(encoding="utf8").strip():
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        path.write_text(f"# ScrapeDesk live source results\n\nScrapeDesk {__version__}, {platform.platform()}, "
                        f"Python {platform.python_version()}, {stamp}.\n\n| " + " | ".join(COLUMNS) + " |\n|"
                        + " --- |" * len(COLUMNS) + "\n", encoding="utf8")
    with path.open("a", encoding="utf8") as file:
        file.write("| " + " | ".join(cell(value) for value in row) + " |\n")


def permitted(url, engine, fields, expected, limitations, *, delay=2):
    def skip(reason):
        record(url, engine, fields, expected, limitations, result="not run", actual=reason)
        pytest.skip(reason)

    robots = "https://" + urlsplit(url).netloc + "/robots.txt"
    try:
        result = netguard.guarded_get(robots, max_bytes=512000, timeout=12, policy=netguard.Policy())
    except (OSError, httpx.HTTPError, netguard.BlockedDestination, ValueError) as exc:
        skip("Robots unavailable for " + robots + " (" + type(exc).__name__ + ")")
    if result.status in (404, 410):
        return
    if result.status != 200:
        skip(f"Robots returned {result.status} for {robots}")
    rules = RobotFileParser()
    rules.parse(result.body.decode("utf8", "replace").splitlines())
    if not rules.can_fetch(config.USER_AGENT, url) or (rules.crawl_delay(config.USER_AGENT) or 0) > delay:
        skip("Robots restrictions for " + url)
    time.sleep(delay)


# What each source cannot show, written down before the run so a good result is not over-read.
LIMITS = {
    "https://books.toscrape.com/": "A practice shop built for scraping; says nothing about a real shop's markup or limits.",
    "https://quotes.toscrape.com/js/": "A practice site drawn by JavaScript; one page only.",
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson": "A rolling 24-hour feed, so the count changes.",
    "https://api.github.com/users/octocat/repos": "Unauthenticated, so GitHub allows about 60 requests an hour; one page only.",
    "https://overpass-api.de/api/interpreter": "A shared public server; one small query, and the answer depends on current map data.",
}


@pytest.mark.parametrize("url,mode,expected,options", [
    ("https://books.toscrape.com/", "http", 40, dict(
        item_selector="article.product_pod", fields=[dict(name="title", selector="h3 a"),
        dict(name="price", selector=".price_color")], next_selector="li.next a", max_pages=2)),
    ("https://quotes.toscrape.com/js/", "browser", 10, dict(
        item_selector=".quote", fields=[dict(name="author", selector=".author"),
                                        dict(name="quotation", selector=".text")])),
    ("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson", "api", 1, dict(
        api_item_path="features", api_fields=[dict(name="event", path="id"),
        dict(name="magnitude", path="properties.mag"), dict(name="place", path="properties.place")])),
    ("https://api.github.com/users/octocat/repos", "api", 1, dict(
        api_params={"per_page": "20"}, api_fields=[dict(name="repository", path="full_name"),
        dict(name="website", path="html_url"), dict(name="stars", path="stargazers_count")])),
    ("https://overpass-api.de/api/interpreter", "api", 1, dict(
        api_params={"data": '[out:json][timeout:15];node["amenity"="library"](around:500,51.5074,-0.1278);out 25;'},
        api_item_path="elements", api_fields=[dict(name="node_id", path="id"), dict(name="latitude", path="lat"),
        dict(name="longitude", path="lon")])),
])
def test_public_source(server, url, mode, expected, options):
    fields = [f["name"] for f in options.get("fields", options.get("api_fields"))]
    expectation = f"completed, at least {expected} records, every field filled in at least one row"
    permitted(url, mode, fields, expectation, LIMITS[url])
    settings = {"start_url": url, "mode": mode, "delay": 2, "max_pages": 1, "max_items": 500,
                "use_proxy": False, "obey_robots": True, **options}
    response = server.client.post("/api/scrapers", json=settings)
    response.raise_for_status()
    scraper = response.json()["id"]
    start = time.perf_counter()
    run, verdict, actual = None, "fail", ""
    try:
        run = server.run_to_end(scraper, timeout=150)
        elapsed = time.perf_counter() - start
        print(url, mode, run["status"], run["pages"], run["items"], round(elapsed, 2))
        actual = f"{run['status']}, {run['items']} records in {run['pages']} pages" + (f": {run['message']}" if run["message"] else "")
        assert run["status"] == "completed" and run["items"] >= expected
        assert run["pages"] == settings["max_pages"]
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        if mode == "browser":
            assert len({r["quotation"] for r in rows if r["quotation"]}) == expected
            authors = {r["author"] for r in rows}
            print("distinct authors", len(authors))
            assert all(authors)
            time.sleep(2)
            author_only = dict(settings, fields=options["fields"][:1])
            second = server.client.post("/api/scrapers", json=author_only).json()["id"]
            try:
                started = time.perf_counter()
                check = server.run_to_end(second, timeout=150)
                duplicates = check["meter"]["duplicates"]
                print("authors", check["items"], "duplicates", duplicates, round(time.perf_counter()-started, 2))
                assert check["status"] == "completed" and check["items"] == len(authors)
                assert check["items"] + duplicates == expected
            finally:
                server.client.delete(f"/api/scrapers/{second}")
        for field in options.get("fields", options.get("api_fields")):
            assert any(row.get(field["name"]) for row in rows)
        verdict = "pass"
    finally:
        record(url, mode, fields, expectation, LIMITS[url], run=run, seconds=time.perf_counter() - start,
               result=verdict, actual=actual)
        server.client.delete(f"/api/scrapers/{scraper}")


@pytest.mark.parametrize("case", ["detail", "scroll"])
def test_navigation(server, case):
    if case == "detail":
        url = "https://books.toscrape.com/"
        options = dict(mode="http", item_selector="article.product_pod", max_items=1,
                       fields=[dict(name="title", selector="h3 a")], detail_depth=1,
                       detail_link_selector="h3 a", max_detail_pages=1,
                       detail_fields=[dict(name="upc", selector="table.table tr:first-child td")])
        names, expectation = ["title", "upc"], "completed, one record with a title and a UPC read from its detail page"
        limits = "A practice shop; one record and one detail page only."
    else:
        url = "https://quotes.toscrape.com/scroll"
        options = dict(mode="browser", item_selector=".quote", max_items=30, scroll_times=2,
                       fields=[dict(name="quotation", selector=".text"), dict(name="author", selector=".author")])
        names, expectation = ["quotation", "author"], "completed, more than 10 quotes after two scrolls"
        limits = "A practice site that adds quotes as the page is scrolled; two scrolls only."
    permitted(url, options["mode"], names, expectation, limits)
    response = server.client.post("/api/scrapers", json=dict(start_url=url, delay=2, max_pages=1,
                                                            obey_robots=True, use_proxy=False, **options))
    response.raise_for_status()
    scraper = response.json()["id"]
    start = time.perf_counter()
    run, verdict, actual = None, "fail", ""
    try:
        run = server.run_to_end(scraper, timeout=150)
        print(case, run["status"], run["pages"], run["items"], round(time.perf_counter()-start, 2))
        actual = f"{run['status']}, {run['items']} records in {run['pages']} pages" + (f": {run['message']}" if run["message"] else "")
        assert run["status"] == "completed" and run["pages"] == 1
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        if case == "detail":
            assert len(rows) == 1 and rows[0]["title"] and rows[0]["upc"]
        else:
            assert len(rows) > 10 and all(r["quotation"] and r["author"] for r in rows)
        verdict = "pass"
    finally:
        record(url, options["mode"], names, expectation, limits, run=run, seconds=time.perf_counter() - start,
               result=verdict, actual=actual)
        server.client.delete(f"/api/scrapers/{scraper}")
