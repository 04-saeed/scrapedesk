"""Historical comparisons use synthetic completed snapshots on the test server."""

import json
import sqlite3

from playwright.sync_api import sync_playwright

from app import compare


def test_streamed_comparison_groups_and_duplicate_keys():
    before = [{"key": "same", "price": str(i)} for i in range(403)]
    after = [{"key": "same", "price": str(i + 1)} for i in range(403)]
    before.extend({"key": "old" + str(i)} for i in range(202))
    after.extend({"key": "new" + str(i)} for i in range(201))
    result = compare.page(iter(before), iter(after), "key", ["price"], 200)
    assert result["counts"] == {"changed": 403, "added": 201, "removed": 202}
    assert result["added"] == after[-1:]
    assert result["removed"] == before[-2:]
    assert [entry["row"] for entry in result["changed"]] == after[200:400]
    assert result["changed"][0]["changes"]["price"] == {"old": "200", "new": "201"}


def test_api_history_paging(server):
    settings = {"start_url": server.url + "/demo/api/businesses", "mode": "api",
                "api_fields": [{"name": name, "path": name} for name in ("sku", "price")],
                "fields": [{"name": "unused"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()
    stamp = scraper["created_at"]
    with sqlite3.connect(server.database) as conn:
        for price in ("first", "second"):
            run = conn.execute("INSERT INTO runs(scraper_id,config,source,status,created_at,finished_at,items) "
                               "VALUES (?,?,'manual','completed',?,?,201)",
                               (scraper["id"], json.dumps(scraper["config"]), stamp, stamp)).lastrowid
            conn.executemany("INSERT INTO items(run_id,data,hash) VALUES (?,?,?)",
                             [(run, json.dumps({"sku": f"sku-{i:03}", "price": price}), str(i)) for i in range(201)])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{run}")
            page.get_by_role("tab", name="Changes").click()
            page.get_by_text("Next changes", exact=True).click()
            page.get_by_text("sku-200", exact=True).wait_for()
            assert page.locator("del").all_text_contents() == ["first"]
            page.get_by_text("Previous changes", exact=True).click()
            page.get_by_text("sku-000", exact=True).wait_for()
            assert page.locator("del").count() == 200
        finally:
            browser.close()
            server.client.delete(f"/api/scrapers/{scraper['id']}")


def test_selected_price_and_earlier_baseline(server):
    settings = {"start_url": server.url + "/demo/shop", "item_selector": "article",
                "fields": [{"name": name} for name in ("sku", "title", "price")], "key_field": "sku"}
    saved, other = [server.client.post("/api/scrapers", json=settings).json() for _ in range(2)]
    with sqlite3.connect(server.database) as connection:
        def snapshot(scraper, title, price, status="completed"):
            stamp = scraper["created_at"]
            job = connection.execute(
                "INSERT INTO runs(scraper_id, config, source, status, created_at, finished_at, items) "
                "VALUES (?, ?, 'manual', ?, ?, ?, 1)",
                (scraper["id"], json.dumps(scraper["config"]), status, stamp, stamp)).lastrowid
            connection.execute("INSERT INTO items(run_id,data,hash) VALUES (?, ?, 'unique')",
                               (job, json.dumps({"sku": "1", "title": title, "price": price})))
            return job

        first = snapshot(saved, "Small", "12.50 JOD")
        foreign = snapshot(other, "Unrelated", "9 JOD")
        failed = snapshot(saved, "Failed", "1 JOD", "failed")
        second = snapshot(saved, "Medium", "10 JOD")
        last = snapshot(saved, "Large", "10 JOD")

    path = f"/api/runs/{last}/changes"
    default = server.client.get(path).json()
    assert [r["id"] for r in default["history"]] == [second, first]
    assert default["previous_run"] == second
    assert server.client.get(path, params={"field": "price"}).json()["counts"]["changed"] == 0
    for invalid in (foreign, failed, last, last + 1):
        assert server.client.get(path, params={"baseline": invalid}).status_code == 422
    assert server.client.get(path, params={"field": "unknown"}).status_code == 422
    diff = server.client.get(path, params={"baseline": first, "field": "price"}).json()
    assert diff["changed"][0]["changes"] == {"price": {"old": "12.50 JOD", "new": "10 JOD"}}
    assert server.client.get(path + "/export?format=json&field=price").json() == []
    changed = server.client.get(path + "/export", params={"format": "json", "baseline": first, "field": "price"})
    assert [r["title"] for r in changed.json()] == ["Large"]
    assert server.client.get(path + "/export", params={"baseline": foreign}).status_code == 422

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{last}")
            page.get_by_role("tab", name="Changes").click()
            page.get_by_label("Earlier run").select_option(str(first))
            page.get_by_text("12.50 JOD", exact=True).wait_for()
            page.get_by_role("checkbox", name="price").check()
            page.get_by_role("button", name="Compare fields").click()
            page.get_by_text("Small", exact=True).wait_for(state="detached")
            assert page.locator("del").all_text_contents() == ["12.50 JOD"]
        finally:
            browser.close()
