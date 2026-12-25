"""One page written several ways is still one page: relative links, fragments and unusable schemes.

Pure in-process tests (no network, no database), in the style of test_spider.py. Not run on Windows."""

import pytest
import scrapy
from scrapy.http import HtmlResponse

from app.engine import details
from app.engine.extract import extract_rows_with_links, safe_url
from app.engine.spider import ListingSpider, Outcome
from app.models import FieldRule, ScraperConfig


@pytest.mark.parametrize("base, link, expected", [
    ("https://a.test/dir/page", "../x?y=1", "https://a.test/x?y=1"),
    ("https://a.test/dir/page", "/root", "https://a.test/root"),
    ("https://a.test/dir/page", "next", "https://a.test/dir/next"),
    ("https://a.test/dir/page", "//cdn.a.test/z", "https://cdn.a.test/z"),
    ("https://a.test/dir/page", "  /padded  ", "https://a.test/padded"),
    ("https://a.test/dir/page", "https://b.test/abs", "https://b.test/abs"),
])
def test_links_are_made_absolute(base, link, expected):
    assert safe_url(base, link) == expected


@pytest.mark.parametrize("link", ["javascript:alert(1)", "mailto:a@b.test", "tel:+962790123456", "data:text/html,hi",
                                  "file:///etc/passwd", "ftp://a.test/f", ""])
def test_only_web_addresses_are_kept(link):
    assert safe_url("https://a.test/", link) == ""


def test_a_fragment_does_not_make_a_different_page():
    assert details.clean_link("https://a.test/item/1#reviews") == "https://a.test/item/1"
    assert details.clean_link("https://a.test/item/1?tab=2#top") == "https://a.test/item/1?tab=2"
    assert details.clean_link("https://a.test/item/1") == "https://a.test/item/1"


def test_a_different_query_is_a_different_page():
    assert details.clean_link("https://a.test/item?id=1") != details.clean_link("https://a.test/item?id=2")


def spider(**overrides):
    defaults = dict(start_url="https://a.test/list", item_selector="li", fields=[FieldRule(name="t")],
                    detail_link_selector="a", detail_depth=1)
    return ListingSpider(source=ScraperConfig(**{**defaults, **overrides}), outcome=Outcome(run_id=1))


def test_the_same_link_written_three_ways_is_fetched_once():
    html = ('<ul><li>One <a href="/item/1">a</a></li><li>Again <a href="/item/1#reviews">b</a></li>'
            '<li>Relative <a href="item/1">c</a></li></ul>')
    response = HtmlResponse("https://a.test/item-list", body=html.encode(), encoding="utf-8",
                            request=scrapy.Request("https://a.test/item-list"))
    pairs = extract_rows_with_links(response.text, response.url, "li", [FieldRule(name="t")], "a")
    s = spider(start_url="https://a.test/item-list")
    requests = [r for r in s.process_pairs(pairs, response.url) if isinstance(r, scrapy.Request)]
    assert [r.url for r in requests] == ["https://a.test/item/1"]
    assert s.pending_rows == 1, "the other two rows are not waiting for a page that was already asked for"
