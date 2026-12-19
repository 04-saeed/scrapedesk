from types import SimpleNamespace

import pytest
from playwright.sync_api import sync_playwright

from app import config
from app.engine.spider import crawl_settings
from app.models import BrowserOptions, PageSource
from test_process_cleanup import wait_for_browser


def launch(**options):
    source = PageSource(mode="browser", start_url="https://example.org", browser=options)
    return crawl_settings(source, False, SimpleNamespace(browser_settings={"server": "test"}))


def test_options_cannot_disable_network_checks():
    default = launch()
    assert default["PLAYWRIGHT_LAUNCH_OPTIONS"]["headless"]
    request = SimpleNamespace(resource_type="image", url="https://example.org/image")
    assert default["PLAYWRIGHT_ABORT_REQUEST"](request)
    settings = launch(visible=True, block_images=False, block_fonts=False, concurrency=1, timeout_seconds=3)
    assert not settings["PLAYWRIGHT_LAUNCH_OPTIONS"]["headless"]
    assert settings["PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT"] == 3000
    assert settings["PLAYWRIGHT_MAX_PAGES_PER_CONTEXT"] == settings["CONCURRENT_REQUESTS_PER_DOMAIN"] == 1
    skip = settings["PLAYWRIGHT_ABORT_REQUEST"]
    assert not skip(request)
    request.resource_type = "media"
    assert skip(request)
    request.resource_type = "font"
    assert not skip(request)
    request.url = "http://127.0.0.1:9999/secret"
    assert skip(request)
    assert launch(timeout_seconds=300)["PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT"] == config.REQUEST_TIMEOUT * 1000


@pytest.mark.parametrize("invalid", [{"timeout_seconds": -1}, {"timeout_seconds": 301}, {"concurrency": 3}])
def test_browser_bounds(invalid):
    with pytest.raises(ValueError):
        BrowserOptions(**invalid)


def test_real_worker_resources_and_saved_options(server):
    data = {"name": "Resource check", "mode": "browser", "start_url": server.url + "/demo/shop-js",
            "delay": 30, "item_selector": "article", "fields": [{"name": "title", "selector": "h3"}],
            "browser": {"block_images": False, "concurrency": 1, "timeout_seconds": 20}}
    scraper = server.client.post("/api/scrapers", json=data).json()["id"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/edit/{scraper}")
            page.get_by_text("Browser settings", exact=True).click()
            assert not page.get_by_label("Skip images").is_checked()
            assert page.get_by_label("Concurrent browser pages").input_value() == "1"
            assert page.get_by_label("Navigation timeout in seconds").input_value() == "20"
            run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
            try:
                wait_for_browser(server, run_id)
                usage = server.client.get(f"/api/runs/{run_id}").json()["resources"]
                assert set(usage) == {"processes", "rss_bytes", "cpu_seconds"}
                assert usage["processes"] >= 3 and usage["rss_bytes"] > 0 and usage["cpu_seconds"] >= 0
            finally:
                server.client.post(f"/api/runs/{run_id}/stop")
        finally:
            browser.close()
