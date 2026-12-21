from playwright.sync_api import expect, sync_playwright

from app import db


def test_duplicate_accounting_and_deletion():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    assert db.mark_running(run)
    db.save_meter(run, {"bytes": 30})
    row = {"title": "Sample"}
    assert db.add_item(run, row)
    assert not db.add_item(run, row)
    assert db.save_page(run, [row, {"title": "Second"}, row], 1, "checkpoint")
    assert db.latest_rows(run) == [{"title": "Second"}, row]
    assert db.read_meter(run) == {"bytes": 30, "duplicates": 3}
    db.delete_scraper(scraper)
    db.save_meter(run, {"bytes": 40})
    assert db.read_meter(run) is None and not db.meta_get(f"duplicates:{run}")


def test_worker_stats_and_browser(server):
    settings = {"start_url": server.url + "/demo/shop?filter=private-value",
                "max_pages": 1, "item_selector": "article", "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    assert run["status"] == "completed"
    meter = run["meter"]
    assert meter["requests"] >= meter["success"] >= 1
    assert meter["bytes"] > 0 and meter["seconds"] > 0
    assert meter["origin"] == server.url.rstrip("/")
    assert "private-value" not in str(meter)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{run['id']}")
            expect(page.get_by_text("Duplicate rows", exact=True)).to_be_visible()
            expect(page.get_by_text("HTTP successes", exact=True)).to_be_visible()
        finally:
            browser.close()
