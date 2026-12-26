from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright

from app import workspace


def fixture_files(folder):
    book = Workbook()
    table = book.active
    table.append(["zpid", "address", "price", "home_type", "phone_number", "detail_url"])
    table.append(["1", "Sample Street, TX 78212", "$290,000", "MULTI_FAMILY", "private",
                  "https://www.zillow.com/homedetails/sample/1_zpid/?token=private"])
    table.append(["1", "Duplicate", "$290,000", "MULTI_FAMILY", "private", ""])
    table.append(["2", "Other City", "1.5M", "MULTI_FAMILY", "", "javascript:alert(1)"])
    table.append(["3", "Unknown price", "", "MULTI_FAMILY"])
    for i in range(25):
        table.append([str(i + 4), f"House {i}", "$100K", "SINGLE_FAMILY"])
    book.save(folder / "zillow_fsbo.xlsx")
    (folder / "skip_trace_queue.csv").write_text("zpid,phone_number\n1,private\n", encoding="utf8")


def test_listing_report(tmp_path):
    fixture_files(tmp_path)
    report = workspace.listing_report(tmp_path, workspace.ListingQuery(minimum=150000, maximum=1500000))
    assert (report["total"], report["duplicates"], report["matched"], report["queued"]) == (28, 1, 2, 1)
    assert "private" not in str(report) and "javascript" not in str(report)
    assert report["rows"][1]["Price"] == 1500000
    assert workspace.listing_report(tmp_path, workspace.ListingQuery(search="78212", queued=True))["matched"] == 1


def test_listings_in_chromium(server, tmp_path):
    folder = server.database.parent
    files = [folder / name for name in ("zillow_fsbo.xlsx", "skip_trace_queue.csv")]
    assert not any(path.exists() for path in files)
    fixture_files(folder)
    try:
        from test_workspaces import snapshot

        job = snapshot(server, [dict(zpid="1", address="Imported listing", price="350K",
                                     home_type="MULTI_FAMILY", phone_number="hidden")])
        imported = server.client.post("/api/property/listings", json={"authorized": True, "run_id": job})
        assert imported.json()["rows"][0]["Address"] == "Imported listing"
        assert "hidden" not in imported.text
        assert server.client.post("/api/property/listings", json={}).status_code == 403
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(8000)
                page.goto(server.url + "/#/property")
                page.get_by_label("I am authorized to review these saved").check()
                show = page.get_by_text("Show listings", exact=True)
                show.click()
                page.get_by_text("2 of 28 unique listings", exact=True).wait_for()
                page.get_by_label("Review queue only").check()
                show.click()
                page.get_by_text("1 of 28 unique listings", exact=True).wait_for()
                with page.expect_download() as saved:
                    page.get_by_text("Export Excel", exact=True).click()
                dest = tmp_path / "filtered.xlsx"
                saved.value.save_as(dest)
                book = load_workbook(dest)
                assert len(list(book.active.values)) == 2
                assert "private" not in str(list(book.active.values))
                book.close()
                page.get_by_text("Clear filters", exact=True).click()
                show.click()
                page.get_by_text("Next listings", exact=True).click()
                page.get_by_text("26–28 of 28", exact=True).wait_for()
            finally:
                browser.close()
    finally:
        for path in files:
            path.unlink()
