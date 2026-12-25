"""The Data imports page and the Guided setup with a data file, in a real browser.

Everything talks to the practice site and the practice open-data portal (/demo/data) on this computer; nothing here is a live
website, and none of it was tried on Windows."""

import re

import pytest
from filesupport import remove_file_scrapers_and_uploads
from playwright.sync_api import expect, sync_playwright

from app.demo import datafiles as practice

IMPORTS_UPLOAD = 'input[aria-label="Upload a data file"]'
BUILDER_UPLOAD = 'input[aria-label="Choose a data file from this computer"]'


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


@pytest.fixture
def screen(browser, server):
    remove_file_scrapers_and_uploads(server)  # the server is shared by the whole session
    page = browser.new_page(viewport={"width": 1280, "height": 1500})
    page.set_default_timeout(20_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page, errors
    page.close()
    remove_file_scrapers_and_uploads(server)
    assert errors == [], errors  # no script error on any screen of any test


def upload_through_the_api(server, name="permits.csv", content=None) -> dict:
    sent = server.client.post("/api/files/upload", params={"name": name}, content=content or practice.csv_bytes(),
                              headers={"Content-Type": "application/octet-stream"})
    assert sent.status_code == 201, sent.text
    return sent.json()


def run_to_the_end(page):
    page.wait_for_url(re.compile(r"#/run/\d+"))
    page.locator(".badge.completed").first.wait_for()
    page.locator("table tbody tr").first.wait_for()


# ---------------------------------------------------------------- the Data imports page

def test_the_data_imports_page_is_in_the_menu_and_starts_empty(screen, server):
    page, _ = screen
    page.goto(f"{server.url}/#/")
    page.get_by_role("link", name="Data imports").click()
    expect(page.get_by_role("heading", name="Data imports", exact=True)).to_be_visible()
    expect(page.get_by_text("No files uploaded yet.")).to_be_visible()
    expect(page.get_by_text("None yet. Upload a file above")).to_be_visible()
    assert page.locator('a[data-nav="imports"]').get_attribute("aria-current") == "page"


def test_a_file_is_uploaded_listed_and_deleted_on_the_page(screen, server):
    page, _ = screen
    page.goto(f"{server.url}/#/imports")
    page.get_by_label("Upload a data file").wait_for()
    page.set_input_files(IMPORTS_UPLOAD, {"name": "permits.csv", "mimeType": "text/csv", "buffer": practice.csv_bytes()})
    row = page.locator("tr[data-file]")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("permits.csv")
    expect(row.locator("td").nth(3)).to_have_text("–")  # nothing reads it yet
    assert [record["name"] for record in server.client.get("/api/files").json()] == ["permits.csv"]
    page.once("dialog", lambda dialog: dialog.accept())
    row.get_by_role("button", name="Delete").click()
    expect(page.get_by_text("No files uploaded yet.")).to_be_visible()
    assert server.client.get("/api/files").json() == []


def test_a_file_over_the_limit_is_refused_before_it_is_sent(screen, server):
    page, _ = screen
    page.goto(f"{server.url}/#/imports")
    page.get_by_label("Upload a data file").wait_for()
    page.evaluate("meta.limits.upload_mb = 0.0005")  # about 500 bytes
    page.set_input_files(IMPORTS_UPLOAD, {"name": "big.csv", "mimeType": "text/csv", "buffer": practice.csv_bytes()})
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("over the limit of 0.0005 MB")
    assert server.client.get("/api/files").json() == []


def test_a_new_scraper_starts_from_an_uploaded_file_and_the_page_shows_what_uses_it(screen, server):
    page, _ = screen
    record = upload_through_the_api(server)
    page.goto(f"{server.url}/#/imports")
    page.get_by_role("button", name="New scraper from this file").click()
    page.wait_for_url(re.compile(r"#/new$"))
    page.locator("mark.hl").first.wait_for()  # the file was looked at as soon as the page opened
    assert page.locator("input[type=radio][value=file]").is_checked()
    assert page.get_by_label("Name", exact=True).input_value() == "permits"
    assert page.get_by_text("In use here").is_visible()
    page.get_by_role("button", name="Save and run").click()
    run_to_the_end(page)
    page.get_by_text("Rows 1 to 40 of 40").wait_for()

    page.goto(f"{server.url}/#/imports")
    row = page.locator(f'tr[data-file="{record["id"]}"]')
    expect(row.get_by_role("link", name="permits")).to_be_visible()
    expect(row.get_by_role("button", name="Delete")).to_be_disabled()
    expect(page.get_by_role("heading", name="Scrapers that read a data file (1)")).to_be_visible()
    expect(page.get_by_role("button", name="Run", exact=True)).to_be_visible()
    expect(page.get_by_text("40 rows")).to_be_visible()


# ---------------------------------------------------------------- the Guided setup with a data file

def test_the_guided_setup_asks_for_a_file_and_for_a_look_at_it_before_it_moves_on(screen, server):
    page, _ = screen
    page.goto(f"{server.url}/#/guided")
    page.get_by_role("heading", name="Guided setup").wait_for()
    page.locator("input[type=radio][value=file]").check(force=True)
    page.get_by_role("button", name="Choose fields", exact=True).click()
    expect(page.locator("#toast")).to_contain_text("Choose a file first.")
    page.set_input_files(BUILDER_UPLOAD, {"name": "permits.csv", "mimeType": "text/csv", "buffer": practice.csv_bytes()})
    page.locator("mark.hl").first.wait_for()
    page.get_by_role("button", name="Choose fields", exact=True).click()
    expect(page.get_by_role("heading", name="Which columns and rows to keep")).to_be_visible()


def test_the_guided_setup_takes_an_uploaded_file_from_source_to_run(screen, server):
    page, _ = screen
    page.goto(f"{server.url}/#/guided")
    page.get_by_role("heading", name="Guided setup").wait_for()
    page.locator("input[type=radio][value=file]").check(force=True)
    page.set_input_files(BUILDER_UPLOAD, {"name": "permits.csv", "mimeType": "text/csv", "buffer": practice.csv_bytes()})
    page.locator("mark.hl").first.wait_for()
    page.get_by_role("button", name="Choose fields", exact=True).click()
    expect(page.get_by_role("heading", name="Which columns and rows to keep")).to_be_visible()
    assert page.get_by_label("Name of the column value").is_visible()
    expect(page.get_by_role("heading", name="Pagination")).to_be_hidden()  # a file has no pages to turn

    page.get_by_role("button", name="Review limits", exact=True).click()
    expect(page.get_by_text("Use Test on the first rows and check that your current settings return rows.")).to_be_visible()
    with page.expect_response("**/api/preview") as preview:
        page.get_by_role("button", name="Test on the first rows", exact=True).click()
    assert preview.value.ok and preview.value.json()["count"] > 0
    page.get_by_role("button", name="Review limits", exact=True).click()
    recap = page.locator("p.hint", has_text="Data file mode")
    expect(recap).to_contain_text("permit_id")
    expect(recap).to_contain_text("address")

    page.get_by_role("button", name="Save and run", exact=True).click()
    run_to_the_end(page)
    page.get_by_text("Rows 1 to 40 of 40").wait_for()
