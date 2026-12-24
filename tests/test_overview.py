from playwright.sync_api import expect, sync_playwright

from app import db


def test_history_totals():
    db.init()
    empty = db.stats()
    assert empty["average_seconds"] is None and empty["usage"]["priced_usd"] is None
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {"mode": "api"}, "manual")
    db.create_run(scraper, {"mode": "browser"}, "manual")
    with db.connect() as conn:
        conn.execute("""UPDATE runs SET started_at='2026-01-01T00:00:00+00:00',
                     finished_at='2026-01-01T00:00:13+00:00', pages=3,
                     status='completed' WHERE id=?""", (run,))
    db.meta_set("ai-usage:2026-01-01", '{"requests":7,"estimated_usd":0.25}')
    db.meta_set(f"proxy-usage:{run}", '{"bytes":4096,"estimated_usd":0.5}')
    db.meta_set("unrelated", "not-json")
    stats = db.stats()
    assert stats["engines"] == [{"engine": "API", "runs": 1, "pages": 3}]
    assert stats["by_status"] == {"completed": 1, "queued": 1}
    assert stats["average_seconds"] == 13
    assert stats["usage"] == {"proxy_bytes": 4096, "ai_requests": 7, "priced_usd": 0.75,
                              "api_attempts": 0, "api_unpriced_attempts": 0, "api_estimated_usd": None}
    db.delete_scraper(scraper)
    assert db.stats()["usage"]["priced_usd"] == 0.25


def test_api_cost_uses_saved_run_rates():
    db.init()
    scraper = db.create_scraper({"mode": "api", "api_usd_per_1000": 99}, None)
    for rate, attempts in [(None, 3), (0, 4), (2.5, 10), (5, 5)]:
        run = db.create_run(scraper, {"mode": "api", "api_usd_per_1000": rate}, "manual")
        db.meta_set(f"meter:{run}", '{"api_attempts":%d}' % attempts)
        if rate is None:
            assert db.stats()["usage"]["priced_usd"] is None
        elif rate == 0:
            assert db.stats()["usage"]["priced_usd"] == 0
    db.meta_set("ai-usage:2026-01-01", '{"requests":1,"estimated_usd":0.25}')
    usage = db.stats()["usage"]
    assert usage["api_attempts"] == 22 and usage["api_unpriced_attempts"] == 3
    assert usage["api_estimated_usd"] == 0.05 and usage["priced_usd"] == 0.30
    db.delete_scraper(scraper)
    assert db.stats()["usage"]["priced_usd"] == 0.25


def test_overview_on_phone(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 820})
            page.goto(server.url + "/#/")
            expect(page.get_by_role("heading", name="Recorded service usage")).to_be_visible()
            expect(page.get_by_text("Average duration", exact=True)).to_be_visible()
            expect(page.get_by_text("API attempts", exact=True)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        finally:
            browser.close()
