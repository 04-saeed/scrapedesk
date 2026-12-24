import json

import pytest
from fastapi import HTTPException
from playwright.sync_api import sync_playwright, expect

from app import db, explorer


def test_key_binding_sort_and_stream():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    assert db.mark_running(run)
    field = "quote'$.col"
    for i, value in enumerate(["Z", "a", "a", "%", ""]):
        assert db.add_item(run, {field: value, "index": i})
    view = explorer.View(field=field, match="present", sort=field)
    result = view.page(run, "", [field], 1, 2)
    assert result["total"] == 4
    assert [r["index"] for r in result["rows"]] == [1, 2]
    view.selected = result["ids"]
    assert list(view.stream(run, "", [field])) == result["rows"]
    other = db.create_run(scraper, {}, "manual")
    assert not list(view.stream(other, "", [field]))
    assert explorer.View(field=field, value="%").page(run, "", [field], 0, 10)["total"] == 1
    with pytest.raises(HTTPException):
        explorer.View(sort="unknown").page(run, "", [field], 0, 10)


def test_numeric_sort_compares_the_number_in_a_cell_and_text_sort_is_unchanged():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    assert db.mark_running(run)
    for index, price in enumerate(["1,512.50", "137.50", "$825.00", "n/a", "", "20%", "9"]):
        assert db.add_item(run, {"price": price, "index": index})
    columns = ["price", "index"]

    def prices(**view):
        return [row["price"] for row in explorer.View(sort="price", **view).page(run, "", columns, 0, 20)["rows"]]

    # the default is still the text order, where "1,512.50" comes before "137.50" and "9" after "20%"
    assert prices() == ["", "$825.00", "1,512.50", "137.50", "20%", "9", "n/a"]
    # by value, numbers come first in the chosen direction and what is not a number follows in saved order
    assert prices(numeric=True) == ["9", "20%", "137.50", "$825.00", "1,512.50", "n/a", ""]
    assert prices(numeric=True, direction="desc") == ["1,512.50", "$825.00", "137.50", "20%", "9", "n/a", ""]
    # a paged read and a download see the same order
    view = explorer.View(sort="price", numeric=True)
    assert [r["price"] for r in view.page(run, "", columns, 2, 2)["rows"]] == ["137.50", "$825.00"]
    assert [r["price"] for r in view.stream(run, "", columns)] == prices(numeric=True)
    # a column name that is not an ordinary key is passed as a value, never written into the SQL
    odd = "quote'$.col\"x"
    assert db.add_item(run, {odd: "3"}) and db.add_item(run, {odd: "10"})
    assert [r[odd] for r in explorer.View(sort=odd, numeric=True).page(run, "", [odd], 0, 20)["rows"][:2]] == ["3", "10"]
    with pytest.raises(HTTPException):
        explorer.View(sort="unknown", numeric=True).page(run, "", columns, 0, 10)


def test_completeness_matches_missing_filter_and_selection():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    assert db.mark_running(run)
    for index, value in enumerate([0, False, None, "\t \r\n", "valid"]):
        assert db.add_item(run, {"index": index, "field": value})
    columns = ["field", "absent"]
    report = explorer.View(sort="field").completeness(run, "", columns)
    assert report == {"total": 5, "columns": [
        {"name": "field", "present": 3, "missing": 2},
        {"name": "absent", "present": 0, "missing": 5}]}
    missing = explorer.View(field="field", match="empty").page(run, "", columns, 0, 10)
    assert missing["total"] == 2
    subset = explorer.View(selected=missing["ids"]).completeness(run, "", columns)
    assert subset["total"] == subset["columns"][0]["missing"] == 2
    assert explorer.View().completeness(run, "no-such-value", columns)["total"] == 0


def test_cross_page_selection_and_download(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article", "max_pages": 1,
                "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    rid = run["id"]
    with server.connect() as conn:
        conn.executemany("INSERT INTO items(run_id,data,hash) VALUES (?,?,?)",
                         [(rid, json.dumps({"title": f"fixture-{n:02}"}), str(n)) for n in range(55)])
        conn.execute("UPDATE runs SET items=items+55 WHERE id=?", (rid,))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(10000)
            page.goto(server.url + "/#/help")
            with page.expect_download() as guide:
                page.get_by_text("Download user guide").click()
            assert "Guided setup" in guide.value.path().read_text(encoding="utf8")
            page.get_by_role("link", name="General settings").click()
            page.get_by_label("Rows per page", exact=True).select_option("25")
            page.get_by_label("Default download format", exact=True).select_option("jsonl")
            page.goto(server.url + f"/#/run/{rid}")
            expect(page.get_by_text("Rows 1 to 25 of 61")).to_be_visible()
            expect(page.get_by_label("Download format", exact=True)).to_have_value("jsonl")
            page.get_by_role("link", name="General settings").click()
            page.get_by_label("Rows per page", exact=True).select_option("50")
            page.goto(server.url + f"/#/run/{rid}")
            page.get_by_text("Filter, sort and display", exact=True).click()
            page.get_by_label("Filter column").select_option("title")
            page.get_by_label("Filter value").fill("fixture-")
            page.get_by_label("Sort column").select_option("title")
            page.get_by_label("Sort direction").select_option("desc")
            page.get_by_text("Apply view", exact=True).click()
            expect(page.get_by_text("Rows 1 to 50 of 55")).to_be_visible()
            page.get_by_role("button", name="Check column completeness").click()
            expect(page.get_by_text("Checked 55 matching rows", exact=False)).to_be_visible()
            expect(page.get_by_text("100.0%", exact=True)).to_be_visible()
            page.get_by_label("Show source_url", exact=True).uncheck()
            expect(page.locator(".explorer-table th", has_text="source_url")).to_have_count(0)
            page.get_by_label("Width of title").press("End")
            expect(page.locator(".explorer-table th", has_text="title")).to_have_attribute("width", "600")
            page.locator(".explorer-table input").first.check()
            page.get_by_role("button", name="Next", exact=True).click()
            expect(page.get_by_text("Rows 51 to 55 of 55")).to_be_visible()
            page.locator(".explorer-table input").first.check()
            page.get_by_text("Export matching rows and choose columns", exact=True).click()
            page.get_by_label("Download format").select_option("json")
            with page.expect_download() as event:
                page.get_by_text("Download selected rows (2)", exact=True).click()
            rows = json.loads(event.value.path().read_text(encoding="utf8"))
            assert [r["title"] for r in rows] == ["fixture-54", "fixture-04"]
        finally:
            browser.close()
            server.client.delete(f"/api/scrapers/{scraper}")
