from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest
from playwright.sync_api import sync_playwright

from app import db
from app.models import ScraperConfig


def settings(**extra):
    return {"start_url": "https://shop.example.org", "item_selector": "article",
            "fields": [{"name": "title", "selector": "h3"}], **extra}


def test_once_is_atomic_and_consumed_once():
    db.init()
    stamp = db.now(-10)
    scraper = db.create_scraper(settings(schedule_once=stamp), stamp)
    with db.connect() as connection:
        connection.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON scrapers "
                           "BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        db.queue_due(scraper)
    assert not db.list_runs(scraper)
    assert db.get_scraper(scraper)["next_run_at"] == stamp
    with db.connect() as connection:
        connection.execute("DROP TRIGGER fail_update")
    with ThreadPoolExecutor(4) as pool:
        claims = list(pool.map(db.queue_due, [scraper] * 4))
    job, = [claim for claim in claims if claim is not None]
    assert db.get_run(job)["config"]["schedule_once"] == stamp
    db.finish_run(job, "completed")
    assert db.queue_due(scraper) is None
    assert db.get_scraper(scraper)["next_run_at"] is None
    assert db.get_scraper(scraper)["config"]["schedule_once"] is None


def test_paused_run_defers_recurring_schedule():
    db.init()
    stamp = db.now(-10)
    scraper = db.create_scraper(settings(schedule_minutes=90), stamp)
    run = db.create_run(scraper, settings(), "manual")
    assert db.pause_run(run)
    assert db.queue_due(scraper) is None
    assert db.get_scraper(scraper)["next_run_at"] == stamp
    db.finish_run(run, "stopped")
    assert db.queue_due(scraper)
    assert db.get_scraper(scraper)["next_run_at"] >= db.now(89)


def test_schedule_validation(server):
    with pytest.raises(ValueError):
        ScraperConfig(**settings(schedule_once="2035-05-02T12:00"))
    with pytest.raises(ValueError):
        ScraperConfig(**settings(schedule_once=db.now(20), schedule_minutes=60))
    assert server.client.post("/api/scrapers", json=settings(schedule_once=db.now(-1))).status_code == 422


def test_schedule_editor(server):
    scraper = server.client.post("/api/scrapers", json=settings(start_url=server.url + "/demo/shop")).json()["id"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(timezone_id="Asia/Tokyo")
            for mode, field, value in [("once", "Run once at", "2090-08-07T11:00"),
                                       ("custom", "Interval in minutes", "95")]:
                page.goto(server.url + f"/#/edit/{scraper}")
                page.get_by_role("combobox", name="Repeat").select_option(mode)
                page.get_by_label(field).fill(value)
                with page.expect_response(lambda r: r.request.method == "PUT") as update:
                    page.get_by_role("button", name="Save", exact=True).click()
                assert update.value.ok
                saved = update.value.json()
                if mode == "once":
                    assert saved["next_run_at"] == "2090-08-07T02:00:00+00:00"
                else:
                    assert saved["config"]["schedule_minutes"] == 95
                    assert saved["config"]["schedule_once"] is None
                page.wait_for_url("**/#/scrapers")
        finally:
            browser.close()
