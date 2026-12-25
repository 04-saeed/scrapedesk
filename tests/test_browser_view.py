"""The picture of the page the browser last loaded, shown on the live run screen (app/engine/snapshot.py).

The pieces that need no browser are tested directly: what is kept, where, for how long and for which runs. One test drives
a real local Chromium through the practice site and fetches the picture over the API. Nothing here touches a real website,
and none of it was run on Windows."""

import asyncio
import os

import pytest
from playwright.sync_api import sync_playwright
from scrapy_playwright.page import PageMethod

from app import config
from app.engine import snapshot
from app.engine.spider import ListingSpider, Outcome
from app.models import FieldRule, ScraperConfig

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 600 + b"\xff\xd9"


class FakePage:
    """What snapshot.capture needs of a Playwright page: an awaitable screenshot()."""

    def __init__(self, *pictures):
        self.pictures = list(pictures)
        self.calls = []

    async def screenshot(self, **options):
        self.calls.append(options)
        picture = self.pictures.pop(0) if len(self.pictures) > 1 else self.pictures[0]
        if isinstance(picture, Exception):
            raise picture
        return picture


def capture(page, run_id):
    asyncio.run(snapshot.capture(page, run_id))


@pytest.fixture(autouse=True)
def screens(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SCREEN_DIR", tmp_path / "screens")
    snapshot._taken.clear()
    yield tmp_path / "screens"
    snapshot._taken.clear()


def test_a_picture_is_kept_as_a_jpeg_for_that_run_only(screens):
    page = FakePage(JPEG)
    capture(page, 7)
    assert snapshot.read(7) == JPEG
    assert snapshot.read(8) is None
    assert sorted(path.name for path in screens.iterdir()) == ["run_7.jpg"]  # no temporary file is left behind
    assert page.calls[0]["type"] == "jpeg" and page.calls[0]["timeout"] == snapshot.TIMEOUT_MS
    assert "full_page" not in page.calls[0]  # only what is visible, never a whole long page
    assert snapshot.taken_at(7).endswith("+00:00") and snapshot.taken_at(8) is None


@pytest.mark.skipif(os.name == "nt", reason="file permissions are not checked on Windows")
def test_the_picture_is_readable_by_this_user_only(screens):
    capture(FakePage(JPEG), 3)
    assert (snapshot.path_for(3).stat().st_mode & 0o777) == 0o600


def test_pictures_are_taken_at_most_every_two_seconds(monkeypatch):
    clock = iter([100.0, 100.5, 101.9, 102.1])
    monkeypatch.setattr(snapshot, "_clock", lambda: next(clock))
    page = FakePage(JPEG)
    for _ in range(4):
        capture(page, 1)
    assert len(page.calls) == 2  # at 100.0 and at 102.1


def test_a_picture_over_the_size_limit_is_retried_smaller_and_then_dropped():
    big = b"\xff\xd8" + b"\x00" * (snapshot.MAX_BYTES + 1)
    again_big = FakePage(big, big)
    capture(again_big, 1)
    assert [call["quality"] for call in again_big.calls] == [60, 35]
    assert snapshot.read(1) is None

    snapshot._taken.clear()
    smaller = FakePage(big, JPEG)
    capture(smaller, 2)
    assert snapshot.read(2) == JPEG


def test_a_picture_that_cannot_be_taken_never_stops_the_run(screens):
    capture(FakePage(TimeoutError("the page closed")), 4)  # no exception escapes
    capture(FakePage(b""), 5)
    capture(FakePage(JPEG), 0)  # a test of a page has no run
    assert not screens.exists() or not any(screens.iterdir())


def test_a_new_picture_replaces_the_old_one(monkeypatch):
    clock = iter([10.0, 20.0])
    monkeypatch.setattr(snapshot, "_clock", lambda: next(clock))
    first, second = JPEG, JPEG + b"\x00\x01"
    capture(FakePage(first), 6)
    capture(FakePage(second), 6)
    assert snapshot.read(6) == second


def test_forgetting_a_run_removes_its_picture_and_a_missing_one_is_fine(screens):
    capture(FakePage(JPEG), 9)
    snapshot.forget(9)
    assert snapshot.read(9) is None
    snapshot.forget(9)  # nothing left: not an error
    snapshot.forget(12345)


def test_an_oversize_file_on_disk_is_not_served(screens):
    screens.mkdir(parents=True)
    snapshot.path_for(2).write_bytes(b"\xff\xd8" + b"\x00" * (snapshot.MAX_BYTES + 5))
    assert snapshot.read(2) is None


# ---------------------------------------------------------------- which runs are photographed

def spider(**overrides):
    defaults = dict(start_url="https://a.test/list", item_selector="li", fields=[FieldRule(name="t")], mode="browser")
    return ListingSpider(source=ScraperConfig(**{**defaults, **overrides}), outcome=Outcome(run_id=5))


def takes_a_picture(request) -> bool:
    return any(isinstance(method, PageMethod) and method.method is snapshot.capture
               for method in request.meta.get("playwright_page_methods", []))


def test_a_browser_run_asks_for_a_picture_after_the_page_is_ready():
    request = spider().build_request("https://a.test/list")
    methods = request.meta["playwright_page_methods"]
    assert takes_a_picture(request)
    assert methods[-1].method is snapshot.capture and methods[-1].args == (5,)  # last: after the page has settled


def test_a_listing_page_and_a_detail_page_are_both_photographed():
    s = spider(detail_link_selector="a", detail_depth=1)
    assert takes_a_picture(s.build_detail_request("https://a.test/item/1", {"t": "x"}, "https://a.test/list"))


def test_a_fast_run_has_no_browser_and_so_no_picture():
    assert not takes_a_picture(spider(mode="http").build_request("https://a.test/list"))


def test_a_test_of_the_page_takes_no_picture():
    s = ListingSpider(source=ScraperConfig(start_url="https://a.test/list", item_selector="li", mode="browser",
                                           fields=[FieldRule(name="t")]), outcome=Outcome(run_id=5), fetch_only=True)
    assert not takes_a_picture(s.build_request("https://a.test/list"))


def test_a_run_with_no_id_takes_no_picture():
    s = ListingSpider(source=ScraperConfig(start_url="https://a.test/list", item_selector="li", mode="browser",
                                           fields=[FieldRule(name="t")]), outcome=Outcome(run_id=0))
    assert not takes_a_picture(s.build_request("https://a.test/list"))


def test_a_run_that_uses_a_saved_sign_in_session_is_never_photographed():
    s = spider(profile_id="a" * 32)
    assert not takes_a_picture(s.build_request("https://a.test/list"))
    assert not takes_a_picture(s.build_detail_request("https://a.test/item/1", {"t": "x"}, "https://a.test/list"))


# ---------------------------------------------------------------- the whole way, in a real browser

@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        yield browser
        browser.close()


def test_a_browser_run_keeps_a_picture_that_the_api_serves_and_the_screen_shows(server, chromium, tmp_path):
    scraper = server.client.post("/api/scrapers", json={
        "name": "picture-run", "start_url": server.url + "/demo/shop-js", "mode": "browser", "item_selector": "article",
        "fields": [{"name": "title", "selector": "h3"}], "max_pages": 1}).json()
    try:
        run = server.run_to_end(scraper["id"])
        assert run["status"] in ("completed", "partial"), run
        info = server.client.get(f"/api/runs/{run['id']}").json()
        assert info["screenshot_at"]
        picture = server.client.get(f"/api/runs/{run['id']}/screenshot")
        assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"
        assert picture.content[:3] == b"\xff\xd8\xff" and 1000 < len(picture.content) <= snapshot.MAX_BYTES
        assert picture.headers["cache-control"] == "no-store" and picture.headers["x-content-type-options"] == "nosniff"
        assert picture.headers["cross-origin-resource-policy"] == "same-origin"

        page = chromium.new_page(viewport={"width": 1280, "height": 1200})
        try:
            page.goto(f"{server.url}/#/run/{run['id']}")
            page.get_by_role("heading", name="Browser view").wait_for()
            page.get_by_alt_text("The page the browser last loaded for this run, as a picture").wait_for()
            assert page.evaluate("document.querySelector('.browser-view img').complete") is True
            assert page.evaluate("document.querySelector('.browser-view img').naturalWidth") > 100
        finally:
            page.close()
    finally:
        server.client.delete(f"/api/scrapers/{scraper['id']}")
    assert snapshot.read(run["id"]) is None, "deleting the scraper deletes its pictures"


def test_a_fast_run_has_no_picture_and_the_screen_has_no_browser_view(server, chromium):
    scraper = server.client.post("/api/scrapers", json={
        "name": "no-picture-run", "start_url": server.url + "/demo/shop", "mode": "http", "item_selector": "article",
        "fields": [{"name": "title", "selector": "h3"}], "max_pages": 1}).json()
    try:
        run = server.run_to_end(scraper["id"])
        assert server.client.get(f"/api/runs/{run['id']}").json()["screenshot_at"] is None
        assert server.client.get(f"/api/runs/{run['id']}/screenshot").status_code == 404
        assert server.client.get("/api/runs/999999999/screenshot").status_code == 404
        page = chromium.new_page()
        try:
            page.goto(f"{server.url}/#/run/{run['id']}")
            page.get_by_role("heading", name=f"no-picture-run, run #{run['id']}").wait_for()
            assert page.locator(".browser-view").count() == 0
        finally:
            page.close()
    finally:
        server.client.delete(f"/api/scrapers/{scraper['id']}")
