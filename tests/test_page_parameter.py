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
