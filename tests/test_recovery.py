import asyncio
import json
import sqlite3
import time

import pytest
from playwright.sync_api import sync_playwright
from scrapy import Request
from scrapy.http import HtmlResponse

from app import db, jobs, vault
from app.engine.spider import ListingSpider, Outcome
from app.models import ScraperConfig


@pytest.fixture
def run_id():
    vault.reset()
    db.init()
    settings = {"start_url": "https://shop.example.org", "item_selector": "li", "fields": [{"name": "value"}]}
    scraper = db.create_scraper(settings, None)
    run = db.create_run(scraper, settings, "manual")
    assert db.mark_running(run)
    yield run
    vault.reset()


def test_interrupted_page_retains_atomic_checkpoint(run_id):
    source = ScraperConfig(**db.get_run(run_id)["config"])
    spider = ListingSpider(source=source, outcome=Outcome(run_id=run_id, persist_pages=True))
    response = HtmlResponse(source.start_url, encoding="utf8",
                            body=b'<li>First</li><a rel="next" href="/second?cursor=private-value">Next</a>',
                            request=Request(source.start_url))
    request, = spider.parse(response)
    token = db.meta_get(f"checkpoint:{run_id}")
    assert "private-value" not in token
    db.recover_interrupted()
    assert db.get_run(run_id)["status"] == "interrupted"
    assert not db.save_page(run_id, [{"value": "late"}], 2, "bad")
    assert db.resume_run(run_id) and not db.resume_run(run_id)
    assert db.mark_running(run_id)
    state = json.loads(vault.decrypt(token))
    resumed = ListingSpider(source=source, outcome=Outcome(run_id=run_id, resume=state))
    assert asyncio.run(anext(resumed.start())).url == request.url
    db.finish_run(run_id, "completed")
    assert db.meta_get(f"checkpoint:{run_id}") is None and db.get_run(run_id)["items"] == 1


def test_cancel_paused_and_ignore_stale_completion(run_id):
    dispatcher = jobs.Dispatcher()
    assert dispatcher.pause(run_id)
    db.finish_run(run_id, "completed")
    assert db.get_run(run_id)["status"] == "paused"
    assert dispatcher.queue(db.get_scraper(db.get_run(run_id)["scraper_id"])) == run_id
    dispatcher.stop(run_id)
    assert not dispatcher.resume(run_id)
    assert db.get_run(run_id)["status"] == "stopped"


def test_page_and_checkpoint_roll_back_together(run_id):
    assert db.save_page(run_id, [{"value": "first"}], 1, "initial")
    with pytest.raises(TypeError):
        db.save_page(run_id, [{"value": "second"}, {"value": object()}], 2, "next")
    assert db.meta_get(f"checkpoint:{run_id}") == "initial"
    assert db.all_items(run_id) == [{"value": "first"}]


def test_manual_verification_requires_confirmation_and_stops_on_repeat(monkeypatch):
    from fastapi import HTTPException
    from app import main, profiles
    from app.engine import worker

    db.init()
    settings = {"start_url": "https://shop.example.org", "mode": "browser",
                "item_selector": "li", "fields": [{"name": "title"}]}
    run = db.create_run(db.create_scraper(settings, None), settings, "manual")
    assert db.pause_run(run, "waiting_verification")
    identity = "b" * 32
    with pytest.raises(HTTPException, match="Confirm"):
        main.resume_run(run, profile_id=identity)
    with pytest.raises(HTTPException, match="verified session"):
        main.resume_run(run, confirmed=True)
    checked = []
    monkeypatch.setattr(profiles, "for_run", lambda key, url: checked.append((key, url)))
    assert main.resume_run(run, True, identity)["status"] == "queued"
    assert checked == [(identity, settings["start_url"])]
    assert db.mark_running(run)

    def challenge(source, outcome):
        assert source.profile_id == identity
        outcome.waiting = "waiting_verification"
        outcome.blocked = True

    monkeypatch.setattr(worker, "read_keys", lambda: {})
    monkeypatch.setattr(worker, "crawl", challenge)
    worker.run(run)
    assert db.get_run(run)["status"] == "blocked"
    assert not db.resume_run(run)
    assert db.meta_get(f"verified:{run}") is None


