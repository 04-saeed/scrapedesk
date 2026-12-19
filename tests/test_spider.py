"""Fast, in-process tests of the deep-scraping logic inside ListingSpider.

These construct the spider directly and call its methods - no Scrapy reactor,
no network, no database - the same style as test_engine.py's pure-function tests.
"""

from types import SimpleNamespace

import scrapy
from scrapy.http import HtmlResponse

from app import db
from app.engine.spider import ListingSpider, Outcome
from app.models import FieldRule, ScraperConfig


def spider(**overrides):
    defaults = dict(start_url="https://a.test/list", item_selector="li", fields=[FieldRule(name="t")])
    source = ScraperConfig(**{**defaults, **overrides})
    return ListingSpider(source=source, outcome=Outcome(run_id=1))


def test_wants_detail_page_prevents_circular_and_duplicate_links():
    s = spider()
    assert s.wants_detail_page("https://a.test/item/1", "https://a.test/list") is True
    assert s.wants_detail_page("", "https://a.test/list") is False
    assert s.wants_detail_page("https://a.test/list", "https://a.test/list") is False  # the item links to itself
    assert s.wants_detail_page("https://other.test/item/2", "https://a.test/list") is False  # off-site

    s.visited.add("https://a.test/item/1")
    assert s.wants_detail_page("https://a.test/item/1", "https://a.test/list") is False  # already fetched


def test_emit_row_stops_at_max_items_and_stamps_metadata():
    s = spider(max_items=1)
    first = s.emit_row({"t": "a"}, "https://a.test/one")
    assert first["t"] == "a" and first["source_url"] == "https://a.test/one" and first["scraped_at"]
    assert s.emit_row({"t": "b"}, "https://a.test/two") is None  # over the cap


def test_parse_detail_merges_fields_into_the_listing_row():
    detail_fields = [FieldRule(name="phone", selector="dd", type="phone")]
    s = spider(detail_link_selector="a", detail_fields=detail_fields, detail_depth=1)
    request = scrapy.Request("https://a.test/biz/1",
                              meta={"listing_row": {"t": "Alpha"}, "listing_url": "https://a.test/list"})
    html = "<html><body><dd>+962 7 9012 3456</dd></body></html>"
    response = HtmlResponse(url="https://a.test/biz/1", body=html.encode(), encoding="utf-8", request=request)

    results = list(s.parse_detail(response))

    assert len(results) == 1
    assert results[0]["t"] == "Alpha"
    assert results[0]["phone"] == "+962 7 9012 3456"
    assert results[0]["source_url"] == "https://a.test/biz/1"
    assert results[0]["scraped_at"]


def test_parse_detail_falls_back_to_listing_row_on_a_failed_page():
    s = spider(detail_link_selector="a", detail_depth=1)
    request = scrapy.Request("https://a.test/biz/1",
                              meta={"listing_row": {"t": "Alpha"}, "listing_url": "https://a.test/list"})
    response = HtmlResponse(url="https://a.test/biz/1", body=b"not found", status=404, request=request)

    results = list(s.parse_detail(response))

    assert results == [{"t": "Alpha", "source_url": "https://a.test/list", "scraped_at": results[0]["scraped_at"]}]


def test_on_detail_error_falls_back_to_listing_row_without_touching_run_outcome():
    s = spider(detail_link_selector="a", detail_depth=1)
    failure = SimpleNamespace(value=RuntimeError("boom"), request=SimpleNamespace(
        meta={"listing_row": {"t": "Alpha"}, "listing_url": "https://a.test/list"}))

    results = list(s.on_detail_error(failure))

    assert results == [{"t": "Alpha", "source_url": "https://a.test/list", "scraped_at": results[0]["scraped_at"]}]
    assert not s.outcome.error and not s.outcome.blocked  # one bad detail page must not fail the whole run


def page_response(url, next_href):
    html = f'<ul><li>Alpha</li><li>Beta</li></ul><a rel="next" href="{next_href}">Next</a>'
    return HtmlResponse(url=url, body=html.encode(), encoding="utf-8", request=scrapy.Request(url))


def test_parse_stops_pagination_when_the_next_page_repeats_the_same_content(monkeypatch):
    monkeypatch.setattr(db, "set_pages", lambda *a, **k: None)
    s = spider(item_selector="li", fields=[FieldRule(name="t", selector="")], max_pages=5)

    first = list(s.parse(page_response("https://a.test/list?page=1", "?page=2")))
    assert sum(isinstance(r, scrapy.Request) for r in first) == 1  # a real next page to follow

    second = list(s.parse(page_response("https://a.test/list?page=2", "?page=3")))
    assert sum(isinstance(r, scrapy.Request) for r in second) == 0, "identical content must stop pagination"
    assert sum(isinstance(r, dict) for r in second) == 2  # the (duplicate) rows are still returned for this page


def test_parse_keeps_paginating_when_content_actually_changes(monkeypatch):
    monkeypatch.setattr(db, "set_pages", lambda *a, **k: None)
    s = spider(item_selector="li", fields=[FieldRule(name="t", selector="")], max_pages=5)

    list(s.parse(page_response("https://a.test/list?page=1", "?page=2")))
    html = '<ul><li>Gamma</li><li>Delta</li></ul><a rel="next" href="?page=3">Next</a>'
    second = HtmlResponse(url="https://a.test/list?page=2", body=html.encode(), encoding="utf-8",
                           request=scrapy.Request("https://a.test/list?page=2"))

    results = list(s.parse(second))

    assert sum(isinstance(r, scrapy.Request) for r in results) == 1

def test_load_more_stops_when_parent_becomes_disabled():
    from playwright.sync_api import sync_playwright
    from app.engine.spider import PAGE_SCRIPT

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content("""<div aria-disabled="false"><button
                onclick="this.textContent += '!'; this.parentNode.setAttribute('aria-disabled', 'true')"
                >More</button></div>""")
            page.evaluate(PAGE_SCRIPT, {"loadMore": "button", "clicks": 3})
            assert page.locator("button").inner_text() == "More!"
        finally:
            browser.close()
