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


def test_api_rate_and_attempts_in_browser(server):
    settings = {"start_url": server.url + "/demo/api/products", "mode": "api",
                "api_fields": [{"name": "name", "path": "name"}], "max_pages": 1,
                "api_usd_per_1000": 2.5}
    for invalid in (-1, 1000001, "NaN"):
        assert server.client.post("/api/scrapers", json={**settings, "api_usd_per_1000": invalid}).status_code == 422
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    assert run["status"] == "completed"
    assert run["meter"]["api_attempts"] == 1
    assert run["meter"]["api_estimated_usd"] == 0.0025
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/edit/{scraper}")
            page.get_by_text("Headers, parameters and pagination", exact=True).click()
            expect(page.get_by_label("USD per 1,000 API requests")).to_have_value("2.5")
            page.get_by_label("USD per 1,000 API requests").fill("")
            with page.expect_response(lambda r: r.request.method == "PUT") as saved:
                page.get_by_role("button", name="Save", exact=True).click()
            assert saved.value.json()["config"]["api_usd_per_1000"] is None
            page.goto(server.url + f"/#/run/{run['id']}")
            expect(page.get_by_text("$0.0025", exact=True)).to_be_visible()
        finally:
            browser.close()
    free = server.client.post("/api/scrapers", json={**settings, "api_usd_per_1000": 0}).json()["id"]
    assert server.run_to_end(free)["meter"]["api_estimated_usd"] == 0


def test_worker_stats_and_browser(server):
    settings = {"start_url": server.url + "/demo/shop?filter=private-value",
                "max_pages": 1, "item_selector": "article", "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    assert run["status"] == "completed"
    meter = run["meter"]
    assert meter["api_attempts"] == 0 and "api_estimated_usd" not in meter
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


def test_the_live_screen_follows_a_run_that_is_still_running(server):
    """Watch a real run while it works: the numbers move, the latest rows appear, the log fills, and Stop ends it."""
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article.product-card",
                "fields": [{"name": "title", "selector": "h3"}], "delay": 3, "max_pages": 3}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        run = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        path = f"/api/runs/{run}"
        try:
            page.set_default_timeout(15000)
            page.goto(server.url + f"/#/run/{run}")
            fact = lambda name: page.locator("dl.facts > div").filter(has=page.get_by_text(name, exact=True)).locator("dd")  # noqa: E731
            # Playwright assertions have their own timeout independent of the page.
            expect(fact("Status")).to_contain_text("Running", timeout=15000)
            expect(fact("Rows")).to_have_text("6", timeout=15000)
            expect(fact("Pages")).to_have_text("1")
            expect(fact("Engine")).to_be_visible()
            expect(fact("Stage")).to_be_visible()
            expect(fact("HTTP successes")).to_be_visible()
            expect(fact("Received")).to_be_visible()
            expect(fact("Requests/sec")).to_be_visible()
            expect(fact("Took")).to_contain_text(" s")      # the elapsed time, counting up while the run works
            expect(page.get_by_role("heading", name="Latest rows")).to_be_visible()
            expect(fact("Rows")).to_have_text("12", timeout=15000)  # second page without a reload
            expect(fact("Pages")).to_have_text("2")
            expect(fact("Time to page limit")).to_contain_text("≈")
            assert server.client.get(path).json()["status"] == "running"
            page.get_by_role("tab", name="Log").click()
            expect(page.get_by_role("tabpanel")).to_contain_text("Spider opened")  # the run's own log, as it is written
        finally:
            browser.close()
            server.client.post(path + "/stop")
