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
                page.get_by_text("Review FSBO", exact=True).click()
                page.get_by_label("Review decision").select_option("Confirmed FSBO")
                page.get_by_text("Save review", exact=True).click()
                page.get_by_text("Enter a reference and confirm your review.").wait_for()
                page.get_by_label("Evidence reference").fill("Authorized directory #55")
                page.get_by_label("I checked the source").check()
                page.get_by_text("Save review", exact=True).click()
                page.locator("td").get_by_text("Confirmed FSBO", exact=True).wait_for()
                page.get_by_label("FSBO status", exact=True).select_option("Confirmed FSBO")
                show.click()
                page.get_by_text("Authorized directory #55").wait_for()
                with page.expect_download() as saved:
                    page.get_by_text("Export Excel", exact=True).click()
                dest = tmp_path / "filtered.xlsx"
                saved.value.save_as(dest)
                book = load_workbook(dest)
                assert len(list(book.active.values)) == 2
                assert "Confirmed FSBO" in str(list(book.active.values))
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


def test_area_search_saved_without_network(server):
    from urllib.parse import parse_qs, urlsplit

    from app.engine.api_extract import extract_rows
    from app.models import ScraperConfig
    from test_workspaces import snapshot

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(6000)
            page.goto(server.url + "/#/property")
            page.get_by_text("New area search · RentCast").click()
            page.get_by_label("Search city").fill("Los Angeles")
            page.get_by_label("State code").fill("ca")
            page.get_by_label("Search property type").select_option("Multi-Family")
            page.get_by_label("From price").fill("150000")
            page.get_by_label("Page limit").fill("2")
            page.get_by_label("RentCast API key").fill("synthetic-rentcast-token")
            with page.expect_response(lambda r: r.url.endswith("/api/scrapers") and r.request.method == "POST") as saved:
                page.get_by_text("Save area search", exact=True).click()
            assert saved.value.status == 201, saved.value.text()
            assert "synthetic-rentcast-token" not in saved.value.text()
            body = saved.value.request.post_data_json
            source = ScraperConfig(**body)
            parts = urlsplit(source.start_url)
            assert parts.netloc == "api.rentcast.io" and parts.path == "/v1/listings/sale"
            assert parse_qs(parts.query) == dict(city=["Los Angeles"], state=["CA"], limit=["100"],
                                                offset=["0"], price=["150000:*"], status=["Active"],
                                                propertyType=["Multi-Family"])
            assert source.api_page_size == 100 and source.max_pages == 2
            assert source.api_pagination == "offset_param" and source.api_page_param == "offset"
            rows = extract_rows([dict(id="a", formattedAddress="Example Street", price=200000,
                                      propertyType="Multi-Family", listingAgent={"phone": "private"})],
                                source.api_item_path, source.api_fields)
            assert "private" not in str(rows)
            assert workspace.classify(rows[0])[0] == "Agent-listed"
            assert workspace.classify(extract_rows([{"id": "test"}], "", source.api_fields)[0])[0] == "Possible FSBO"
            job = snapshot(server, rows)
            page.goto(server.url + "/#/property")
            page.get_by_label("Listing source").select_option(str(job))
            page.get_by_label("I am authorized to review").check()
            page.get_by_text("Show listings", exact=True).click()
            page.get_by_text("Example Street", exact=True).wait_for()
            assert page.get_by_label("Review queue only").is_disabled()
        finally:
            browser.close()


def test_zip_start_opens_monitor(server):
    from urllib.parse import parse_qs, urlsplit

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(6000)
            saved = []
            def intercept(route):
                saved.append(route.request.post_data_json)
                route.fulfill(status=201, json={"id": 7654321})

            page.route("**/api/scrapers", intercept)
            page.route("**/api/scrapers/7654321/run", lambda route: route.fulfill(json={"run_id": 987654}))
            page.goto(server.url + "/#/property")
            page.get_by_text("New area search · RentCast").click()
            page.get_by_label("Search ZIP").fill("02108")
            page.get_by_label("RentCast API key").fill("test-only")
            page.get_by_label("Start now using").check()
            page.get_by_text("Save and start collection").click()
            page.wait_for_url("**/#/run/987654")
            params = parse_qs(urlsplit(saved[0]["start_url"]).query)
            assert params["zipCode"] == ["02108"] and "city" not in params
            assert saved[0]["max_pages"] == 1
        finally:
            browser.close()


def test_representation_evidence():
    assert workspace.classify({"listing_type": "Standard"})[0] == "Unknown"
    assert workspace.classify({"agent_present": "False"})[0] == "Unknown"
    assert workspace.classify({"office_present": "True"})[0] == "Agent-listed"
    manual = dict(decision="Confirmed FSBO", date="today", source="Example listing")
    assert workspace.classify({"agent_present": "True"}, manual)[0] == "Unknown"
    assert workspace.classify({}, manual)[0] == "Confirmed FSBO"
