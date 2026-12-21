import json

import pytest
from playwright.sync_api import expect, sync_playwright

from app import diagnostics


@pytest.mark.parametrize("message, expected", [
    ("HTTP 401", "Access denied"), ("HTTP 429", "Request rate limited"),
    ("robots.txt", "Restricted by robots.txt"), ("certificate", "TLS verification failed"),
    ("nothing matched", "No matching elements"), ("next page", "Pagination stopped"),
])
def test_allowlisted_report(message, expected):
    run = dict(id=1, status="failed", pages=1, items=0, message=message + " secret-value",
               config={"name": "secret-value", "mode": "secret-value", "api_headers": {"X": "secret-value"}})
    report = diagnostics.report(run, {"origin": "secret-value", "bytes": 20, "seconds": "secret-value"})
    assert report["diagnosis"][0] == expected
    assert report["metrics"] == {"bytes": 20}
    assert "secret-value" not in json.dumps(report)


def test_restriction_download(server):
    settings = {"start_url": server.url + "/demo/private", "item_selector": "article",
                "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{run['id']}")
            expect(page.get_by_role("heading", name="Restricted by robots.txt")).to_be_visible()
            with page.expect_download() as event:
                page.get_by_role("link", name="Download diagnostics").click()
            content = event.value.path().read_text(encoding="utf8")
            assert server.url not in content and "/demo/private" not in content
            assert json.loads(content)["diagnosis"] == run["diagnosis"]
        finally:
            browser.close()
