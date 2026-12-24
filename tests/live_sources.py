"""Explicit opt-in only. Run pytest -s tests/live_sources.py with authorized internet access."""
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import pytest

from app import config, netguard


def permitted(url):
    robots = "https://" + urlsplit(url).netloc + "/robots.txt"
    try:
        result = netguard.guarded_get(robots, max_bytes=512000, timeout=12, policy=netguard.Policy())
    except (OSError, httpx.HTTPError, netguard.BlockedDestination, ValueError) as exc:
        pytest.skip("Robots unavailable for " + robots + " (" + type(exc).__name__ + ")")
    if result.status in (404, 410):
        return
    if result.status != 200:
        pytest.skip(f"Robots returned {result.status} for {robots}")
    rules = RobotFileParser()
    rules.parse(result.body.decode("utf8", "replace").splitlines())
    if not rules.can_fetch(config.USER_AGENT, url) or (rules.crawl_delay(config.USER_AGENT) or 0) > 2:
        pytest.skip("Robots restrictions for " + url)
    time.sleep(2)


@pytest.mark.parametrize("url,mode,expected,options", [
    ("https://books.toscrape.com/", "http", 40, dict(
        item_selector="article.product_pod", fields=[dict(name="title", selector="h3 a"),
        dict(name="price", selector=".price_color")], next_selector="li.next a", max_pages=2)),
    ("https://quotes.toscrape.com/js/", "browser", 10, dict(
        item_selector=".quote", fields=[dict(name="author", selector=".author"),
                                        dict(name="quotation", selector=".text")])),
    ("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson", "api", 1, dict(
        api_item_path="features", api_fields=[dict(name="event", path="id"),
        dict(name="magnitude", path="properties.mag"), dict(name="place", path="properties.place")]))
])
def test_public_source(server, url, mode, expected, options):
    permitted(url)
    settings = {"start_url": url, "mode": mode, "delay": 2, "max_pages": 1, "max_items": 500,
                "use_proxy": False, "obey_robots": True, **options}
    response = server.client.post("/api/scrapers", json=settings)
    response.raise_for_status()
    scraper = response.json()["id"]
    start = time.perf_counter()
    try:
        run = server.run_to_end(scraper, timeout=150)
        print(url, mode, run["status"], run["pages"], run["items"], round(time.perf_counter()-start, 2))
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
    finally:
        server.client.delete(f"/api/scrapers/{scraper}")


@pytest.mark.parametrize("case", ["detail", "scroll"])
def test_navigation(server, case):
    if case == "detail":
        url = "https://books.toscrape.com/"
        options = dict(mode="http", item_selector="article.product_pod", max_items=1,
                       fields=[dict(name="title", selector="h3 a")], detail_depth=1,
                       detail_link_selector="h3 a", max_detail_pages=1,
                       detail_fields=[dict(name="upc", selector="table.table tr:first-child td")])
    else:
        url = "https://quotes.toscrape.com/scroll"
        options = dict(mode="browser", item_selector=".quote", max_items=30, scroll_times=2,
                       fields=[dict(name="quotation", selector=".text"), dict(name="author", selector=".author")])
    permitted(url)
    response = server.client.post("/api/scrapers", json=dict(start_url=url, delay=2, max_pages=1,
                                                            obey_robots=True, use_proxy=False, **options))
    response.raise_for_status()
    scraper = response.json()["id"]
    try:
        start = time.perf_counter()
        run = server.run_to_end(scraper, timeout=150)
        print(case, run["status"], run["pages"], run["items"], round(time.perf_counter()-start, 2))
        assert run["status"] == "completed" and run["pages"] == 1
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        if case == "detail":
            assert len(rows) == 1 and rows[0]["title"] and rows[0]["upc"]
        else:
            assert len(rows) > 10 and all(r["quotation"] and r["author"] for r in rows)
    finally:
        server.client.delete(f"/api/scrapers/{scraper}")
