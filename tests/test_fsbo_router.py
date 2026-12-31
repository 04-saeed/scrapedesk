import time
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import fsbo_router as fsbo


def test_import(monkeypatch, tmp_path):
    monkeypatch.setattr(fsbo.config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fsbo, "_status", fsbo._initial())
    monkeypatch.setenv("APIFY_TOKEN", "secret-example")
    monkeypatch.setenv("APIFY_DATASET_ID", "example")
    app = FastAPI()
    app.include_router(fsbo.router)
    client = TestClient(app)
    body = dict(location="Austin, TX", max_results=50)
    assert client.post("/api/fsbo/pull", json=dict(body, max_results=0)).status_code == 422

    def fetch(url, **kwargs):
        assert "secret" not in url and kwargs["max_redirects"] == 0
        return SimpleNamespace(status=200, body=b"""[
            {"address":"1 A Street, Austin TX","phone":"private"},
            {"street":"1 A St","city":"Austin","state":"TX"},
            {"address":"2 B St, Dallas TX"}]""")

    def run():
        assert client.post("/api/fsbo/pull", json=body).status_code == 202
        for _ in range(100):
            result = client.get("/api/fsbo/status").json()
            if result["state"] != "running":
                return result
            time.sleep(.02)
        raise AssertionError("Worker timed out")

    monkeypatch.setattr(fsbo.netguard, "guarded_get", fetch)
    data = run()
    assert data["row_count"] == 3 and data["dedup_count"] == 1
    csv = client.get(data["csv_url"]).text
    assert "1 A Street" in csv and "private" not in csv

    def fail(*args, **kwargs):
        raise RuntimeError("secret-example")

    monkeypatch.setattr(fsbo.netguard, "guarded_get", fail)
    failed = run()
    assert failed["state"] == "failed" and "secret" not in str(failed)
    assert client.get(data["csv_url"]).text == csv


def test_card(server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(6500)
            page.route("**/api/fsbo/pull", lambda route: route.fulfill(json={
                "state": "succeeded", "row_count": 5, "dedup_count": 2, "csv_url": "/api/fsbo/csv/example"}))
            page.goto(server.url + "/#/property")
            page.get_by_text("FSBO Pull / Apify dataset").click()
            form = page.locator("form").filter(has_text="Pull FSBO")
            form.locator("input").first.fill("Austin, TX")
            with page.expect_request("**/api/fsbo/pull") as request:
                form.get_by_text("Pull FSBO").click()
            assert request.value.post_data_json == {"location": "Austin, TX", "max_results": 50}
            form.get_by_text("Download cleaned CSV").wait_for()
        finally:
            browser.close()


def test_prepared_file(monkeypatch, tmp_path):
    monkeypatch.setattr(fsbo.config, "ROOT", tmp_path)
    app = FastAPI()
    app.include_router(fsbo.router)
    client = TestClient(app)
    assert client.get("/api/fsbo/prepared").status_code == 404
    original = b'norm_address,extra,isFsbo\r\n"1 main\nst",value,true\r\n'
    (tmp_path / "fsbo_ready_for_filter.csv").write_bytes(original)
    info = client.get("/api/fsbo/status").json()["prepared"]
    assert (info["row_count"], info["column_count"]) == (1, 3)
    assert client.get(info["csv_url"]).content == original
