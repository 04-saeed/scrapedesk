import pytest
from playwright.sync_api import sync_playwright

from app.engine.detect import find_next_button
from app.models import ScraperConfig


def settings(url, **kwargs):
    return {"start_url": url, "name": "Next", "mode": "browser", "item_selector": "article.product-card",
            "fields": [{"name": "title", "selector": "h3"}], "next_button_selector": "button#more",
            "delay": 0.1, **kwargs}


@pytest.mark.parametrize("option", [{"scroll_times": 1}, {"load_more_selector": ".more"},
                                    {"next_selector": "a"}, {"html_page_param": "p"},
                                    {"next_button_selector": "//button"}])
def test_conflicting_options(option):
    with pytest.raises(ValueError, match="JavaScript Next"):
        ScraperConfig(**settings("https://shop.example.org", **option))


def test_only_suggest_unambiguous_paging_buttons():
    assert find_next_button('<nav><button aria-label="Next page">→</button></nav>') == "button"
    assert not find_next_button('<form><button>Next</button></form>')
    assert not find_next_button('<button>Next</button><button>Next page</button>')
    assert not find_next_button('<button aria-disabled="true">Next</button>')


@pytest.mark.parametrize("limit, pages, rows", [(50, 3, 18), (7, 2, 7)])
def test_worker_preserves_replaced_rows(server, limit, pages, rows):
    data = settings(server.url + "/demo/shop-next", max_items=limit)
    scraper = server.client.post("/api/scrapers", json=data).json()["id"]
    run = server.run_to_end(scraper)
    assert (run["status"], run["pages"], run["items"]) == ("completed", pages, rows), run
    records = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
    assert len({row["title"] for row in records}) == rows


def test_practice_wizard_populates_js_selector(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(30000)
            page.goto(server.url + "/#/new")
            with page.expect_response(lambda r: r.url.endswith("/api/detect")):
                page.get_by_role("button", name="Next button", exact=True).click()
            page.wait_for_function("document.querySelector('[placeholder=\"button.next\"]').value === 'button#more'")
            assert page.get_by_label("JavaScript Next button").is_visible()
        finally:
            browser.close()
