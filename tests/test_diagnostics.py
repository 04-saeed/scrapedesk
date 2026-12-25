import json

import pytest
from playwright.sync_api import expect, sync_playwright

from app import diagnostics


@pytest.mark.parametrize("message, expected", [
    ("HTTP 401", "Access denied"), ("HTTP 429", "Request rate limited"),
    ("robots.txt", "Restricted by robots.txt"), ("certificate", "TLS verification failed"),
    ("nothing matched", "No matching elements"), ("next page", "Pagination stopped"),
])
def test_allowlisted_report(message, expected):
    run = dict(id=1, status="failed", pages=1, items=0, message=message + " secret-value",
               config={"name": "secret-value", "mode": "secret-value", "api_headers": {"X": "secret-value"}})
    report = diagnostics.report(run, {"origin": "secret-value", "bytes": 20, "seconds": "secret-value"})
    assert report["diagnosis"][0] == expected
    assert report["metrics"] == {"bytes": 20}
    assert "secret-value" not in json.dumps(report)


def test_restriction_download(server):
    settings = {"start_url": server.url + "/demo/private", "item_selector": "article",
                "fields": [{"name": "title", "selector": "h3"}]}
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + f"/#/run/{run['id']}")
            expect(page.get_by_role("heading", name="Restricted by robots.txt")).to_be_visible()
            with page.expect_download() as event:
                page.get_by_role("link", name="Download diagnostics").click()
            content = event.value.path().read_text(encoding="utf8")
            assert server.url not in content and "/demo/private" not in content
            assert json.loads(content)["diagnosis"] == run["diagnosis"]
        finally:
            browser.close()


@pytest.mark.parametrize("message, expected", [
    ("This address gives a web page, not a data file. Choose one of the files it offers.",
     "This address is a web page, not a file"),
    ("This PDF is protected with a password. ScrapeDesk can't read it. Remove the protection.",
     "The file is password protected"),
    ("This file is password-protected. ScrapeDesk can't read protected files; save an unprotected copy.",
     "The file is password protected"),
    ("The pages of this PDF are pictures (a scan), so there is no text to read. Choose 'text lines'.",
     "The pages are scans and need OCR"),
    ("A part of this file expands more than 250 times (MAX_COMPRESSION_RATIO): it looks like a zip bomb. "
     "ScrapeDesk did not read it.", "The file was refused as unsafe"),
    # a count in the message must not be read as an HTTP status
    ("This ZIP lists 5,401 files, more than the limit of 5,000 (MAX_ARCHIVE_MEMBERS). ScrapeDesk did not open it.",
     "The file was refused as unsafe"),
    ("The file is bigger than the limit of 300 MB (MAX_DOWNLOAD_MB in the .env file). It was not downloaded.",
     "The file is over a size limit"),
    ("The import ran for more than 1 hour (MAX_IMPORT_SECONDS in the .env file), so it was stopped.",
     "The file is over a size limit"),
    ("Old Excel files (.xls) can't be read. Open the file in Excel, choose Save As, and save it as .xlsx.",
     "This kind of file is not supported"),
    ("ScrapeDesk doesn't recognise this file. It reads CSV, TSV, Excel (.xlsx), JSON, XML, PDF and ZIP files.",
     "This kind of file is not supported"),
    ("The file no longer has the column(s) city. Open the scraper, preview the file again and choose its columns.",
     "The chosen columns no longer fit the file"),
    ("The uploaded file is no longer there. Upload it again.", "The uploaded file is gone"),
    ("The file was read, but your filters removed every row.", "No usable rows were found in the file"),
    ("The file has no rows in it.", "No usable rows were found in the file"),
    ("No table was found in the pages of this PDF.", "No usable rows were found in the file"),
    ("This isn't valid JSON (Expecting value: line 1 column 1).", "The file could not be read"),
    ("The site refused the request (error 403). If the file needs a login or a key, use the login helper.",
     "Access denied"),
    ("The server answered 'too many requests' (error 429). Wait a while and try again.", "Request rate limited"),
    ("The site's robots.txt could not be read (timed out), so ScrapeDesk can't tell whether it may fetch this file.",
     "Restricted by robots.txt"),
    ("The server took too long to answer.", "The file could not be imported"),
])
def test_a_data_file_that_fails_is_explained_in_fixed_words(message, expected):
    run = dict(id=1, status="failed", pages=1, items=0, message=message, config={"mode": "file"})
    assert diagnostics.guidance(run)[0] == expected
    assert diagnostics.guidance({**run, "config": {"mode": "http"}})[0] != "The file could not be imported"