def test_pause_resume_real_worker(server):
    data = {"start_url": server.url + "/demo/shop", "item_selector": "article", "max_pages": 3, "delay": 3,
            "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=data).json()["id"]
    run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    path = f"/api/runs/{run_id}"

    def until(predicate):
        deadline = time.monotonic() + 75
        while time.monotonic() < deadline:
            run = server.client.get(path).json()
            if predicate(run):
                return run
            time.sleep(0.15)
        pytest.fail(str(run))

    first = until(lambda r: r["items"] > 0 or r["status"] not in ("running", "queued"))
    assert first["status"] == "running" and first["items"] == 6, first
    assert first["meter"]["seconds"] >= 0
    assert len(first["recent"]) == 3 and all(set(row) == {"title"} for row in first["recent"])
    assert server.client.post(path + "/pause").json()["status"] == "paused"
    with sqlite3.connect(server.database) as conn:
        assert conn.execute("SELECT value FROM meta WHERE key=?", (f"checkpoint:{run_id}",)).fetchone()
    assert server.client.post(path + "/resume").status_code == 200
    final = until(lambda r: r["status"] not in ("queued", "running"))
    assert (final["status"], final["pages"], final["items"]) == ("completed", 3, 18), final
    assert final["meter"]["seconds"] >= first["meter"]["seconds"]
    assert final["meter"]["duplicates"] == 0
    assert server.client.post(path + "/resume").status_code == 409


def test_retry_claim_is_atomic(run_id):
    from concurrent.futures import ThreadPoolExecutor

    assert db.retry_failed(run_id) is None
    db.finish_run(run_id, "failed")
    with ThreadPoolExecutor(4) as pool:
        claims = list(pool.map(db.retry_failed, [run_id] * 4))
    new_id, = [claim for claim in claims if claim]
    assert db.get_run(new_id)["status"] == "queued"
    assert db.get_run(run_id)["status"] == "failed"


def test_retry_requires_repeat_permission(run_id):
    from app import main

    cfg = {**db.get_run(run_id)["config"], "api_method": "POST"}
    scraper = db.create_scraper(cfg, None)
    failed = db.create_run(scraper, cfg, "manual")
    db.finish_run(failed, "failed")
    with pytest.raises(main.HTTPException) as error:
        main.retry_run(failed)
    assert error.value.status_code == 409
    assert main.retry_run(failed, confirmed=True)["run_id"] != failed


def test_retry_in_chromium(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article",
                "fields": [{"name": "title", "selector": "h3"}], "max_pages": 1}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    with sqlite3.connect(server.database) as con:
        failed = con.execute(
            "INSERT INTO runs (scraper_id, config, source, status, created_at) "
            "SELECT id, config, 'manual', 'failed', ? FROM scrapers WHERE id=?", (db.now(), scraper)
        ).lastrowid
    path = f"/api/runs/{failed}/retry"
    edit = f"/api/scrapers/{scraper}"
    changed = {**settings, "start_url": server.url + "/demo/embedded"}
    assert server.client.put(edit, json=changed).is_success
    assert server.client.post(path).status_code == 409
    assert server.client.put(edit, json=settings).is_success
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{failed}")
            with page.expect_response(server.url + path + "?confirmed=false") as result:
                page.get_by_role("button", name="Retry", exact=True).click()
            assert result.value.ok
            new_id = result.value.json()["run_id"]
            assert new_id != failed
            page.wait_for_url(server.url + f"/#/run/{new_id}")
        finally:
            browser.close()


def test_run_controls_in_chromium(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article",
                "fields": [{"name": "title", "selector": "h3"}], "delay": 5, "max_pages": 3}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.on("dialog", lambda dialog: dialog.accept())
        run = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        path = f"/api/runs/{run}"
        try:
            page.goto(server.url + f"/#/run/{run}")
            for label, endpoint in [("Pause", "/pause"), ("Resume", "/resume?confirmed=true"), ("Stop", "/stop")]:
                with page.expect_response(server.url + path + endpoint) as result:
                    page.get_by_role("button", name=label, exact=True).click()
                assert result.value.ok
            assert server.client.get(path).json()["status"] == "stopped"
        finally:
            browser.close()
            server.client.post(path + "/stop")
