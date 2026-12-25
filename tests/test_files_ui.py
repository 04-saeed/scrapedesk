"""The "Data file" screens of the dashboard, in a real browser: choosing or uploading a file, seeing what is in it, choosing
the columns, filters and duplicate rule, trying it, running it, and sorting, filtering and downloading the results.

What the screens send is read from the requests the page makes, and what they show from the page itself, so a button
that is not wired to anything fails here. Everything talks to the practice site and the files of the practice open-data
portal (/demo/data) on this computer; nothing is a live website, and none of it was tried on Windows."""

import csv
import io
import json
import re
import zipfile
from urllib.parse import parse_qs, urlparse

import pytest
from filesupport import remove_file_scrapers_and_uploads
from openpyxl import Workbook
from playwright.sync_api import expect, sync_playwright

from app import itemquery
from app.demo import datafiles as practice

UPLOAD_INPUT = 'input[aria-label="Choose a data file from this computer"]'
VIEW = "#view"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


@pytest.fixture
def screen(browser, server):
    page = browser.new_page(viewport={"width": 1280, "height": 1500})
    page.set_default_timeout(20_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{server.url}/#/new")
    page.get_by_label("Page address").wait_for()
    yield page, errors
    page.close()
    remove_file_scrapers_and_uploads(server)  # the server is shared by the whole session; leave it as it was found
    assert errors == [], errors  # no script error on any screen of any test


def data_file_mode(page):
    page.locator("input[type=radio][value=file]").check(force=True)


def send_file(page, name: str, content: bytes, wait_for_columns: bool = True):
    """Chooses a file the way a person does (the file box), and waits for the screen to show what is in it."""
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as inspected:
        page.set_input_files(UPLOAD_INPUT, {"name": name, "mimeType": "application/octet-stream", "buffer": content})
    if wait_for_columns:
        page.locator("mark.hl").first.wait_for()
    return inspected.value


def lines_of(page, selector=VIEW):
    return [line.strip() for line in page.locator(selector).inner_text().splitlines() if line.strip()]


def column_values(page, header: str) -> list[str]:
    """What the results table shows under one column heading."""
    names = [node.inner_text().replace("▲", "").replace("▼", "").strip() for node in page.locator("thead th").all()]
    at = names.index(header) + 1
    return [node.inner_text().strip() for node in page.locator(f"tbody tr td:nth-child({at})").all()]


def apply_view(page, field="", match=None, value=None, sort="", direction=None, numeric=None):
    """Fills in the explorer's "Filter, sort and display" form the way a person does, and applies it."""
    if not page.get_by_label("Filter column").is_visible():
        page.get_by_text("Filter, sort and display", exact=True).click()
    if field:
        page.get_by_label("Filter column").select_option(field)
    if match:
        page.get_by_label("Condition").select_option(match)
    if value is not None:
        page.get_by_label("Filter value").fill(value)
    if sort:
        page.get_by_label("Sort column").select_option(sort)
    if direction:
        page.get_by_label("Sort direction").select_option(direction)
    if numeric is not None:
        page.get_by_label("Sort numbers by value").set_checked(numeric)
    page.get_by_text("Apply view", exact=True).click()


def number_of(text: str) -> float:
    return float(text.replace(",", ""))


def run_to_the_end(page):
    page.wait_for_url(re.compile(r"#/run/\d+"))
    page.locator(".badge.completed").first.wait_for()
    page.locator("table tbody tr").first.wait_for()


def sheet_of(rows) -> bytes:
    book = Workbook()
    first = book.active
    first.title = "2025"
    first.append(["permit_id", "city"])
    first.append(["P-1", "Irbid"])
    second = book.create_sheet("2026")
    second.append(["permit_id", "city", "value"])
    second.append(["P-2", "Zarqa", 5])
    for row in rows:
        second.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------- the choice of "Data file"

def test_the_data_file_choice_swaps_the_page_settings_for_file_settings(screen):
    page, _ = screen
    assert page.get_by_label("Pages to visit, at most").is_visible()
    assert page.get_by_text("Practice pages:").is_visible()
    data_file_mode(page)
    assert page.get_by_role("heading", name="The file").is_visible()
    assert page.locator(UPLOAD_INPUT).is_visible()
    assert page.get_by_text("Practice data files:").is_visible()
    # a data file is not crawled: nothing about pages, waiting, selectors or scrolling is offered
    for hidden in ("Pages to visit, at most", "Rows to collect, at most", "Seconds between requests", "“Next page” selector"):
        assert page.get_by_label(hidden).is_hidden(), hidden
    assert page.get_by_text("Practice pages:").is_hidden()
    assert page.get_by_role("button", name="Test on the first rows").is_visible()
    page.locator("input[type=radio][value=auto]").check(force=True)
    assert page.get_by_label("Pages to visit, at most").is_visible()
    assert page.get_by_text("Practice pages:").is_visible()
    assert page.locator(UPLOAD_INPUT).is_hidden() and page.get_by_text("Practice data files:").is_hidden()
    assert page.get_by_role("button", name="Test on first page").is_visible()


def test_the_login_helper_moves_with_the_mode_and_is_only_on_the_page_once(screen):
    page, _ = screen
    login = page.get_by_label("How to log in")
    page.locator("input[type=radio][value=api]").check(force=True)
    assert login.count() == 1 and login.is_visible()
    data_file_mode(page)
    page.get_by_role("radio", name="A file on the web (its address)").check()
    page.get_by_text("The file needs a login or a key").click()
    assert login.count() == 1 and login.is_visible()
    assert page.locator(".api-request").get_by_label("How to log in").count() == 0  # it left the JSON/API panel
    page.locator("input[type=radio][value=api]").check(force=True)
    assert page.locator(".api-request").get_by_label("How to log in").is_visible()


# ---------------------------------------------------------------- uploading and looking at a file

def test_an_uploaded_file_is_looked_at_and_its_columns_and_rows_shown(screen, server):
    page, _ = screen
    data_file_mode(page)
    answer = send_file(page, "ui-permits.csv", practice.csv_bytes())
    assert answer.request.post_data_json["file_id"] and answer.request.post_data_json["start_url"] == ""
    body = answer.json()
    assert body["ok"] and [c["name"] for c in body["columns"]] == practice.COLUMNS
    assert page.locator("mark.hl").first.inner_text() == "9 columns"
    assert page.get_by_text("ui-permits.csv was uploaded").is_visible()
    heads = [node.inner_text().split("\n")[0] for node in page.locator("table.preview thead th").all()]
    assert heads == practice.COLUMNS
    first = [node.inner_text() for node in page.locator("table.preview tbody tr").first.locator("td").all()]
    assert first[:3] == ["P-0001", "1 Main Street, Unit 1", "Irbid"]
    assert page.locator("table.preview tbody tr").count() == 10
    page.get_by_role("button", name="Show 40 rows").click()
    assert page.locator("table.preview tbody tr").count() == 40
    # what the person sees about the file: its kind, its size, a count, and a warning for cells a spreadsheet would run
    assert page.get_by_text("Delimited text").first.is_visible() and page.get_by_text("about 41 rows").is_visible()
    assert page.get_by_text("start with = + - or @").is_visible()
    # the scraper's name is made from the file's
    assert page.get_by_label("Name", exact=True).input_value() == "ui-permits"
    # and the kind of each column is shown
    kinds = [node.inner_text() for node in page.locator("table.preview thead th small.kind").all()]
    assert kinds[:4] == ["text", "text", "text", "numbers"] and "dates" in kinds


def test_the_size_limit_is_stated_next_to_the_file_box(screen, server):
    page, _ = screen
    data_file_mode(page)
    limit = server.client.get("/api/meta").json()["limits"]["upload_mb"]
    assert f"up to {limit} MB" in page.locator(".dropzone").inner_text()
    assert "stays on this computer" in page.locator(".dropzone").inner_text()


def test_a_refusal_for_size_is_shown_with_the_servers_reason_and_nothing_is_kept(screen):
    page, _ = screen
    data_file_mode(page)
    reason = "The file is bigger than the limit of 300 MB (MAX_UPLOAD_MB in the .env file)."
    page.route("**/api/files/upload*", lambda route: route.fulfill(status=413, content_type="application/json",
                                                                   body=json.dumps({"detail": reason})))
    page.set_input_files(UPLOAD_INPUT, {"name": "huge.csv", "mimeType": "text/csv", "buffer": b"a,b\r\n1,2\r\n"})
    notice = page.locator(".upload-status .notice.bad")
    notice.wait_for()
    assert notice.inner_text() == reason
    assert page.locator("table.preview").count() == 0 and page.get_by_text("Columns (").count() == 0


def test_no_screen_prints_false_null_or_undefined_as_text(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-clean.csv", practice.csv_bytes())
    for line in lines_of(page):
        assert line not in ("false", "null", "undefined", "true"), line
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_role("button", name="Test on the first rows").click()
    for line in lines_of(page):
        assert line not in ("false", "null", "undefined", "true"), line


def test_a_file_that_is_not_data_is_refused_with_a_reason_and_leaves_nothing_behind(screen, server):
    page, _ = screen
    data_file_mode(page)
    before = len(server.client.get("/api/files").json())
    page.set_input_files(UPLOAD_INPUT, {"name": "page.csv", "mimeType": "text/csv",
                                        "buffer": b"<!DOCTYPE html><html><body><p>Hello</p></body></html>"})
    notice = page.locator(".upload-status .notice.bad")
    notice.wait_for()
    assert "web page" in notice.inner_text()
    page.set_input_files(UPLOAD_INPUT, {"name": "photo.png", "mimeType": "image/png", "buffer": b"\x89PNG\r\n\x1a\n" + b"\x00" * 64})
    expect(page.locator(".upload-status .notice.bad")).to_contain_text(re.compile("picture", re.I))
    assert len(server.client.get("/api/files").json()) == before
    assert page.locator("table.preview").count() == 0


def test_a_zip_with_several_files_asks_which_one_to_read(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-several.zip", practice.multi_zip_bytes(), wait_for_columns=False)
    page.get_by_text("Choose which").first.wait_for()
    choices = page.locator(".suggestions button.suggestion")
    names = [node.locator("strong").inner_text() for node in choices.all()]
    assert "permits-2026.csv" in names and "permits-2025.csv" in names
    macosx = [node for node in choices.all() if node.locator("strong").inner_text().startswith("__MACOSX")]
    assert len(macosx) == 1 and "usually not data" in macosx[0].inner_text()  # junk a Mac adds is labelled, not hidden
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as second:
        choices.filter(has=page.get_by_text("permits-2026.csv", exact=True)).click()
    assert second.value.request.post_data_json["file_member"] == "permits-2026.csv"
    page.locator("mark.hl").first.wait_for()
    assert page.locator("table.preview tbody tr").count() == 10
    # the same choice is offered afterwards as a list in the reading options
    assert page.get_by_label("File inside the ZIP").input_value() == "permits-2026.csv"


def test_a_workbook_with_several_sheets_offers_a_sheet_choice(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-sheets.xlsx", sheet_of([["P-3", "Salt", 7]]))
    sheet = page.get_by_label("Sheet", exact=True)
    options = [node.inner_text() for node in sheet.locator("option").all()]
    assert any(text.startswith("2025") for text in options) and any(text.startswith("2026") for text in options)
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as second:
        sheet.select_option("2026")
    assert second.value.request.post_data_json["file_sheet"] == "2026"
    page.get_by_label("Keep value").wait_for()  # the second sheet has a column the first does not
    assert page.locator("table.preview thead th").count() == 3


def test_a_pdf_shows_its_own_options_and_the_table_it_found(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-permits.pdf", practice.pdf_bytes())
    assert page.get_by_label("Read the PDF as").is_visible() and page.get_by_label("Where table cells are").is_visible()
    heads = [node.inner_text().split("\n")[0] for node in page.locator("table.preview thead th").all()]
    assert heads[:3] == ["Permit", "Address", "City"]
    # a delimiter or encoding choice makes no sense for a PDF, so it is not offered
    assert page.get_by_label("Separator").count() == 0 and page.get_by_label("Text encoding").count() == 0


def test_choosing_the_separator_changes_how_the_file_is_read(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-semicolons.csv", b"id;name;city\r\n1;Sara;Irbid\r\n2;Omar;Zarqa\r\n")
    assert [n.inner_text().split("\n")[0] for n in page.locator("table.preview thead th").all()] == ["id", "name", "city"]
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as second:
        page.get_by_label("Separator").select_option(",")
    assert second.value.request.post_data_json["file_delimiter"] == ","
    expect(page.locator("table.preview thead th")).to_have_count(1)
    assert page.locator("table.preview thead th").first.inner_text().split("\n")[0] == "id;name;city"


# ---------------------------------------------------------------- earlier uploads

def open_the_list_of_earlier_uploads(page):
    """With more than five files the list starts closed; a person opens it by pressing its heading."""
    details = page.locator("details", has=page.get_by_text(re.compile("Files you uploaded before")))
    if details.get_attribute("open") is None:
        details.locator("summary").click()


def test_an_earlier_upload_can_be_used_again_and_deleted_when_nothing_reads_it(screen, server):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-again.csv", b"a,b\r\n1,2\r\n3,4\r\n")
    send_file(page, "ui-other.csv", b"c,d\r\n5,6\r\n")
    open_the_list_of_earlier_uploads(page)
    row = page.locator("tr[data-file]").filter(has_text="ui-again.csv")
    assert row.get_by_role("button", name="Use this file").is_enabled()
    assert page.locator("tr[data-file]").filter(has_text="ui-other.csv").get_by_text("In use here").is_visible()
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")):
        row.get_by_role("button", name="Use this file").click()
    page.get_by_label("Keep a", exact=True).wait_for()
    assert page.locator("tr[data-file]").filter(has_text="ui-again.csv").get_by_text("In use here").is_visible()
    # delete the one that is not in use
    page.once("dialog", lambda dialog: dialog.accept())
    other = page.locator("tr[data-file]").filter(has_text="ui-other.csv")
    other.get_by_role("button", name="Delete").click()
    page.locator("tr[data-file]").filter(has_text="ui-other.csv").wait_for(state="detached")
    assert "ui-other.csv" not in [record["name"] for record in server.client.get("/api/files").json()]


# ---------------------------------------------------------------- columns, filters, duplicates, and trying it

def test_dropping_renaming_and_moving_columns_is_what_the_test_sends(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-columns.csv", practice.csv_bytes())
    assert page.get_by_text("Columns (9 of 9 kept)").is_visible()
    page.get_by_label("Keep note").uncheck()
    assert page.get_by_text("Columns (8 of 9 kept)").is_visible()
    assert page.get_by_label("Name of the column note").is_disabled()
    page.get_by_label("Name of the column value").fill("amount")
    page.get_by_label("Name of the column value").press("Tab")
    page.get_by_role("button", name="Move city down").click()
    page.get_by_role("button", name="Move city down").click()
    with page.expect_response(lambda r: r.url.endswith("/preview")) as tried:
        page.get_by_role("button", name="Test on the first rows").click()
    sent = tried.value.request.post_data_json
    assert sent["mode"] == "file"
    chosen = [(c["source"], c["name"], c["include"]) for c in sent["file_columns"]]
    assert chosen[:5] == [("permit_id", "permit_id", True), ("address", "address", True), ("zip", "zip", True),
                          ("owner", "owner", True), ("city", "city", True)]
    assert ("value", "amount", True) in chosen and ("note", "note", False) in chosen
    page.get_by_text("of the first 40 rows").wait_for()
    shown = [node.inner_text() for node in page.locator("#view table").last.locator("thead th").all()]
    assert shown == ["permit_id", "address", "zip", "owner", "city", "amount", "issued", "status"]


def test_two_columns_cannot_share_a_name_or_take_one_that_scrapedesk_adds(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-names.csv", practice.csv_bytes())
    problem = page.locator(".mapping-problems .notice.bad")
    page.get_by_label("Name of the column city").fill("address")
    assert problem.inner_text() == "Two columns are called “address”. Give each a different name."
    page.get_by_label("Name of the column city").fill("source_url")
    assert problem.inner_text() == "“source_url” is added by ScrapeDesk to every row. Choose another name."
    page.get_by_label("Name of the column city").fill("")
    assert problem.inner_text() == "Every column you keep needs a name."
    page.get_by_label("Name of the column city").fill("town")
    assert problem.count() == 0
    page.get_by_role("button", name="Keep none").click()
    assert problem.inner_text() == "Keep at least one column."


def test_a_click_straight_after_typing_a_name_is_not_lost(screen):
    """Leaving the name box used to rebuild the list under the pointer, so the first click on whatever came next did nothing."""
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-click.csv", practice.csv_bytes())
    page.get_by_label("Name of the column city").fill("town")
    page.get_by_role("button", name="Keep none").click()
    assert page.get_by_text("Columns (0 of 9 kept)").is_visible()
    page.get_by_role("button", name="Keep all").click()
    page.get_by_label("Name of the column value").fill("amount")
    page.get_by_role("button", name="Add a filter").click()
    assert page.get_by_label("Filter 1: column").is_visible()
    page.get_by_label("Name of the column status").fill("state")
    page.get_by_label("Filter 1: value").click()  # a click on a box that has just been created
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Filter 1: value"
    assert page.get_by_label("Filter 1: column").locator("option", has_text="amount").count() == 1
    assert page.get_by_label("Filter 1: column").locator("option", has_text="state").count() == 1


def test_the_keyboard_keeps_its_place_when_the_list_changes(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-keys.csv", practice.csv_bytes())
    page.get_by_label("Keep note").focus()
    page.keyboard.press("Space")
    assert page.get_by_text("Columns (8 of 9 kept)").is_visible()
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Keep note"
    page.get_by_role("button", name="Move city down").focus()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Move city down"
    names = [node.get_attribute("aria-label") for node in page.locator('input[aria-label^="Name of the column"]').all()]
    assert names[:4] == ["Name of the column permit_id", "Name of the column address", "Name of the column zip",
                         "Name of the column city"]


def test_looking_at_the_file_again_keeps_the_cursor_in_the_box_being_typed_in(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-cursor.csv", b"Report title\r\nid,city\r\n1,Irbid\r\n2,Zarqa\r\n")
    box = page.get_by_label("Lines to skip above the table")
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as again:
        box.fill("1")
    assert again.value.request.post_data_json["file_skip_rows"] == 1
    page.get_by_text("Report title").wait_for(state="detached")
    label = page.evaluate("document.activeElement.closest('label')?.querySelector('span')?.textContent")
    assert label == "Lines to skip above the table"
    assert page.evaluate("document.activeElement.value") == "1"


def test_renaming_a_column_renames_it_in_the_filters_and_the_duplicate_columns_too(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-rename.csv", practice.csv_bytes())
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_label("Filter 1: column").select_option("value")
    page.get_by_label("Filter 1: test").select_option("gt")
    page.get_by_label("Filter 1: value").fill("1000")
    page.get_by_label("Repeated rows").select_option("key")
    page.get_by_label("permit_id", exact=True).last.check()
    page.get_by_label("Name of the column value").fill("amount")
    page.get_by_label("Name of the column value").press("Tab")
    page.get_by_label("Name of the column permit_id").fill("permit")
    page.get_by_label("Name of the column permit_id").press("Tab")
    assert page.get_by_label("Filter 1: column").input_value() == "amount"
    assert page.locator(".key-choices label").first.inner_text() == "permit"  # the duplicate-rule list follows the name too
    with page.expect_response(lambda r: r.url.endswith("/preview")) as tried:
        page.get_by_role("button", name="Test on the first rows").click()
    sent = tried.value.request.post_data_json
    assert sent["file_filters"] == [{"column": "amount", "op": "gt", "value": "1000"}]
    assert sent["file_dedupe_keys"] == ["permit"]
    page.get_by_text("of the first 40 rows").wait_for()
    assert "pass your filters" in page.locator("#view").inner_text()


def test_a_filter_is_tried_and_counted(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-filter.csv", practice.csv_bytes())
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_label("Filter 1: column").select_option("city")
    page.get_by_label("Filter 1: test").select_option("equals")
    page.get_by_label("Filter 1: value").fill("Irbid")
    with page.expect_response(lambda r: r.url.endswith("/preview")) as tried:
        page.get_by_role("button", name="Test on the first rows").click()
    assert tried.value.request.post_data_json["file_filters"] == [{"column": "city", "op": "equals", "value": "Irbid"}]
    assert page.get_by_text("8 of the first 40 rows").is_visible()
    shown = page.locator("#view table").last.locator("tbody tr")
    assert shown.count() == 5  # a few rows are shown as a sample
    # a test that makes everything go away says so
    page.get_by_label("Filter 1: value").fill("Atlantis")
    page.get_by_role("button", name="Test on the first rows").click()
    page.get_by_text("0 of the first 40 rows").wait_for()
    assert page.get_by_text("Check the filters").is_visible()
    # a filter can be removed again
    page.get_by_role("button", name="Remove filter 1").click()
    assert page.get_by_text("No filter: every row is kept.").is_visible()


def test_a_filter_on_a_column_that_is_not_kept_is_explained_and_stops_the_test(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-problem.csv", practice.csv_bytes())
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_label("Filter 1: column").select_option("city")
    page.get_by_label("Filter 1: value").fill("Irbid")
    page.get_by_label("Keep city").uncheck()
    problem = page.locator(".mapping-problems .notice.bad")
    assert "city" in problem.inner_text() and "not keeping" in problem.inner_text()
    page.get_by_role("button", name="Test on the first rows").click()
    assert "not keeping" in page.locator("#toast").inner_text()
    page.get_by_label("Keep city").check()
    assert page.locator(".mapping-problems .notice.bad").count() == 0


def test_a_duplicate_rule_by_columns_needs_columns_and_sends_them(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-dupes.csv", b"id,city\r\n1,Irbid\r\n1,Irbid\r\n2,Zarqa\r\n")
    rule = page.get_by_label("Repeated rows")
    assert "exactly the same" in rule.locator("option:checked").inner_text()
    rule.select_option("key")
    assert "tell a repeated row apart" in page.locator(".mapping-problems .notice.bad").inner_text()
    page.get_by_label("id", exact=True).last.check()
    assert page.locator(".mapping-problems .notice.bad").count() == 0
    with page.expect_response(lambda r: r.url.endswith("/preview")) as tried:
        page.get_by_role("button", name="Test on the first rows").click()
    sent = tried.value.request.post_data_json
    assert sent["file_dedupe"] == "key" and sent["file_dedupe_keys"] == ["id"]


def test_the_row_limit_and_the_server_cap_are_shown(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-limit.csv", practice.csv_bytes())
    box = page.get_by_label("Keep at most this many rows")
    assert box.input_value() == "100000"
    assert "1,000,000 rows" in page.locator("#view").inner_text() and "MAX_IMPORT_ROWS" in page.locator("#view").inner_text()


# ---------------------------------------------------------------- saving, running and the results

def save_the_irbid_scraper(page, name: str):
    data_file_mode(page)
    send_file(page, f"{name}.csv", practice.csv_bytes())
    page.get_by_label("Keep note").uncheck()
    page.get_by_label("Name of the column value").fill("amount")
    page.get_by_label("Name of the column value").press("Tab")
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_label("Filter 1: column").select_option("city")
    page.get_by_label("Filter 1: test").select_option("equals")
    page.get_by_label("Filter 1: value").fill("Irbid")
    with page.expect_request(lambda r: r.url.endswith("/api/scrapers") and r.method == "POST") as saved:
        page.get_by_role("button", name="Save and run").click()
    run_to_the_end(page)
    return saved.value.post_data_json


def test_saving_sends_the_choices_and_the_run_shows_the_rows_that_passed(screen):
    page, _ = screen
    sent = save_the_irbid_scraper(page, "ui-run")
    assert sent["mode"] == "file" and sent["file_id"] and sent["start_url"] == "" and sent["name"] == "ui-run"
    assert sent["file_filters"] == [{"column": "city", "op": "equals", "value": "Irbid"}]
    assert [c["name"] for c in sent["file_columns"] if c["include"]][5] == "amount"
    assert page.get_by_label("Page address").count() == 0 or page.get_by_label("Page address").is_hidden()
    facts = page.locator("dl.facts").inner_text()
    assert "Rows\n8" in facts.replace("\n\n", "\n") and "ui-run.csv" in facts and "Pages" not in facts
    assert "Read 40 rows; saved 8" in page.locator("#view").inner_text()
    heads = [node.inner_text() for node in page.locator("thead th").all()]
    assert heads[:2] == ["Select", "Filled"]  # what the dataset explorer adds before the file's own columns
    assert heads[2:] == ["permit_id", "address", "city", "zip", "owner", "amount", "issued", "status", "source_url", "scraped_at"]
    assert set(column_values(page, "city")) == {"Irbid"}
    assert set(column_values(page, "source_url")) == {"upload:ui-run.csv"}


def test_the_explorer_sorts_a_files_columns_as_text_or_by_the_number_in_them_and_reverses(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-sort")
    # as text (the explorer's way unless asked otherwise) "1,512.50" comes before "137.50"
    with page.expect_response(lambda r: "/items" in r.url and "sort=amount" in r.url and "numeric" not in r.url):
        apply_view(page, sort="amount")
    as_text = column_values(page, "amount")
    assert as_text == sorted(as_text, key=str.lower) and as_text[0].startswith("1,")
    with page.expect_response(lambda r: "/items" in r.url and "numeric=true" in r.url) as first:
        apply_view(page, sort="amount", numeric=True)
    query = parse_qs(urlparse(first.value.url).query)
    assert query["sort"] == ["amount"] and query["direction"] == ["asc"] and query["numeric"] == ["true"]
    values = [number_of(text) for text in column_values(page, "amount")]
    assert values == sorted(values) and values[0] == 137.5 and values[-1] > 1000  # "825.00" before "1,512.50"
    with page.expect_response(lambda r: "/items" in r.url and "direction=desc" in r.url and "numeric=true" in r.url):
        apply_view(page, direction="desc")
    values = [number_of(text) for text in column_values(page, "amount")]
    assert values == sorted(values, reverse=True) and values[0] > 1000
    # choosing no column puts the box away and brings back the order the rows were saved in
    page.get_by_label("Sort column").select_option("")
    expect(page.get_by_label("Sort numbers by value")).to_be_disabled()
    with page.expect_response(lambda r: "/items" in r.url and "sort=&" in r.url + "&"):
        page.get_by_text("Apply view", exact=True).click()
    assert column_values(page, "permit_id") == sorted(column_values(page, "permit_id"))


def test_a_filter_on_the_results_narrows_the_rows_and_the_download_follows(screen, server):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-export")
    with page.expect_response(lambda r: "/items" in r.url and "field=status" in r.url):
        apply_view(page, field="status", match="equals", value="Open", sort="amount", numeric=True)
    assert set(column_values(page, "status")) == {"Open"}
    page.get_by_text("Rows 1 to 3 of 3").wait_for()
    ordered = column_values(page, "permit_id")
    page.get_by_text("Export matching rows and choose columns", exact=True).click()
    page.get_by_label("Download format").select_option("csv")
    link = page.get_by_role("link", name="Download matching rows")
    query = parse_qs(urlparse(link.get_attribute("href")).query)
    assert query["field"] == ["status"] and query["match"] == ["equals"] and query["value"] == ["Open"]
    assert query["sort"] == ["amount"] and query["direction"] == ["asc"] and query["numeric"] == ["true"]
    assert query["format"] == ["csv"]
    downloaded = page.request.get(server.url + link.get_attribute("href"))
    assert downloaded.status == 200
    rows = list(csv.DictReader(io.StringIO(downloaded.text().lstrip("\ufeff"))))
    assert [row["permit_id"] for row in rows] == ordered and len(rows) == 3
    assert {row["status"] for row in rows} == {"Open"} and list(rows[0])[5] == "amount"
    page.get_by_label("Download format").select_option("json")
    as_json = page.request.get(server.url + link.get_attribute("href")).json()
    assert [row["permit_id"] for row in as_json] == ordered
    # "Reset view" brings back every row (that the file scraper kept)
    page.get_by_role("button", name="Reset view").click()
    page.get_by_text("Rows 1 to 8 of 8").wait_for()


def test_the_search_box_and_a_filter_that_matches_nothing(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-search")
    with page.expect_response(lambda r: "/items" in r.url and "q=Sara" in r.url):
        page.get_by_placeholder("Search these rows").fill("Sara")
    names = column_values(page, "owner")
    assert names and all("Sara" in name for name in names)
    page.get_by_placeholder("Search these rows").fill("no such person")
    page.get_by_text("No rows match your search.").wait_for()
    page.get_by_placeholder("Search these rows").fill("")
    page.get_by_text("Rows 1 to 8 of 8").wait_for()
    apply_view(page, field="status", match="equals", value="no such status")
    page.get_by_text("No rows match your search.").wait_for()
    page.get_by_role("button", name="Reset view").click()
    page.get_by_text("Rows 1 to 8 of 8").wait_for()


def test_the_changes_tab_compares_two_runs_of_a_file_scraper_using_the_files_columns(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-changes")
    first_run = re.search(r"#/run/(\d+)", page.url).group(1)
    page.get_by_role("link", name="Edit scraper").click()
    page.get_by_label("Filter 1: value").wait_for()
    page.get_by_label("Filter 1: value").fill("Zarqa")
    page.get_by_role("button", name="Save and run").click()
    page.wait_for_url(re.compile(r"#/run/(?!%s$)\d+" % first_run))
    page.locator(".badge.completed").first.wait_for()
    page.get_by_role("tab", name="Changes").click()
    page.get_by_text(f"Compared with run #{first_run} by the column “permit_id”.").wait_for()
    assert page.get_by_role("heading", name="New (8)").is_visible() and page.get_by_role("heading", name="Gone (8)").is_visible()
    assert page.get_by_role("heading", name="Changed (0)").is_visible()
    new_table = page.locator("section", has=page.get_by_role("heading", name="New (8)")).locator("table")
    heads = [node.inner_text() for node in new_table.locator("thead th").all()]
    assert heads == ["permit_id", "address", "city", "zip", "owner", "amount", "issued", "status"]  # no source_url or scraped_at
    assert {row.locator("td:nth-child(3)").inner_text() for row in new_table.locator("tbody tr").all()} == {"Zarqa"}
    gone_table = page.locator("section", has=page.get_by_role("heading", name="Gone (8)")).locator("table")
    assert {row.locator("td:nth-child(3)").inner_text() for row in gone_table.locator("tbody tr").all()} == {"Irbid"}


def test_the_scraper_list_and_the_run_name_the_uploaded_file(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-named")
    page.goto(page.url.split("#")[0] + "#/scrapers")
    row = page.locator("tr").filter(has_text="ui-named")
    row.wait_for()
    assert "Uploaded file: ui-named.csv" in row.inner_text() and "Data file" in row.inner_text()
    page.goto(page.url.split("#")[0] + "#/runs")
    link = page.get_by_role("link", name=re.compile(r"^ui-named #\d+$"))
    link.wait_for()
    assert link.count() == 1


def test_editing_a_saved_file_scraper_opens_it_looking_at_the_file_with_its_choices(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-edit")
    page.get_by_role("link", name="Edit scraper").click()
    page.locator("mark.hl").first.wait_for()
    assert page.locator('input[type=radio][value=file]').is_checked()
    assert page.get_by_label("Keep note").is_checked() is False
    assert page.get_by_label("Name of the column value").input_value() == "amount"
    assert page.get_by_label("Filter 1: column").input_value() == "city"
    assert page.get_by_label("Filter 1: value").input_value() == "Irbid"
    assert page.get_by_label("Name", exact=True).input_value() == "ui-edit"
    assert page.get_by_role("button", name="Test on the first rows").is_visible()
    # the file is named where its answer is shown
    assert page.locator(".file-found strong").inner_text() == "ui-edit.csv"


# ---------------------------------------------------------------- files on the web

def test_a_practice_file_on_the_web_is_looked_at_from_its_address(screen, server):
    page, _ = screen
    data_file_mode(page)
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as inspected:
        page.get_by_role("button", name="Permits (CSV)", exact=True).click()
    sent = inspected.value.request.post_data_json
    assert sent["start_url"].endswith("/demo/data/permits.csv") and sent["file_id"] == ""
    page.locator("mark.hl").first.wait_for()
    assert page.locator('input[type=radio][value=file]').is_checked()
    assert page.get_by_role("radio", name="A file on the web (its address)").is_checked()
    assert page.get_by_label("Page address").input_value().endswith("/demo/data/permits.csv")
    assert page.get_by_role("button", name="Look at the file").is_visible()
    assert page.get_by_label("Name", exact=True).input_value() == "Practice: Permits (CSV)"
    assert page.locator("table.preview tbody tr").count() == 10


def test_a_download_page_lists_the_files_it_links_to_and_one_can_be_chosen(screen):
    page, _ = screen
    data_file_mode(page)
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")):
        page.get_by_role("button", name="Open-data portal").click()
    page.get_by_text("Data files found on that page. Choose one:").wait_for()
    choices = page.locator(".suggestions button.suggestion")
    assert choices.count() >= 5
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")) as chosen:
        choices.filter(has_text="Permits (CSV)").click()
    assert chosen.value.request.post_data_json["start_url"].endswith("/permits.csv")
    page.locator("mark.hl").first.wait_for()
    assert page.locator("table.preview thead th").count() == 9


def test_smart_mode_moves_to_data_file_mode_for_the_address_of_a_file_and_says_why(screen, server):
    page, _ = screen
    assert page.locator("input[type=radio][value=auto]").is_checked()  # Smart is how a new scraper starts
    page.get_by_label("Page address").fill(f"{server.url}/demo/data/permits.csv")
    page.get_by_role("button", name="Find data").click()
    page.locator("mark.hl").first.wait_for()
    assert page.locator("input[type=radio][value=file]").is_checked()
    assert "Smart Mode picked Data file mode." in page.locator(VIEW).inner_text()
    assert page.get_by_role("radio", name="A file on the web (its address)").is_checked()
    assert page.locator("table.preview thead th").count() == 9 and page.get_by_role("button", name="Look at the file").is_visible()
    assert page.locator("table.preview tbody tr").count() == 10


def test_smart_mode_lists_the_files_of_a_download_page_for_the_person_to_choose(screen, server):
    page, _ = screen
    page.get_by_label("Page address").fill(f"{server.url}/demo/data")
    page.get_by_role("button", name="Find data").click()
    page.get_by_text("Data files found on that page. Choose one:").wait_for()
    assert page.locator("input[type=radio][value=file]").is_checked()
    assert "Smart Mode picked Data file mode." in page.locator(VIEW).inner_text()
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")):
        page.locator(".suggestions button.suggestion").filter(has_text="Permits (CSV)").click()
    page.locator("mark.hl").first.wait_for()
    assert page.locator("table.preview thead th").count() == 9


def test_smart_mode_still_picks_a_page_engine_for_a_web_page(screen, server):
    page, _ = screen
    page.get_by_label("Page address").fill(f"{server.url}/demo/shop")
    page.get_by_role("button", name="Find data").click()
    page.get_by_text("Smart Mode picked Fast.").wait_for()
    assert page.locator("input[type=radio][value=http]").is_checked()


def test_a_web_address_that_is_not_allowed_is_explained(screen):
    page, _ = screen
    data_file_mode(page)
    page.get_by_role("radio", name="A file on the web (its address)").check()
    page.get_by_label("Page address").fill("http://169.254.169.254/latest/meta-data/")
    page.get_by_role("button", name="Look at the file").click()
    notice = page.locator("#view .notice.bad").first
    notice.wait_for()
    assert any(word in notice.inner_text().lower() for word in ("private", "not allowed", "blocked", "address"))
    assert page.locator("table.preview").count() == 0


def test_looking_at_nothing_asks_for_a_file(screen):
    page, _ = screen
    data_file_mode(page)
    page.get_by_role("button", name="Test on the first rows").click()
    assert "Choose a file first" in page.locator("#toast").inner_text()
    page.get_by_role("button", name="Save", exact=True).click()
    assert "Choose a file first" in page.locator("#toast").inner_text()


# ---------------------------------------------------------------- small screens

def test_a_phone_sized_screen_does_not_scroll_sideways(browser, server):
    page = browser.new_page(viewport={"width": 390, "height": 900})
    page.set_default_timeout(20_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(f"{server.url}/#/new")
        page.get_by_label("Page address").wait_for()
        data_file_mode(page)
        send_file(page, "ui-phone.csv", practice.csv_bytes())
        page.get_by_role("button", name="Add a filter").click()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert "needs a value" in page.locator(".mapping-problems").inner_text()  # an empty filter is explained
        page.get_by_role("button", name="Remove filter 1").click()
        # the column list collapses to one column of controls instead of overflowing
        assert page.locator(".map-head").first.is_hidden()
        page.get_by_label("Name of the column value").scroll_into_view_if_needed()
        box = page.get_by_label("Name of the column value").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        page.get_by_label("Name", exact=True).fill("ui-phone")
        page.get_by_role("button", name="Save and run").click()
        run_to_the_end(page)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    finally:
        page.close()
    assert errors == [], errors


def test_every_zip_member_and_every_format_the_screen_offers_exists_on_the_server(server):
    """The practice-file buttons are only useful while the files they open exist."""
    for name in ("permits.csv", "permits.xlsx", "permits.pdf"):
        assert server.client.get(f"/demo/data/{name}").status_code == 200, name
    assert server.client.get("/demo/data").status_code == 200
    with zipfile.ZipFile(io.BytesIO(server.client.get("/demo/data/multi.zip").content)) as archive:
        assert "permits-2026.csv" in archive.namelist()


# ---------------------------------------------------------------- what the break-it checks found missing

def rows_csv(count: int) -> bytes:
    """`count` rows, ten per city over thirteen cities, so the results run past one page of 50."""
    cities = ["Irbid", "Amman", "Zarqa", "Aqaba", "Salt", "Jerash", "Madaba", "Karak", "Mafraq", "Ajloun", "Tafilah", "Maan",
              "Ramtha"]
    lines = ["number,city,amount"] + [f"{n},{cities[(n - 1) % len(cities)]},{n * 10}" for n in range(1, count + 1)]
    return ("\r\n".join(lines) + "\r\n").encode()


def save_the_long_scraper(page, name: str):
    data_file_mode(page)
    send_file(page, f"{name}.csv", rows_csv(130))
    page.get_by_role("button", name="Save and run").click()
    run_to_the_end(page)
    page.get_by_text("Rows 1 to 50 of 130").wait_for()


def on_the_second_page(page):
    page.get_by_role("button", name="Next").click()
    page.get_by_text("Rows 51 to 100 of 130").wait_for()
    assert column_values(page, "number")[0] == "51"


def test_rows_run_to_more_than_one_page_and_next_and_previous_move_between_them(screen):
    page, _ = screen
    save_the_long_scraper(page, "ui-pages")
    assert column_values(page, "number")[:2] == ["1", "2"] and len(column_values(page, "number")) == 50
    assert page.get_by_role("button", name="Previous").is_disabled()
    on_the_second_page(page)
    page.get_by_role("button", name="Next").click()
    page.get_by_text("Rows 101 to 130 of 130").wait_for()
    assert len(column_values(page, "number")) == 30 and page.get_by_role("button", name="Next").is_disabled()
    page.get_by_role("button", name="Previous").click()
    page.get_by_text("Rows 51 to 100 of 130").wait_for()


def test_a_sort_a_search_or_a_filter_starts_again_from_the_first_page(screen):
    page, _ = screen
    save_the_long_scraper(page, "ui-first-page")
    on_the_second_page(page)
    apply_view(page, sort="amount", numeric=True)  # a sort
    page.get_by_text("Rows 1 to 50 of 130").wait_for()
    assert column_values(page, "amount")[0] == "10"
    page.reload()
    page.get_by_text("Rows 1 to 50 of 130").wait_for()
    on_the_second_page(page)
    page.get_by_placeholder("Search these rows").fill("Irbid")  # a search
    page.get_by_text("Rows 1 to 10 of 10").wait_for()
    assert set(column_values(page, "city")) == {"Irbid"}
    page.reload()
    page.get_by_text("Rows 1 to 50 of 130").wait_for()
    on_the_second_page(page)
    apply_view(page, field="city", match="equals", value="Irbid")  # a filter
    page.get_by_text("Rows 1 to 10 of 10").wait_for()
    assert set(column_values(page, "city")) == {"Irbid"}


def test_the_filter_value_box_is_there_only_while_the_condition_needs_one(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-form")
    page.get_by_text("Filter, sort and display", exact=True).click()
    value = page.get_by_label("Filter value")
    expect(value).to_be_disabled()  # no column chosen yet
    page.get_by_label("Filter column").select_option("owner")
    expect(value).to_be_enabled()
    page.get_by_label("Condition").select_option("present")
    expect(value).to_be_disabled()
    with page.expect_response(lambda r: "/items" in r.url and "match=present" in r.url):
        page.get_by_text("Apply view", exact=True).click()
    page.get_by_text("Rows 1 to 8 of 8").wait_for()
    # a condition that needs a value gets the box back, and Apply view uses what was typed
    page.get_by_label("Filter column").select_option("status")
    page.get_by_label("Condition").select_option("contains")
    expect(value).to_be_enabled()
    value.fill("Open")
    with page.expect_response(lambda r: "/items" in r.url and "value=Open" in r.url):
        page.get_by_text("Apply view", exact=True).click()
    assert set(column_values(page, "status")) == {"Open"}
    # "Empty" needs no value either, and no owner is empty
    page.get_by_label("Filter column").select_option("owner")
    page.get_by_label("Condition").select_option("empty")
    expect(value).to_be_disabled()
    with page.expect_response(lambda r: "/items" in r.url and "match=empty" in r.url and "value=&" in r.url + "&"):
        page.get_by_text("Apply view", exact=True).click()
    page.get_by_text("No rows match your search.").wait_for()


def test_no_more_filters_can_be_added_than_the_server_accepts(screen):
    """The filters that choose which rows of a file are kept (the results have one view filter, not a list)."""
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-ten.csv", practice.csv_bytes())
    for at in range(itemquery.MAX_CONDITIONS):
        assert page.get_by_role("button", name="Add a filter").is_enabled(), f"the button was off before filter {at + 1}"
        page.get_by_role("button", name="Add a filter").click()
        expect(page.get_by_label(f"Filter {at + 1}: column")).to_be_visible()
    assert page.get_by_role("button", name="Add a filter").is_disabled()
    page.get_by_role("button", name="Remove filter 1", exact=True).click()
    expect(page.get_by_role("button", name="Add a filter")).to_be_enabled()


def test_a_view_the_server_refuses_is_explained_where_the_rows_would_be_and_can_be_undone(screen):
    page, _ = screen
    save_the_irbid_scraper(page, "ui-refused")

    def refuse(route):
        if "field=status" in route.request.url:
            route.fulfill(status=422, json={"detail": "Choose a column from this run."})
        else:
            route.continue_()

    page.route("**/api/runs/*/items*", refuse)
    apply_view(page, field="status", match="equals", value="Open")
    alert = page.locator("#view").get_by_role("alert").filter(has_text="Choose a column from this run.")
    expect(alert).to_be_visible()
    assert page.locator("tbody tr").count() == 0  # the old rows are not left on screen beside an error about them
    assert page.get_by_text("Loading rows…").count() == 0
    page.get_by_role("button", name="Reset view").click()
    page.get_by_text("Rows 1 to 8 of 8").wait_for()
    expect(alert).to_have_count(0)


def test_the_answer_area_stays_clean_when_the_server_leaves_optional_parts_out(screen):
    page, _ = screen
    data_file_mode(page)

    def sparse(route):
        response = route.fetch()
        body = response.json()
        body["warning"] = None
        for key in ("notes", "chain", "estimated_rows"):
            body.pop(key, None)
        route.fulfill(response=response, json=body)

    page.route("**/api/files/inspect", sparse)
    send_file(page, "ui-sparse.csv", practice.csv_bytes())
    text = page.locator(".file-found").locator("xpath=..").inner_text()
    assert "ui-sparse.csv" in text and not re.search(r"\b(null|undefined|false|NaN)\b", text), text


def test_looking_again_puts_the_cursor_back_where_it_was_inside_a_text_box(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-caret.csv", practice.csv_bytes())
    box = page.get_by_label("Text encoding")
    box.evaluate("node => node.setAttribute('data-before', '1')")
    with page.expect_response(lambda r: r.url.endswith("/api/files/inspect")):
        box.click()
        page.keyboard.type("utf-8")
        page.keyboard.press("Home")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
    expect(page.locator("[data-before]")).to_have_count(0)  # the options were drawn again, as new boxes
    assert page.evaluate("document.activeElement.value") == "utf-8"
    assert page.evaluate("[document.activeElement.selectionStart, document.activeElement.selectionEnd]") == [2, 2]


def test_compare_runs_by_offers_the_columns_the_file_keeps_under_the_names_it_gives_them(screen):
    page, _ = screen
    data_file_mode(page)
    send_file(page, "ui-compare.csv", practice.csv_bytes())
    choices = lambda: [node.inner_text() for node in page.get_by_label("Compare runs by").locator("option").all()]
    assert choices()[0] == "Choose automatically" and "permit_id" in choices() and "note" in choices()
    page.get_by_label("Keep note").uncheck()
    assert "note" not in choices() and "permit_id" in choices()
    page.get_by_label("Name of the column value").fill("amount")
    page.get_by_label("Name of the column value").press("Tab")
    assert "amount" in choices() and "value" not in choices()
    page.get_by_label("Compare runs by").select_option("permit_id")
    with page.expect_request(lambda r: r.url.endswith("/api/scrapers") and r.method == "POST") as saved:
        page.get_by_role("button", name="Save and run").click()
    assert saved.value.post_data_json["key_field"] == "permit_id"
