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


def test_data_file_runs_are_counted_as_their_own_engine():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {"mode": "file"}, "manual")
    with db.connect() as conn:
        conn.execute("""UPDATE runs SET started_at='2026-01-01T00:00:00+00:00',
                     finished_at='2026-01-01T00:00:02+00:00', pages=1, status='completed' WHERE id=?""", (run,))
    assert {"engine": "Data file", "runs": 1, "pages": 1} in db.stats()["engines"]
    assert "Other" not in {row["engine"] for row in db.stats()["engines"]}
    db.delete_scraper(scraper)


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


def test_the_overview_shows_the_numbers_the_saved_history_gives(server):
    """After a real run the screen and the app's own statistics must agree: nothing on the Overview is made up."""
    created = server.client.post("/api/scrapers", json={
        "name": "overview numbers", "start_url": server.url + "/demo/shop", "item_selector": "article.product-card",
        "fields": [{"name": "title", "selector": "h3"}], "max_pages": 1, "delay": 0.1})
    assert created.status_code == 201, created.text
    run = server.run_to_end(created.json()["id"])
    assert run["status"] == "completed" and run["items"] == 6, run
    stats = server.client.get("/api/stats").json()
    assert stats["runs"] >= 1 and stats["items"] >= 6 and stats["by_status"].get("completed", 0) >= 1

    def plain(text):
        return text.replace(",", "").strip()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/")
            expect(page.get_by_text("Average duration", exact=True)).to_be_visible()
            tiles = {plain(t.locator("span").inner_text()): plain(t.locator("strong").inner_text())
                     for t in page.locator(".stats .stat").all()}
            facts = {plain(d.locator("dt").inner_text()): plain(d.locator("dd").inner_text())
                     for d in page.locator("dl.run-facts > div").all()}
            engines = page.get_by_role("heading", name="Engine usage").locator("xpath=..").locator("tbody tr").all()
            recent = page.get_by_role("heading", name="Recent runs").locator("xpath=..").locator("tbody tr").all()
            page.get_by_text("Show as a table", exact=True).click()   # the chart's own numbers, as a table
            table = page.locator("details").filter(has_text="Show as a table").locator("tbody tr")
            today = page.evaluate("new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })")
            chart_days = table.count()
            today_rows = int(plain(table.filter(has_text=today).locator("td").nth(1).inner_text()))
        finally:
            browser.close()
    counts = stats["by_status"]
    assert tiles["Scrapers"] == str(stats["scrapers"]) and tiles["Runs"] == str(stats["runs"])
    assert tiles["Rows stored"] == str(stats["items"])
    assert tiles["Runs that succeeded"] == (f"{stats['success_rate']}%" if stats["success_rate"] is not None else "–")
    assert facts["Queued or running"] == str((counts.get("running", 0)) + counts.get("queued", 0))
    assert facts["Completed"] == str(counts.get("completed", 0)) and facts["Failed"] == str(counts.get("failed", 0))
    if stats["average_seconds"] is None:
        assert facts["Average duration"] == "–"
    else:  # JavaScript writes 1 where Python writes 1.0, so compare the number
        assert float(facts["Average duration"].removesuffix(" s")) == stats["average_seconds"]
    assert len(engines) == len(stats["engines"]) >= 1
    assert 1 <= len(recent) <= 8
    assert chart_days == 14 and today_rows >= 6   # the run above finished today and put 6 rows on today's bar
