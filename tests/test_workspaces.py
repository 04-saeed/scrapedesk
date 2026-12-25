"""All workspace data is synthetic and confined to the temporary integration server."""

import csv
import json

import pytest
from playwright.sync_api import sync_playwright

def snapshot(server, rows):
    settings = {"start_url": server.url + "/demo/directory", "item_selector": "article",
                "fields": [{"name": k} for k in rows[0]]}
    saved = server.client.post("/api/scrapers", json=settings).json()
    with server.connect() as connection:
        stamp = saved["created_at"]
        job = connection.execute(
            "INSERT INTO runs(scraper_id, config, source, status, created_at, finished_at, items) "
            "VALUES (?, ?, 'manual', 'completed', ?, ?, ?)",
            (saved["id"], json.dumps(saved["config"]), stamp, stamp, len(rows))).lastrowid
        for i, item in enumerate(rows):
            data = {**item, "source_url": server.url + "/demo/directory", "scraped_at": stamp}
            connection.execute("INSERT INTO items(run_id,data,hash) VALUES (?,?,?)", (job, json.dumps(data), str(i)))
    return job


def test_source_and_preview_pages(server):
    old = snapshot(server, [{"name": f"Studio {i}"} for i in range(28)])
    new = snapshot(server, [{"name": "Recent"}])
    path = "/api/workspaces/business?limit=1"
    first = server.client.get(path).json()
    assert first["more"] and first["sources"][0]["id"] == new
    assert server.client.get(path + f"&before={new}").json()["sources"][0]["id"] == old
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/business")
            page.get_by_label("Source run").select_option(str(old))
            page.get_by_text("Add source", exact=True).click()
            page.get_by_role("checkbox", name="I have permission").check()
            page.get_by_text("Preview records", exact=True).click()
            page.get_by_text("Next records", exact=True).click()
            page.get_by_text("Records 26 to 28 of 28").wait_for()
            page.get_by_text("Studio 27", exact=True).wait_for()
            page.get_by_text("Previous records", exact=True).click()
            page.get_by_text("Records 1 to 25 of 28").wait_for()
        finally:
            browser.close()


def test_business_scores_and_merge(server):
    base = dict(name="Example Lab", address="Block A", email="info@lab.example", city="Amman",
                phone="+44 20 7946 0018", website="https://lab.example")
    one = snapshot(server, [base, {**base, "name": "No email", "email": ""},
                            {**base, "name": "Excluded", "email": "remove@lab.example"}])
    two = snapshot(server, [{**base, "name": "EXAMPLE  LAB"}, {**base, "city": "Elsewhere"}])
    mapping = {("business_name" if k == "name" else k): k for k in base}
    body = {"sources": [{"run_id": job, "mapping": mapping} for job in [one, two]],
            "filters": [{"name": "city", "test": "equals", "value": "amman"},
                        {"name": "email", "test": "present"}], "suppression": "REMOVE@lab.example\n"}
    path = "/api/workspaces/business"
    assert server.client.post(path, json=body).status_code == 422
    body["authorized"] = True
    preview = server.client.post(path, json=body).json()
    assert preview["counts"] == dict(read=5, duplicate=1, kept=1, filtered=2, suppressed=1, empty=0)
    row, = preview["rows"]
    assert row["contact_completeness"] == row["data_quality"] == 100
    assert row["run_id"] == one and row["source_url"] and row["scraped_at"]
    assert row["social_links"] == ""
    assert server.client.post(path + "?format=json", json=body).json() == [row]
    for exclusion in ["+442079460018", "www.lab.example", "https://lab.example/about"]:
        body["suppression"] = exclusion
        assert server.client.post(path, json=body).json()["counts"]["suppressed"] == 5
    body["sources"].append(body["sources"][0])
    assert server.client.post(path, json=body).status_code == 422


