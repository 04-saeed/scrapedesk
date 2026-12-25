from playwright.sync_api import expect, sync_playwright

from app import db


def test_index_pages_and_projection():
    db.init()
    settings = {"name": "Sample", "start_url": "https://example.org"}
    scraper = db.create_scraper(settings, None)
    for _ in range(3):
        db.create_run(scraper, settings, "manual")
    first = db.run_index(None, False, "SAMP", 2)
    assert [r["id"] for r in first] == [3, 2]
    assert set(first[0]) == {"id", "status", "created_at", "name", "items"}
    assert [r["id"] for r in db.run_index(2, False, "", 2)] == [1]
    assert db.run_index(None, True, "", 2) == []
    assert db.run_index(None, False, "%", 2) == []


def test_library_navigation(server):
    settings = {"name": "Library demo", "start_url": server.url + "/demo/shop",
                "schedule_minutes": 60, "max_pages": 1, "item_selector": "article",
                "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/schedules")
            expect(page.locator("tr").filter(has_text="Library demo").get_by_role("link")).to_have_attribute(
                "href", f"#/edit/{scraper}")
            for label, action, tab in [("Datasets", "Explore rows", "Data"), ("Logs", "Read log", "Log")]:
                page.get_by_role("link", name=label, exact=True).click()
                page.get_by_label("Scraper name", exact=True).fill("Library demo")
                page.get_by_role("button", name="Search", exact=True).click()
                page.locator("tr").filter(has_text=f"#{run['id']} · Library demo").get_by_role("link", name=action).click()
                expect(page.get_by_role("tab", name=tab, exact=True)).to_have_attribute("aria-selected", "true")
            expect(page.locator("pre.log")).to_be_visible()
        finally:
            browser.close()
            server.client.delete(f"/api/scrapers/{scraper}")
