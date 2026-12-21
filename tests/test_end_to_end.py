"""Whole-system tests against the built-in demo site. They need Chromium installed."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest
from conftest import ROOT, FakeServices

from app.jobs import FetchError, fetch_page
from app.models import PageSource

FIELDS = [
    {"name": "title", "selector": "h3"},
    {"name": "link", "selector": "h3 > a", "type": "link"},
    {"name": "price", "selector": "p.price"},
]


def create(server, path, **extra):
    settings = {"name": path, "start_url": server.url + path, "item_selector": "article.product-card",
                "fields": FIELDS, "delay": 0.1, **extra}
    response = server.client.post("/api/scrapers", json=settings)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_fast_mode_follows_pages_and_reports_changes(server):
    scraper = create(server, "/demo/shop")
    first = server.run_to_end(scraper)
    assert (first["status"], first["pages"], first["items"]) == ("completed", 3, 18), first

    original = server.products.read_text(encoding="utf-8")
    try:
        items = json.loads(original)
        items[0]["price"] = "9.99 JOD"
        items.pop(1)
        server.products.write_text(json.dumps(items), encoding="utf-8")
        second = server.run_to_end(scraper)
    finally:
        server.products.write_text(original, encoding="utf-8")

    changes = server.client.get(f"/api/runs/{second['id']}/changes").json()
    assert changes["counts"] == {"added": 0, "removed": 1, "changed": 1}, changes
    assert changes["changed"][0]["changes"]["price"] == {"old": "12.50 JOD", "new": "9.99 JOD"}

    found = server.client.get(f"/api/runs/{first['id']}/items", params={"q": "headphones"}).json()
    assert found["total"] == 1
    for kind in ("csv", "xlsx", "json"):
        download = server.client.get(f"/api/runs/{first['id']}/export", params={"format": kind})
        assert download.status_code == 200 and len(download.content) > 500


DIRECTORY_FIELDS = [{"name": "name", "selector": "h3"}, {"name": "category", "selector": "span.category"}]
DIRECTORY_DETAIL_FIELDS = [
    {"name": "phone", "selector": "dl.facts dd:nth-of-type(1)", "type": "phone"},
    {"name": "email", "selector": "dl.facts dd:nth-of-type(2)", "type": "email"},
    {"name": "address", "selector": "dl.facts dd:nth-of-type(3)"},
    {"name": "website", "selector": "dl.facts dd:nth-of-type(4) a", "type": "link"},
]


def test_deep_scraping_follows_detail_pages_and_merges_fields(server):
    scraper = create(server, "/demo/directory", item_selector="article.listing", fields=DIRECTORY_FIELDS,
                     detail_link_selector="h3 a", detail_fields=DIRECTORY_DETAIL_FIELDS, detail_depth=1)
    run = server.run_to_end(scraper)
    assert (run["status"], run["pages"], run["items"]) == ("completed", 2, 8), run

    items = server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 20}).json()
    assert items["columns"] == ["name", "category", "phone", "email", "address", "website", "source_url", "scraped_at"]
    cedar = next(r for r in items["rows"] if r["name"] == "Cedar Labs Consulting")
    assert cedar["category"] == "Software"  # from the listing page
    assert cedar["phone"] == "+962 7 9012 3456"  # the rest from its detail page
    assert cedar["email"] == "contact@cedarlabs.test"
    assert cedar["address"] == "12 Rainbow St, Amman"
    assert cedar["website"] == "https://cedarlabs.test"
    assert cedar["source_url"].endswith("/demo/directory/1")
    assert cedar["scraped_at"]

    preview = server.client.post("/api/preview", json={
        "start_url": server.url + "/demo/directory", "item_selector": "article.listing", "fields": DIRECTORY_FIELDS,
        "detail_link_selector": "h3 a", "detail_fields": DIRECTORY_DETAIL_FIELDS, "detail_depth": 1}).json()
    assert preview["count"] == 4  # first page only, like any other preview
    assert preview["rows"][0]["phone"] == "+962 7 9012 3456"  # merged live, within the preview's detail-page limit


API_FIELDS = [{"name": "name", "path": "name"}, {"name": "city", "path": "city"}, {"name": "phone", "path": "phone"}]


def create_api(server, path, **extra):
    settings = {"name": path, "start_url": server.url + path, "mode": "api", "api_item_path": "results",
                "api_fields": API_FIELDS, "delay": 0.1, **extra}
    response = server.client.post("/api/scrapers", json=settings)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_api_mode_requires_authentication_and_paginates_with_a_page_param(server):
    unauthorized = server.run_to_end(create_api(server, "/demo/api/businesses"))
    assert unauthorized["status"] == "blocked", unauthorized  # a 401 is treated the same as any other access refusal

    scraper = create_api(server, "/demo/api/businesses", api_headers={"X-Demo-Key": "demo-secret-key"},
                         api_pagination="page_param", api_page_param="page_number", max_pages=3)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 8), run
    items = server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 20}).json()
    assert items["columns"] == ["name", "city", "phone", "source_url", "scraped_at"]
    cedar = next(r for r in items["rows"] if r["name"] == "Cedar Labs Consulting")
    assert cedar["phone"] == "+962 7 9012 3456"


def test_api_mode_paginates_with_a_cursor(server):
    scraper = create_api(server, "/demo/api/businesses-cursor", api_params={"api_key": "demo-secret-key"},
                         api_pagination="cursor_path", api_page_param="cursor", api_cursor_path="next_cursor",
                         max_pages=5)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 8), run


def test_api_mode_extracts_json_ld_from_an_html_page(server):
    scraper = create_api(server, "/demo/directory/1", api_source="json_ld", api_item_path="",
                         api_fields=[{"name": "name", "path": "name"}, {"name": "phone", "path": "telephone"}])
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 1), run
    items = server.client.get(f"/api/runs/{run['id']}/items").json()
    assert items["rows"][0]["name"] == "Cedar Labs Consulting"
    assert items["rows"][0]["phone"] == "+962 7 9012 3456"


def test_api_mode_detect_and_preview(server):
    detected = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/api/businesses", "mode": "api",
        "api_headers": {"X-Demo-Key": "demo-secret-key"}}).json()
    assert detected["suggestions"][0]["item_path"] == "results"
    names = {f["name"] for f in detected["suggestions"][0]["fields"]}
    assert "name" in names and "phone" in names

    preview = server.client.post("/api/preview", json={
        "start_url": server.url + "/demo/api/businesses", "mode": "api", "api_item_path": "results",
        "api_fields": API_FIELDS, "api_headers": {"X-Demo-Key": "demo-secret-key"}}).json()
    assert preview["count"] == 3  # one page only, like any other preview
    assert preview["rows"][0]["name"] == "Cedar Labs Consulting"


def test_api_mode_secrets_are_hidden_from_the_log(server):
    scraper = create_api(server, "/demo/api/businesses", api_headers={"X-Demo-Key": "demo-secret-key"})
    run = server.run_to_end(scraper)
    log = server.client.get(f"/api/runs/{run['id']}/log").json()["log"]
    assert "demo-secret-key" not in log


def test_browser_mode_clicks_load_more(server):
    scraper = create(server, "/demo/shop-js", mode="browser", load_more_selector="#more")
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 18), run


def test_browser_mode_scrolls_an_infinite_list(server):
    scraper = create(server, "/demo/shop-scroll", mode="browser", scroll_times=3, max_pages=1)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 18), run


def test_smart_mode_detects_a_load_more_button(server):
    result = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/shop-js", "mode": "auto"}).json()
    assert result["engine"]["mode"] == "browser"
    assert result["load_more_selector"] == "button#more"


def test_smart_mode_detects_infinite_scroll(server):
    result = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/shop-scroll", "mode": "auto"}).json()
    assert result["engine"]["mode"] == "browser"
    assert result["engine"]["scroll_times"] > 0
    assert "scroll" in result["engine"]["reason"].lower()
    assert result["suggestions"][0]["count"] > 6  # more than just the first unscrolled batch


def test_page_limit_is_respected(server):
    run = server.run_to_end(create(server, "/demo/shop", max_pages=2))
    assert (run["pages"], run["items"]) == (2, 12)


def test_robots_txt_is_obeyed(server):
    run = server.run_to_end(create(server, "/demo/private"))
    assert run["status"] == "failed" and "robots.txt" in run["message"]


def test_refusals_are_reported_as_blocked(server):
    run = server.run_to_end(create(server, "/demo/blocked"))
    assert run["status"] == "blocked", run


def test_wrong_selector_explains_the_problem(server):
    run = server.run_to_end(create(server, "/demo/shop", item_selector="div.nothing"))
    assert run["status"] == "failed" and "selectors" in run["message"]


def test_stopping_a_run(server):
    scraper = create(server, "/demo/shop", delay=20)
    run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    assert server.client.post(f"/api/runs/{run_id}/stop").json()["status"] == "stopped"


def test_scheduled_scrapers_run_by_themselves(server):
    scraper = create(server, "/demo/shop", schedule_minutes=60, max_pages=1)
    with sqlite3.connect(server.database) as database:  # pretend the hour has passed
        database.execute("UPDATE scrapers SET next_run_at = '2000-01-01' WHERE id = ?", (scraper,))
    for _ in range(100):
        runs = server.client.get("/api/runs", params={"scraper_id": scraper}).json()
        if runs and runs[0]["status"] == "completed":
            break
        time.sleep(0.3)
    assert (runs[0]["source"], runs[0]["items"], len(runs)) == ("schedule", 6, 1), runs
    next_run = server.client.get(f"/api/scrapers/{scraper}").json()["next_run_at"]
    assert next_run > runs[0]["created_at"]


def test_deleting_a_scraper_removes_its_runs(server):
    scraper = create(server, "/demo/shop", delay=20)
    run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    assert server.client.delete(f"/api/scrapers/{scraper}").status_code == 204
    assert server.client.get(f"/api/runs/{run_id}").status_code == 404


def test_deleting_a_scraper_with_an_active_run_removes_its_log_file(server):
    scraper = create(server, "/demo/shop", delay=20)
    run_id = server.client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
    for _ in range(50):  # wait for the worker to actually start, so its log file exists
        if server.client.get(f"/api/runs/{run_id}").json()["status"] == "running":
            break
        time.sleep(0.2)
    log_path = server.database.parent / "logs" / f"run_{run_id}.log"
    assert server.client.delete(f"/api/scrapers/{scraper}").status_code == 204
    assert not log_path.exists(), "the log file of a run stopped by deletion should not be left behind"


def test_deleting_a_scraper_also_removes_the_logs_of_its_finished_runs(server):
    scraper = create(server, "/demo/shop", max_pages=1)
    runs = [server.run_to_end(scraper), server.run_to_end(scraper)]
    logs = [server.database.parent / "logs" / f"run_{run['id']}.log" for run in runs]
    assert all(path.exists() for path in logs)
    assert server.client.delete(f"/api/scrapers/{scraper}").status_code == 204
    assert not any(path.exists() for path in logs), "finished runs must not leave their logs behind either"
    assert [server.client.get(f"/api/runs/{run['id']}").status_code for run in runs] == [404, 404]


def test_a_queued_run_of_a_deleted_scraper_never_starts(server):
    busy = [create(server, "/demo/shop", delay=20) for _ in range(2)]  # both worker places are taken
    for scraper in busy:
        server.client.post(f"/api/scrapers/{scraper}/run")
    waiting = create(server, "/demo/shop", delay=0.1, max_pages=1)
    run_id = server.client.post(f"/api/scrapers/{waiting}/run").json()["run_id"]
    time.sleep(1.5)  # several dispatcher ticks
    assert server.client.get(f"/api/runs/{run_id}").json()["status"] == "queued"
    assert server.client.delete(f"/api/scrapers/{waiting}").status_code == 204
    for scraper in busy:  # free the places: the deleted scraper's run must not take one
        assert server.client.delete(f"/api/scrapers/{scraper}").status_code == 204
    time.sleep(1.5)
    assert server.client.get(f"/api/runs/{run_id}").status_code == 404
    assert not (server.database.parent / "logs" / f"run_{run_id}.log").exists()


def test_overlapping_schedule_does_not_drift_or_skip(server):
    scraper = create(server, "/demo/shop", schedule_minutes=60, max_pages=1)
    with sqlite3.connect(server.database) as database:
        config_json = database.execute("SELECT config FROM scrapers WHERE id = ?", (scraper,)).fetchone()[0]
        database.execute(
            "INSERT INTO runs (scraper_id, config, source, status, created_at, started_at) "
            "VALUES (?, ?, 'manual', 'running', '2000-01-01T00:00:00', '2000-01-01T00:00:00')",
            (scraper, config_json))
        database.execute("UPDATE scrapers SET next_run_at = '2000-01-01T00:00:00' WHERE id = ?", (scraper,))

    time.sleep(1.5)  # a few dispatcher ticks while the fake run looks active
    with sqlite3.connect(server.database) as database:
        count = database.execute("SELECT COUNT(*) FROM runs WHERE scraper_id = ?", (scraper,)).fetchone()[0]
        next_run_at = database.execute("SELECT next_run_at FROM scrapers WHERE id = ?", (scraper,)).fetchone()[0]
    assert count == 1, "no second run should be queued while one is still active"
    assert next_run_at == "2000-01-01T00:00:00", "the schedule must not advance while the run is still active"

    with sqlite3.connect(server.database) as database:
        database.execute("UPDATE runs SET status = 'completed' WHERE scraper_id = ? AND status = 'running'", (scraper,))
    runs = []
    for _ in range(100):
        runs = server.client.get("/api/runs", params={"scraper_id": scraper}).json()
        if len(runs) > 1 and runs[0]["status"] == "completed":
            break
        time.sleep(0.3)
    assert len(runs) == 2, runs
    next_run_at = server.client.get(f"/api/scrapers/{scraper}").json()["next_run_at"]
    assert next_run_at > "2000-01-01T00:00:00"


def test_arabic_text_survives_the_round_trip(server):
    original = server.products.read_text(encoding="utf-8")
    try:
        items = json.loads(original)
        items[0]["name"] = "فأرة لاسلكية"
        server.products.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        run = server.run_to_end(create(server, "/demo/shop", max_pages=1))
    finally:
        server.products.write_text(original, encoding="utf-8")
    found = server.client.get(f"/api/runs/{run['id']}/items", params={"q": "لاسلكية"}).json()
    assert found["total"] == 1
    csv_file = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"}).content
    assert "فأرة لاسلكية" in csv_file.decode("utf-8-sig")


@pytest.mark.parametrize(("address", "message"), [
    ("http://no-such-site.invalid/", "Couldn't find that address"),
    ("http://127.0.0.1:1/", "Couldn't load the page"),
])
def test_unreachable_addresses_explain_why(server, address, message):
    run = server.run_to_end(create(server, "/", start_url=address))
    assert run["status"] == "failed" and message in run["message"], run


def test_preview_and_detection(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article.product-card", "fields": FIELDS}
    assert server.client.post("/api/preview", json=settings).json()["count"] == 6
    suggestions = server.client.post("/api/detect", json={"start_url": server.url + "/demo/jobs"}).json()
    assert suggestions["suggestions"][0]["count"] == 8


def test_smart_mode_stays_on_fast_for_a_plain_page(server):
    result = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/shop", "mode": "auto"}).json()
    assert result["suggestions"][0]["count"] == 6
    assert result["engine"]["mode"] == "http"
    assert "fast" in result["engine"]["reason"].lower() or "no browser needed" in result["engine"]["reason"].lower()


def test_smart_mode_escalates_to_browser_for_a_javascript_page(server):
    result = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/shop-js", "mode": "auto"}).json()
    assert result["engine"]["mode"] == "browser"
    assert "javascript" in result["engine"]["reason"].lower()
    assert result["suggestions"], "Browser mode should have found the JS-rendered product cards"
    assert result["suggestions"][0]["count"] == 6


def test_smart_mode_reports_a_block_without_switching_engines(server):
    response = server.client.post("/api/detect", json={"start_url": server.url + "/demo/blocked", "mode": "auto"})
    assert response.status_code == 422
    assert "CAPTCHA" in response.json()["detail"]


def test_smart_mode_still_respects_robots_txt(server):
    response = server.client.post("/api/detect", json={"start_url": server.url + "/demo/private", "mode": "auto"})
    assert response.status_code == 422
    assert "robots.txt" in response.json()["detail"]


def test_other_websites_cannot_change_data(server):
    plain = httpx.post(f"{server.url}/api/scrapers", json={}, trust_env=False)
    assert plain.status_code == 403
    rebinding = httpx.get(f"{server.url}/api/stats", headers={"Host": "evil.test"}, trust_env=False)
    assert rebinding.status_code == 400


@pytest.mark.parametrize("mode", ["http", "browser"])
def test_requests_go_through_the_proxy(server, mode):
    FakeServices.proxied.clear()
    scraper = create(server, "/", start_url="http://shop.example.test/list", mode=mode, use_proxy=True,
                     item_selector="li", fields=[{"name": "title"}])
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 3), run
    assert "http://shop.example.test/list" in FakeServices.proxied
    assert "http://shop.example.test/robots.txt" in FakeServices.proxied
    assert run["proxy_usage"]["bytes"] > 0
    assert run["proxy_usage"]["estimated_usd"] is None
    assert "secret-pass" not in server.client.get(f"/api/runs/{run['id']}/log").json()["log"]


def test_https_sites_work_through_the_proxy(server):
    FakeServices.proxied.clear()
    scraper = create(server, "/", start_url="https://shop.example.test/list", use_proxy=True,
                     item_selector="li", fields=[{"name": "title"}])
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 3), run
    assert "CONNECT shop.example.test:443" in FakeServices.proxied


@pytest.mark.parametrize("scheme", ["http", "https"])
@pytest.mark.parametrize("mode", ["http", "browser"])
def test_a_wrong_proxy_password_is_explained(fake_services, monkeypatch, mode, scheme):
    monkeypatch.setenv("PROXY_URL", f"http://user1:not-the-password@127.0.0.1:{fake_services}")
    source = PageSource(start_url=f"{scheme}://shop.example.test/list", mode=mode, use_proxy=True)
    with pytest.raises(FetchError, match="proxy"):
        fetch_page(source)


def test_ai_suggestion_is_tested_on_the_page(server):
    body = {"start_url": server.url + "/demo/shop", "wanted": "product names and prices"}
    suggestion = server.client.post("/api/ai-suggest", json=body).json()["suggestions"][0]
    assert suggestion["count"] == 6
    assert suggestion["rows"][0] == {"title": "Wireless Mouse", "price": "12.50 JOD"}


def test_an_ai_refusal_says_what_to_check(server):
    body = {"start_url": server.url + "/demo/shop", "wanted": "please-refuse"}
    response = server.client.post("/api/ai-suggest", json=body)
    detail = response.json()["detail"]
    assert response.status_code == 502
    assert "401" in detail and "AI_API_KEY" in detail and "API key not valid" in detail


def start_environment(port, data) -> dict:
    return {**os.environ, "PORT": str(port), "DATA_DIR": str(data), "OPEN_BROWSER": "0"}


def test_a_second_start_reuses_the_open_app(server):
    environment = start_environment(server.url.rsplit(":", 1)[1], server.database.parent)
    second = subprocess.run([sys.executable, "run.py"], cwd=ROOT, env=environment,
                            capture_output=True, text=True, timeout=30)
    assert second.returncode == 0 and "already running" in second.stdout, second.stderr


def test_a_busy_port_is_skipped(tmp_path):
    with socket.socket() as other_program:
        other_program.bind(("127.0.0.1", 0))
        other_program.listen()
        environment = start_environment(other_program.getsockname()[1], tmp_path)
        app = subprocess.Popen([sys.executable, "-u", "run.py"], cwd=ROOT, env=environment,
                               stdout=subprocess.PIPE, text=True)
        try:
            assert "used by another program" in app.stdout.readline()
            assert "running at" in app.stdout.readline()
        finally:
            app.kill()
            app.wait()
