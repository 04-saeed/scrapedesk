import json
import sqlite3

from playwright.sync_api import expect, sync_playwright


def test_private_response_headers(server):
    for path in ("/", "/index.html"):
        response = server.client.get(path)
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert "img-src 'self';" in response.headers["Content-Security-Policy"]
    for path in ("/api/meta", "/api/runs", "/api/scrapers", "/api/profiles"):
        response = server.client.get(path)
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["Cross-Origin-Resource-Policy"] == "same-origin"


def test_opening_run_does_not_fetch_scraped_images(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article", "max_pages": 1,
                "fields": [{"name": "title", "selector": "h3"}, {"name": "photo", "selector": "img", "type": "image"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    assert run["items"] > 0
    with sqlite3.connect(server.database) as conn:
        conn.execute("UPDATE items SET data=? WHERE run_id=?", (json.dumps({
            "photo": "https://images.example.org/item.png",
            "title": "https://fixture:dummy-password@example.org/"}), run["id"]))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            attempts = []
            def block(route):
                attempts.append(route.request.url)
                route.abort()
            page.route("https://images.example.org/**", block)
            page.goto(server.url + f"/#/run/{run['id']}")
            table = page.locator(".explorer-table")
            link = table.get_by_role("link", name="Open image · images.example.org").first
            expect(link).to_have_attribute("rel", "noopener noreferrer")
            expect(table.locator("img")).to_have_count(0)
            assert "dummy-password" not in table.inner_html()
            assert not attempts
        finally:
            browser.close()
            server.client.delete(f"/api/scrapers/{scraper}")
