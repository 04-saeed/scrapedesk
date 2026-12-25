"""HTML query pagination from the wizard through the worker."""

import pytest
from playwright.sync_api import sync_playwright
from scrapy import Request
from scrapy.http import HtmlResponse

from app import db
from app.engine.extract import increment_page
from app.engine.spider import ListingSpider, Outcome
from app.models import ScraperConfig


def settings(url, **extra):
    return dict(start_url=url, item_selector="article.product-card", fields=[{"name": "title", "selector": "h3"}],
                html_page_param="page_number", max_pages=2, **extra)


def test_query_preserves_raw_filters():
    url = "https://shop.test/list?tag=a%20b&p=0&tag=x+y#fragment"
    assert increment_page(url, "p") == "https://shop.test/list?tag=a%20b&p=1&tag=x+y"
    assert increment_page("https://shop.test/", "p") == "https://shop.test/?p=2"


@pytest.mark.parametrize("query", ["page_number=-1", "page_number=two", "page_number=1&%70age_number=2"])
def test_bad_parameter(query):
    with pytest.raises(ValueError, match="single page parameter"):
        ScraperConfig(**settings("https://shop.test/?" + query))


def test_parameter_without_next_link(monkeypatch):
    monkeypatch.setattr(db, "set_pages", lambda *args: None)
    url = "https://shop.test/list"
    config = ScraperConfig(**settings(url))
    spider = ListingSpider(source=config, outcome=Outcome(run_id=1))
    response = HtmlResponse(url, body=b'<article class="product-card"><h3>A</h3></article>',
                            encoding="utf-8", request=Request(url))
    assert [r.url for r in spider.parse(response) if isinstance(r, Request)] == [url + "?page_number=2"]


def test_saved_parameter_browser_and_worker(server):
    response = server.client.post("/api/scrapers", json=settings(server.url + "/demo/shop"))
    assert response.status_code == 201
    scraper = response.json()["id"]
    run = server.run_to_end(scraper)
    assert (run["status"], run["pages"], run["items"]) == ("completed", 2, 12)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.goto(server.url + f"/#/edit/{scraper}")
            field = page.get_by_placeholder("e.g. page", exact=True)
            assert field.input_value() == "page_number"
        finally:
            browser.close()


def test_a_step_moves_an_offset_by_that_many_records():
    assert increment_page("https://shop.test/list?tag=a%20b&start=0&tag=x", "start", 20) == "https://shop.test/list?tag=a%20b&start=20&tag=x"
    assert increment_page("https://shop.test/list?start=20", "start", 20) == "https://shop.test/list?start=40"
    assert increment_page("https://shop.test/list", "start", 20) == "https://shop.test/list?start=20", "no value yet means offset 0"
    assert increment_page("https://shop.test/list", "p") == "https://shop.test/list?p=2", "a step of 1 is still a page number"
    assert increment_page("https://shop.test/list?p=7", "p", 1) == "https://shop.test/list?p=8"


def test_a_step_needs_the_parameter_and_the_wizard_says_so():
    with pytest.raises(ValueError, match="page parameter before"):
        ScraperConfig(start_url="https://shop.test/list", item_selector="article", fields=[{"name": "t", "selector": "h3"}],
                      html_page_step=6)
    with pytest.raises(ValueError):
        ScraperConfig(start_url="https://shop.test/list", item_selector="article", fields=[{"name": "t", "selector": "h3"}],
                      html_page_param="offset", html_page_step=0)
    config = ScraperConfig(start_url="https://shop.test/list", item_selector="article",
                           fields=[{"name": "t", "selector": "h3"}], html_page_param="offset", html_page_step=6)
    assert config.html_page_step == 6
    assert ScraperConfig(start_url="https://shop.test/list", item_selector="article",
                         fields=[{"name": "t", "selector": "h3"}]).html_page_step == 1, "older scrapers keep page numbers"


def test_an_offset_scraper_walks_a_site_with_no_next_link(server):
    """/demo/shop-offset has no Next link and no page numbers: the only way on is the growing offset."""
    data = dict(start_url=server.url + "/demo/shop-offset", name="Offset paging", item_selector="article.product-card",
                fields=[{"name": "title", "selector": "h3"}], html_page_param="offset", html_page_step=6,
                max_pages=3, delay=0.1)
    scraper = server.client.post("/api/scrapers", json=data)
    assert scraper.status_code == 201, scraper.text
    run = server.run_to_end(scraper.json()["id"])
    assert (run["status"], run["pages"], run["items"]) == ("completed", 3, 18), run
    rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
    assert len({row["title"] for row in rows}) == 18, "three different pages, no repeats"


def test_the_page_stops_when_the_offset_runs_past_the_last_record(server):
    data = dict(start_url=server.url + "/demo/shop-offset?offset=1000", name="Past the end", item_selector="article.product-card",
                fields=[{"name": "title", "selector": "h3"}], html_page_param="offset", html_page_step=6,
                max_pages=3, delay=0.1)
    run = server.run_to_end(server.client.post("/api/scrapers", json=data).json()["id"])
    assert (run["pages"], run["items"]) == (1, 0), run


def test_the_wizard_shows_the_step_and_saves_a_change(server):
    data = dict(start_url=server.url + "/demo/shop-offset", name="Offset in the editor", item_selector="article.product-card",
                fields=[{"name": "title", "selector": "h3"}], html_page_param="offset", html_page_step=6, max_pages=2)
    scraper = server.client.post("/api/scrapers", json=data).json()["id"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.goto(server.url + f"/#/edit/{scraper}")
            field = page.get_by_label("Page parameter step")
            assert field.input_value() == "6"
            field.fill("")
            field.dispatch_event("change")
            assert field.input_value() == "1", "an empty step falls back to page numbers instead of an invalid value"
            field.fill("3")
            with page.expect_response(lambda r: r.url.endswith(f"/api/scrapers/{scraper}") and r.request.method == "PUT") as saved:
                page.get_by_role("button", name="Save", exact=True).click()
            assert saved.value.ok, saved.value.text()
        finally:
            browser.close()
    assert server.client.get(f"/api/scrapers/{scraper}").json()["config"]["html_page_step"] == 3
