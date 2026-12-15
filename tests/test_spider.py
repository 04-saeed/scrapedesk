"""Fast, in-process tests of the deep-scraping logic inside ListingSpider.

These construct the spider directly and call its methods - no Scrapy reactor,
no network, no database - the same style as test_engine.py's pure-function tests.
"""

from types import SimpleNamespace

import scrapy
from scrapy.http import HtmlResponse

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
