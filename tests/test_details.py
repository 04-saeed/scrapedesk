"""Shared detail extraction, scope enforcement, and real worker integration."""

import pytest
from netsupport import Site, probe, redirect, reply
from playwright.sync_api import sync_playwright
from scrapy.http import HtmlResponse

from app import db, main
from app.engine import details
from app.engine.spider import ListingSpider, Outcome
from app.models import ScraperConfig


def config(url="https://shop.example.org/list", **extra):
    return {"start_url": url, "item_selector": "article", "fields": [{"name": "name", "selector": "h3"}],
            "detail_link_selector": "h3 a", "detail_next_selector": "a.location", "detail_depth": 2,
            "detail_fields": [{"name": "email", "selector": "a[href^='mailto']"},
                              {"name": "city", "selector": ".city"}], **extra}


@pytest.mark.parametrize("origin", ["https://127.0.0.1", "https://*.example.org", "http://store.example.org",
                                    "https://store.example.org/private", "https://store.example.org?key=123"])
def test_invalid_permissions(origin):
    with pytest.raises(ValueError):
        ScraperConfig(**config(detail_origins=origin))


def test_external_scope_is_exact_and_no_missing_field_erases_earlier_data():
    settings = ScraperConfig(**config(detail_origins="https://catalog.example.org"))
    scope = details.external_origins(settings.detail_origins)
    assert details.permitted("https://catalog.example.org/item", settings.start_url, scope)
    for host in ("catalog.example.org:8443", "a.catalog.example.org", "catalog.example.org.fake.test"):
        assert not details.permitted("https://" + host, settings.start_url, scope)
    row, url = details.merge('<a class="location" href="../place#top">X</a>', settings.start_url,
                             {"city": "Amman"}, settings, 1)
    assert row == {"city": "Amman"} and url == "https://shop.example.org/place"


def test_preview_does_not_follow_unapproved_links(monkeypatch):
    settings = ScraperConfig(**config())
    calls = []

    def load(source, wait_for):
        calls.append(source.start_url)
        return {"url": source.start_url, "html": '<article><h3><a href="https://other.test/">A</a></h3></article>'}

    monkeypatch.setattr(main, "load", load)
    assert main.preview(settings)["rows"] == [{"name": "A"}]
    assert calls == [settings.start_url]


def test_pending_rows_and_detail_budget(monkeypatch):
    monkeypatch.setattr(db, "set_pages", lambda *a: None)
    settings = ScraperConfig(**config(max_detail_pages=1, max_items=1))
    spider = ListingSpider(source=settings, outcome=Outcome())
    html = b'<article><h3><a href="/a">A</a></h3></article><article><h3><a href="/b">B</a></h3></article>'
    request, = spider.parse(HtmlResponse(settings.start_url, body=html, encoding="utf8"))
    detail = HtmlResponse(request.url, request=request, encoding="utf8", body=b'<a class="location" href="/c">C</a>')
    row, = spider.parse_detail(detail)
    assert row["name"] == "A" and spider.pending_rows == 0 and spider.detail_count == 1


@pytest.mark.parametrize("mode", ["http", "browser"])
def test_redirect_scope_enforced_before_contact(mode):
    other = Site({"/other": lambda h: reply(h, 200, b"outside")})
    first = Site({"/start": redirect("/middle"), "/middle": redirect(other.url + "/other")})
    try:
        result = probe({"start_url": first.url + "/start", "restrict_redirects_to_origin": True, "mode": mode},
                       allow=[first.allow, other.allow])
        assert "/middle" in first.paths(), (result["error"], result["log"][-1800:])
        assert not other.requests
    finally:
        first.stop()
        other.stop()


def test_browser_guard_login_never_answers_site_challenges():
    site = Site({"/login": lambda h: reply(h, 401, headers=[("WWW-Authenticate", 'Basic realm="ScrapeDesk guard"')])})
    try:
        probe({"start_url": site.url + "/login", "mode": "browser", "restrict_redirects_to_origin": True},
              allow=[site.allow])
        assert "/login" in site.paths()
        for request in site.requests:
            assert not {"authorization", "proxy-authorization"}.intersection(request["headers"])
    finally:
        site.stop()


def test_browser_permits_same_origin_detail_page():
    site = Site({"/start": redirect("/end"), "/end": lambda h: reply(h, 200, b"<p>Allowed</p>")})
    try:
        result = probe({"start_url": site.url + "/start", "mode": "browser", "restrict_redirects_to_origin": True},
                       allow=[site.allow])
        assert "Allowed" in result["page"]["html"]
    finally:
        site.stop()


def test_two_levels_preview_worker_and_editor(server):
    data = config(server.url + "/demo/directory", max_items=1, max_detail_pages=2, delay=0.1)
    preview = server.client.post("/api/preview", json=data).json()["rows"][0]
    assert preview["city"] and preview["email"]
    scraper = server.client.post("/api/scrapers", json=data).json()["id"]
    run = server.run_to_end(scraper)
    assert run["items"] == 1
    row, = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
    assert row["source_url"].endswith("/location")
    assert all(row[key] == value for key, value in preview.items())
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(5000)
            page.goto(server.url + f"/#/edit/{scraper}")
            assert page.get_by_label("Detail levels").input_value() == "2"
            assert page.get_by_label("Link on each detail page").input_value() == "a.location"
        finally:
            browser.close()