def test_property_scope_and_attribution(server):
    parcel = dict(parcel="A-1", county="North", state="XY", property_type="Office", owner_email="hidden@example.org")
    one = snapshot(server, [parcel])
    two = snapshot(server, [parcel, {**parcel, "county": "South"}])
    mapping = {"parcel_id": "parcel", "county": "county", "state": "state", "property_type": "property_type"}
    body = {"authorized": True, "sources": [{"run_id": job, "mapping": mapping} for job in [one, two]]}
    path = "/api/workspaces/property"
    preview = server.client.post(path, json=body).json()
    assert [r["run_id"] for r in preview["rows"]] == [one, two]
    assert preview["counts"]["duplicate"] == 1
    assert "hidden@example.org" not in json.dumps(preview)
    body["filters"] = [{"name": "county", "test": "equals", "value": "South"}]
    assert server.client.post(path, json=body).json()["counts"]["kept"] == 1
    mapping["address"] = "owner_email"
    assert server.client.post(path, json=body).status_code == 422


@pytest.mark.parametrize("kind", ["business", "property"])
def test_workspace_browser(server, kind):
    job = snapshot(server, [{"name": "Example A", "city": "West", "address": "Block A"},
                            {"name": "Example B", "city": "East", "address": "Block B"}])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/" + kind)
            page.get_by_label("Source run").select_option(str(job))
            page.get_by_role("button", name="Add source").click()
            if kind == "business":
                page.get_by_text("Suppression list", exact=True).click()
                page.get_by_label("Import UTF-8 text list").set_input_files(
                    {"name": "excluded.txt", "mimeType": "text/plain", "buffer": b"Example B"})
                page.wait_for_function("document.querySelector('textarea').value === 'Example B'")
            else:
                page.get_by_label("City filter").fill("West")
            page.get_by_role("checkbox", name="I have permission").check()
            page.get_by_role("button", name="Preview records").click()
            page.get_by_text("1 of 2 records kept", exact=True).wait_for()
            with page.expect_download() as result:
                page.get_by_role("button", name="Export records").click()
            with result.value.path().open(encoding="utf-8-sig", newline="") as stream:
                row, = csv.DictReader(stream)
            assert row["address"] == "Block A" and row["run_id"] == str(job)
            if kind == "business":
                assert row["business_name"] == "Example A"
            else:
                assert "business_name" not in row and "email" not in row
        finally:
            browser.close()


def test_business_records_download_under_hubspot_column_names_from_the_screen(server, tmp_path):
    from openpyxl import load_workbook

    from app import workspace

    job = snapshot(server, [{"name": "Example A", "city": "West", "address": "Block A"},
                            {"name": "Example B", "city": "East", "address": "Block B"}])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/business")
            page.get_by_label("Source run").select_option(str(job))
            page.get_by_role("button", name="Add source").click()
            page.get_by_role("checkbox", name="I have permission").check()
            page.get_by_role("button", name="Preview records").click()
            page.get_by_text("2 of 2 records kept", exact=True).wait_for()
            assert page.get_by_label("Export format").input_value() == "csv"  # the default has not changed
            page.get_by_label("Column names").select_option("hubspot")
            assert page.get_by_label("Export format").input_value() == "xlsx"
            disabled = page.eval_on_selector_all("select option:disabled", "options => options.map(o => o.value)")
            assert disabled == ["json", "jsonl", "xml", "sqlite"], "a CRM can import only a spreadsheet or CSV file"
            assert "Industry and category are left out" in page.locator("p[role=status]").inner_text()
            with page.expect_request(lambda r: "crm=hubspot" in r.url and "format=xlsx" in r.url):
                with page.expect_download() as result:
                    page.get_by_role("button", name="Export records").click()
            result.value.save_as(tmp_path / "hubspot.xlsx")
            rows = list(load_workbook(tmp_path / "hubspot.xlsx", read_only=True).active.iter_rows(values_only=True))
            assert list(rows[0]) == workspace.crm_headers("hubspot")
            assert {row[0] for row in rows[1:]} == {"Example A", "Example B"}
            page.get_by_label("Column names").select_option("")  # back to the ScrapeDesk names: every format is open again
            assert page.eval_on_selector_all("select option:disabled", "options => options.length") == 0
        finally:
            browser.close()


def test_property_data_has_no_crm_choice(server):
    job = snapshot(server, [{"name": "Example A", "city": "West", "address": "Block A"}])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/property")
            page.get_by_label("Source run").select_option(str(job))
            assert page.get_by_label("Column names").count() == 0
        finally:
            browser.close()
