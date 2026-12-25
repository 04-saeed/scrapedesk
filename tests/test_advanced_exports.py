import csv
import json
import sqlite3
from xml.etree import ElementTree

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

from app import compare, db, export
from app.engine.spider import ListingSpider, Outcome
from app.models import ScraperConfig


def test_streamed_spreadsheets_are_text_and_split_at_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "SHEET_ROWS", 3)
    values = [" =1+1", "\n@command", "+SUM(A1)", "-6.75", "＝SUM(A1)"]
    for kind in ("xlsx", "csv"):
        path = tmp_path / ("rows." + kind)
        export.write_file(path, ({"=title": v} for v in values), ["=title"], kind)
        if kind == "csv":
            with path.open(encoding="utf-8-sig", newline="") as source:
                assert list(csv.reader(source)) == [["'=title"]] + [
                    [v if v == "-6.75" else "'" + v] for v in values]
        else:
            book = load_workbook(path)
            assert [sheet.max_row for sheet in book] == [3, 3, 2]
            assert all(sheet["A1"].value == "=title" for sheet in book)
            assert all(c.data_type == "s" for sheet in book for c in sheet["A"])
            assert [c.value for sheet in book for c in sheet["A"][1:]] == values
            book.close()


def test_xml_and_sqlite_unsafe_names_round_trip(tmp_path):
    row = {'a"<&': "مرحبا & <test>", "x); DROP TABLE records;": "ok"}
    path = tmp_path / "rows.xml"
    export.write_file(path, iter([row]), list(row), "xml")
    assert {f.get("name"): f.text for f in ElementTree.parse(path).iter("field")} == row
    path = tmp_path / "rows.sqlite"
    export.write_file(path, iter([row]), list(row), "sqlite")
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert json.loads(connection.execute("SELECT data FROM records").fetchone()[0]) == row
    finally:
        connection.close()


def test_export_omits_credentials_and_private_request_details():
    rules = export.configuration({"start_url": "https://user:secret@demo.example/private?token=secret#secret",
                                  "profile_id": "secret", "api_body": "secret", "api_variables": "secret",
                                  "workflow": [{"value": "secret"}], "api_headers": {"key": "secret"},
                                  "api_params": {"key": "secret"}, "mode": "browser"})
    assert rules == {"start_url": "https://demo.example/", "mode": "browser", "obey_robots": True}


def test_failures_deduplicate_and_follow_parent_deletion():
    db.init()
    settings = {"start_url": "https://shop.example.org", "fields": [{"name": "title"}], "item_selector": "li"}
    scraper = db.create_scraper(settings, None)
    run = db.create_run(scraper, settings, "manual")
    assert db.mark_running(run)
    spider = ListingSpider(source=ScraperConfig(**settings), outcome=Outcome(run_id=run, collect_failures=True))
    for suffix in ("?key=private", "#hidden"):
        spider.record_failure("https://user:pass@shop.example.org/item" + suffix, "HTTP 404")
    assert list(db.failed_urls(run)) == [{"url": "https://shop.example.org/item", "reason": "HTTP 404"}]
    db.delete_scraper(scraper)
    assert list(db.failed_urls(run)) == []


def test_changed_export_exceeds_display_cap_and_matches_duplicate_keys():
    before = [{"id": str(i // 2), "price": i} for i in range(503)]
    after = [{**r, "price": r["price"] + 1} for r in before]
    after[0] = before[0]
    assert list(compare.changed_rows(iter(before), iter(after), "id", ["price"])) == after[1:]


def test_failed_request_export(server):
    settings = {"start_url": server.url + "/demo/blocked", "item_selector": "li", "fields": [{"name": "title"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    failures = server.client.get(f"/api/runs/{run['id']}/failures?format=json").json()
    assert failures and failures[0]["url"] == settings["start_url"]


def test_filtered_download_in_chromium(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article", "max_pages": 1,
                "fields": [{"name": "title", "selector": "h3"}, {"name": "price", "selector": "p.price"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    path = f"/api/runs/{run['id']}"
    assert server.client.get(path + "/export?column=unknown").status_code == 422
    assert server.client.get(path + "/export?column=price&column=price").status_code == 422
    assert server.client.get(path + "/configuration").json()["item_selector"] == "article"
    assert server.client.get(path + "/export?format=json&q=no-such-title").json() == []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{run['id']}")
            with page.expect_response(lambda r: "/items?q=Wireless" in r.url):
                page.get_by_label("Search these rows").fill("Wireless")
            page.get_by_text("Rows 1 to 1 of 1", exact=True).wait_for()
            page.get_by_text("Export matching rows and choose columns", exact=True).click()
            page.get_by_label("Download format").select_option("jsonl")
            for name in ("price", "source_url", "scraped_at"):
                page.get_by_role("checkbox", name=name, exact=True).uncheck()
            with page.expect_download() as event:
                page.get_by_role("link", name="Download matching rows").click()
            assert event.value.suggested_filename.endswith(".jsonl")
            assert json.loads(event.value.path().read_text(encoding="utf8")) == {"title": "Wireless Mouse"}
            page.get_by_text("Send to an external service", exact=True).click()
            page.get_by_label("HTTPS destination").fill("https://127.0.0.1/blocked")
            page.get_by_label("Bearer token").fill("dummy-token")
            page.on("dialog", lambda dialog: dialog.accept())
            with page.expect_response(lambda r: r.url.endswith("/deliver")) as result:
                page.get_by_text("Review and send", exact=True).click()
            assert result.value.status == 422
            assert "dummy-token" not in result.value.text()
            payload = result.value.request.post_data_json
            assert payload["q"] == "Wireless" and payload["columns"] == ["title"]
            assert payload["expected_rows"] == 1 and page.get_by_label("Bearer token").input_value() == ""
        finally:
            browser.close()
