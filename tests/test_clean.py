import json
import sqlite3
from contextlib import closing

import pytest
from playwright.sync_api import sync_playwright

from app import clean


@pytest.mark.parametrize("operation,value,expected", [
    ("normalize", "  Ｔｅａ\t  cup ", "Tea cup"),
    ("space", "  a\nb  ", "a b"),
    ("lower", " A ", "a"),
    ("upper", " cat ", "CAT"),
    ("phone", "+442079460018", "+44 20 7946 0018"),
    ("email", "Team@EXAMPLE.ORG", "Team@example.org"),
    ("url", "HTTPS://EXAMPLE.ORG:443/test?q=2#here", "https://example.org/test?q=2"),
    ("currency", "JOD 1234.567", "1,234.567 JOD"),
    ("currency", "$12", "12.00 $"),
    ("number", "-1,020.75", -1020.75),
    ("number", "0", 0),
    ("date", "2024/02/29", "2024-02-29"),
])
def test_conversions(operation, value, expected):
    column = clean.Column(name="out", source="raw", operation=operation)
    assert clean.convert(column, {"raw": value}) == expected


def test_invalid_values_are_counted_and_preserved():
    raw = {"email": "a..b@example.org", "number": "123456789012345678", "date": "2025-02-29",
           "phone": "none", "url": "javascript:void(0)", "currency": "??"}
    recipe = clean.Recipe(columns=[{"name": key, "source": key, "operation": key} for key in raw])
    with closing(sqlite3.connect("")) as work:
        report = clean.prepare(work, iter([raw]), recipe, [])
        result, = clean.results(work, recipe)
    assert report["invalid"] == dict.fromkeys(raw, 1)
    assert all(result[k] == v for k, v in raw.items())


def test_project_filter_deduplicate_and_sort():
    data = [{"name": name, "price": amount, "source_url": f"https://example.org/{index}", "scraped_at": "stamp"}
            for index, (name, amount) in enumerate([("Alpha Shop", "10"), ("Alpha Shop", "10"),
                                                    ("Beta", "2"), ("Other", "1"), ("", "")])]
    recipe = clean.Recipe(columns=[
        {"source": "name", "name": "Type", "operation": "split", "part": 2, "fill": "missing"},
        {"source": "name", "name": "Label", "operation": "merge", "other": "price", "separator": " / "},
        {"source": "price", "name": "Cost", "operation": "number"}],
        filters=[{"name": "Label", "test": "excludes", "value": "OTHER"}],
        skip_empty=True, distinct=True, numeric=True, sort="Cost")
    with closing(sqlite3.connect("")) as work:
        report = clean.prepare(work, data, recipe, [])
        rows = list(clean.results(work, recipe))
    assert report["counts"] == dict(read=5, kept=2, duplicate=1, filtered=1, empty=1)
    assert [r["Cost"] for r in rows] == [2, 10]
    assert rows[0]["Type"] == "missing" and rows[1]["Type"] == "Shop"
    assert rows[1]["source_url"] == data[0]["source_url"]
    assert rows[1]["Label"] == "Alpha Shop / 10"
    assert data[0]["price"] == "10"


def test_copy_and_download_in_browser(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article", "max_pages": 1,
                "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    path = f"/api/runs/{run['id']}"
    original = server.client.get(path + "/items").json()
    for invalid in ([{"name": "source_url", "source": "title"}], [{"name": "x", "source": "missing"}],
                    [{"name": "x", "source": "title"}] * 2):
        assert server.client.post(path + "/clean", json={"columns": invalid}).status_code == 422
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 820})
            page.goto(server.url + f"/#/run/{run['id']}")
            page.get_by_role("tab", name="Clean", exact=True).click()
            page.locator(".clean-rule summary").click()
            page.get_by_label("Output name").fill("Product")
            page.get_by_label("Transformation").select_option("upper")
            page.get_by_label("Search cleaned values").fill("wireless")
            save = page.get_by_role("button", name="Download cleaned data")
            assert save.is_disabled()
            page.get_by_role("button", name="Preview cleaned data").click()
            page.get_by_text("WIRELESS MOUSE", exact=True).wait_for()
            page.get_by_label("Clean file format").select_option("json")
            with page.expect_download() as event:
                save.click()
            row, = json.loads(event.value.path().read_text(encoding="utf8"))
            assert row["Product"] == "WIRELESS MOUSE" and row["scraped_at"] and row["source_url"]
            page.on("dialog", lambda dialog: dialog.accept())
            with page.expect_response(lambda r: "/clean/recipe" in r.url and r.request.method == "PUT") as stored:
                page.get_by_role("button", name="Save recipe").click()
            assert stored.value.ok
            with sqlite3.connect(server.database) as conn:
                token = conn.execute("SELECT value FROM meta WHERE key=?", (f"clean-recipe:{scraper}",)).fetchone()[0]
                assert token and "wireless" not in token and "Product" not in token
            page.get_by_label("Output name").fill("Changed")
            assert save.is_disabled()
            second = server.run_to_end(scraper)
            page.goto(server.url + f"/#/run/{second['id']}")
            page.get_by_role("tab", name="Clean", exact=True).click()
            page.get_by_role("button", name="Load recipe").click()
            page.get_by_text("title → Product · Uppercase", exact=True).wait_for()
            assert save.is_disabled()
            assert page.get_by_label("Clean file format").input_value() == "json"
            page.get_by_role("button", name="Preview cleaned data").click()
            page.get_by_text("WIRELESS MOUSE", exact=True).wait_for()
            with page.expect_response(lambda r: "/clean/recipe" in r.url and r.request.method == "DELETE") as deleted:
                page.get_by_role("button", name="Delete recipe").click()
            assert deleted.value.ok
            assert server.client.get(path + "/clean/recipe").status_code == 404
        finally:
            browser.close()
    assert server.client.get(path + "/items").json() == original