def test_a_data_file_report_names_its_engine_and_carries_no_message():
    run = dict(id=3, status="failed", pages=1, items=0, message="secret-value has no rows", config={"mode": "file"})
    report = diagnostics.report(run, None)
    assert report["engine"] == "file" and report["diagnosis"][0] == "No usable rows were found in the file"
    assert "secret-value" not in json.dumps(report)


def test_a_run_pointed_at_a_page_of_downloads_says_so_and_the_report_hides_the_address(server):
    saved = server.client.post("/api/scrapers", json={"name": "diagnose a page", "mode": "file",
                                                      "start_url": server.url + "/demo/data"})
    assert saved.status_code == 201, saved.text
    run = server.run_to_end(saved.json()["id"])
    try:
        assert run["status"] == "failed" and "web page" in run["message"]
        assert run["diagnosis"][0] == "This address is a web page, not a file"
        assert "official API" in run["diagnosis"][2]
        report = server.client.get(f"/api/runs/{run['id']}/diagnostics")
        assert report.status_code == 200 and json.loads(report.text)["engine"] == "file"
        assert server.url not in report.text
    finally:
        server.client.delete(f"/api/scrapers/{saved.json()['id']}")


@pytest.mark.parametrize("status, message", [("blocked", "The site refused access"), ("failed", "robots.txt disallows this page")])
def test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source(status, message):
    run = dict(id=1, status=status, pages=1, items=0, message=message, config={"name": "x", "mode": "http"})
    what, why, advice = diagnostics.report(run, {})["diagnosis"]
    assert "official API" in advice or "authorized API" in advice
    assert "dataset" in advice
    assert "another authorized source" in advice
    assert "bypass" not in advice.lower() and "proxy" not in advice.lower(), "the advice never suggests getting around the restriction"


@pytest.mark.parametrize("status, message, mode, title", [
    ("waiting_verification", "", "http", "Manual verification requested"),
    ("waiting_auth", "", "browser", "Sign-in needed"),
    ("failed", "The session expired. Sign in again.", "browser", "Sign-in needed"),
    ("failed", "The proxy refused the connection.", "http", "Proxy unavailable"),
    ("blocked", "The site answered with a challenge page.", "http", "Site refused access"),
    ("interrupted", "The worker exited unexpectedly.", "http", "Run interrupted"),
    ("failed", "something nobody planned for", "http", "Run ended early"),
    ("failed", "nothing matched in the answer", "api", "No matching records"),
    ("partial", "nothing matched", "http", "No matching elements"),
])
def test_every_state_that_needs_attention_has_a_three_part_answer(status, message, mode, title):
    """What happened, why it may have happened, and what to do next - in plain sentences with no address in them."""
    run = dict(id=1, status=status, pages=0, items=0, message=message, config={"mode": mode})
    answer = diagnostics.guidance(run)
    assert answer[0] == title and len(answer) == 3
    assert all(isinstance(part, str) and part.strip() for part in answer)
    assert answer[1].endswith(".") and answer[2].endswith("."), answer
    assert "://" not in " ".join(answer)


@pytest.mark.parametrize("status", ["queued", "running", "completed", "paused", "stopped"])
def test_a_run_that_needs_nothing_gets_no_warning(status):
    run = dict(id=1, status=status, pages=1, items=3, message="", config={"mode": "http"})
    assert diagnostics.guidance(run) is None
