"""File and dataset imports end to end: the real app, real worker processes, the practice open-data portal (/demo/data).

Uploads, previews, runs, sorting and filtering, exports, deleting, and what is refused (robots.txt, a private address, a
wrong login, an oversized or booby-trapped file). Everything runs on this computer against the practice site; nothing here
is a live website, and nothing here was tried on Windows."""

import csv
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid

import httpx
import pytest
from conftest import ROOT, Server, free_port
from filesupport import remove_file_scrapers_and_uploads
from openpyxl import load_workbook

from app.demo import datafiles as practice
from app.files import pdffile
from app.vault import MARKER

KEY = "demo-secret-key"  # the practice site's own pretend key (it is public, in the user guide)


def practice_url(server, name: str) -> str:
    return f"{server.url}/demo/data/{name}"


def portal_url(server) -> str:
    return f"{server.url}/demo/data"


def upload(server, content: bytes, name: str, expect: int = 201, content_type: str = "application/octet-stream"):
    response = server.client.post("/api/files/upload", params={"name": name}, content=content,
                                  headers={"Content-Type": content_type})
    assert response.status_code == expect, response.text
    return response.json()


def file_scraper(server, expect: int = 201, **settings):
    body = {"name": f"file {uuid.uuid4().hex[:6]}", "mode": "file", **settings}
    response = server.client.post("/api/scrapers", json=body)
    assert response.status_code == expect, response.text
    return response.json()["id"] if expect == 201 else response


def rows_of(server, run: dict, **params) -> dict:
    response = server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 500, **params})
    assert response.status_code == 200, response.text
    return response.json()


def inspect(server, expect: int = 200, **settings) -> dict:
    response = server.client.post("/api/files/inspect", json=settings)
    assert response.status_code == expect, response.text
    return response.json()


def message_of(answer: dict) -> str:
    return answer["error"]["message"]


@pytest.fixture
def clean_files(server):
    """Uploads and file scrapers made by a test are removed before it (another module may have left some on the server
    that the whole test session shares) and after it."""
    remove_file_scrapers_and_uploads(server)
    yield
    remove_file_scrapers_and_uploads(server)


pytestmark = pytest.mark.usefixtures("clean_files")


# ---------------------------------------------------------------- uploading, listing, previewing, deleting

def test_a_file_is_uploaded_listed_previewed_and_deleted(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv", content_type="text/csv")
    assert sent["name"] == "permits.csv" and sent["size"] == len(practice.csv_bytes())
    assert sent["kind"] == "csv" and sent["kind_label"].startswith("Delimited text") and len(sent["id"]) == 32
    listed = server.client.get("/api/files").json()
    assert [(f["id"], f["name"], f["used_by"], f["present"]) for f in listed] == [(sent["id"], "permits.csv", [], True)]
    preview = inspect(server, file_id=sent["id"])
    assert preview["ok"] and preview["kind"] == "csv" and preview["source"]["name"] == "permits.csv"
    names = [column["name"] for column in preview["columns"]]
    assert names == ["permit_id", "address", "city", "zip", "owner", "value", "issued", "status", "note"]
    assert preview["rows"][0][0] == "P-0001" and preview["rows"][0][3] == "00037"  # the zip code keeps its zero
    assert server.client.delete(f"/api/files/{sent['id']}").status_code == 204
    assert server.client.get("/api/files").json() == []
    assert server.client.delete(f"/api/files/{sent['id']}").status_code == 404


def test_the_kind_of_a_file_comes_from_what_is_inside_not_from_its_name(server):
    named_wrongly = {"report.txt": practice.xlsx_bytes(), "data.xlsx": practice.csv_bytes(), "data.pdf": practice.json_bytes(),
                     "export": practice.zip_bytes(), "notes.csv": practice.pdf_bytes()}
    kinds = {name: upload(server, content, name)["kind"] for name, content in named_wrongly.items()}
    assert kinds == {"report.txt": "xlsx", "data.xlsx": "csv", "data.pdf": "json", "export": "zip", "notes.csv": "pdf"}


@pytest.mark.parametrize("name, content, said", [
    ("page.html", b"<html><body><table><tr><td>1</td></tr></table></body></html>", "web page"),
    ("photo.png", b"\x89PNG\r\n\x1a\n" + bytes(200), ""),
    ("program.exe", b"MZ\x90\x00" + bytes(300), ""),
])
def test_a_file_that_is_not_data_is_refused_and_not_kept(server, name, content, said):
    uploads = server.database.parent / "uploads"
    before = sorted(path.name for path in uploads.glob("*")) if uploads.exists() else []
    refused = upload(server, content, name, expect=415)
    assert said in refused["detail"] and refused["detail"]
    assert server.client.get("/api/files").json() == []
    assert (sorted(path.name for path in uploads.glob("*")) if uploads.exists() else []) == before, "nothing is left on disk"


def test_an_empty_upload_is_refused(server):
    assert "empty" in upload(server, b"", "empty.csv", expect=422)["detail"].lower()


def test_names_that_try_to_escape_the_folder_are_only_labels(server):
    sent = upload(server, practice.csv_bytes(), "../../../etc/passwd.csv")
    assert "/" not in sent["name"] and "\\" not in sent["name"] and ".." not in sent["name"]
    on_disk = [path.name for path in (server.database.parent / "uploads").glob("*")]
    assert sent["id"] in on_disk and len(sent["id"]) == 32


def test_only_a_file_this_app_stored_can_be_deleted_or_read(server):
    for bad in ("..", "0" * 32, "../scrapedesk.db", "not-an-id"):
        assert server.client.delete(f"/api/files/{bad}").status_code in (404, 405)
        assert server.client.post("/api/files/inspect", json={"file_id": bad}).status_code == 422
    assert server.database.exists()


# ---------------------------------------------------------------- a scraper that reads an uploaded file

def run_file(server, **settings) -> dict:
    return server.run_to_end(file_scraper(server, **settings))


def test_a_file_scraper_runs_and_its_rows_can_be_searched_sorted_and_filtered(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    run = run_file(server, file_id=sent["id"])
    assert run["status"] == "completed" and run["items"] == 40, run
    assert run["message"].startswith("Read 40 rows; saved 40.")
    everything = rows_of(server, run)
    assert everything["total"] == 40 and everything["columns"][-2:] == ["source_url", "scraped_at"]
    assert everything["columns"][:3] == ["permit_id", "address", "city"]
    assert everything["rows"][0]["owner"] == "أحمد علي"

    # the dataset explorer treats a file's rows like any other run's: it sorts what is written, so as text 962 comes
    # after 5500
    text_order = rows_of(server, run, sort="value", direction="desc", limit=1)["rows"][0]["value"]
    assert text_order == "962.50"
    # with "Sort numbers by value" on, 5,500.00 is the biggest and 137.50 the smallest
    by_value = rows_of(server, run, sort="value", direction="desc", numeric="true", limit=1)["rows"][0]["value"]
    assert by_value == "5,500.00"
    assert rows_of(server, run, sort="value", numeric="true", limit=1)["rows"][0]["value"] == "137.50"
    narrowed = rows_of(server, run, field="status", match="equals", value="Open", sort="value")
    assert 0 < narrowed["total"] < 40 and narrowed["total"] == len(narrowed["rows"])
    assert all(row["status"] == "Open" for row in narrowed["rows"])
    assert [row["value"] for row in narrowed["rows"]] == sorted((row["value"] for row in narrowed["rows"]), key=str.lower)
    assert rows_of(server, run, q="Irbid")["total"] == len([r for r in everything["rows"] if "Irbid" in json.dumps(r)])


def test_the_explorer_checks_what_it_is_asked_for_on_a_files_rows(server):
    run = run_file(server, file_id=upload(server, practice.csv_bytes(), "permits.csv")["id"])
    url = f"/api/runs/{run['id']}/items"
    assert server.client.get(url, params={"sort": "nope"}).status_code == 422
    assert server.client.get(url, params={"field": "nope", "value": "x"}).status_code == 422
    assert server.client.get(url, params={"value": "x"}).status_code == 422  # a value, but no column to look in
    for hostile in ("city; DROP TABLE items", "city') OR 1=1 --", "json_extract"):
        assert server.client.get(url, params={"sort": hostile}).status_code == 422
        assert server.client.get(url, params={"field": hostile, "value": "x"}).status_code == 422
    injected = {"field": "city", "match": "equals", "value": "x' OR '1'='1"}
    assert server.client.get(url, params=injected).json()["total"] == 0


def test_the_export_follows_the_explorer_in_every_format(server):
    run = run_file(server, file_id=upload(server, practice.csv_bytes(), "permits.csv")["id"])
    params = {"field": "city", "match": "equals", "value": "Amman", "sort": "value", "direction": "desc"}
    expected = rows_of(server, run, **params)["rows"]
    assert 0 < len(expected) < 40

    as_csv = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv", **params})
    assert as_csv.status_code == 200 and "attachment" in as_csv.headers["content-disposition"]
    table = list(csv.DictReader(io.StringIO(as_csv.content.decode("utf-8-sig"))))
    assert [row["permit_id"] for row in table] == [row["permit_id"] for row in expected]
    assert list(table[0])[:3] == ["permit_id", "address", "city"] and table[0]["zip"] == expected[0]["zip"]

    as_json = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "json", **params}).json()
    assert [row["permit_id"] for row in as_json] == [row["permit_id"] for row in expected]

    book = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "xlsx", **params}).content
    sheet = load_workbook(io.BytesIO(book)).active
    assert sheet.max_row == len(expected) + 1
    assert [cell.value for cell in sheet[1]][:3] == ["permit_id", "address", "city"]
    assert [sheet.cell(row=2 + n, column=1).value for n in range(len(expected))] == [r["permit_id"] for r in expected]

    everything = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"}).content.decode("utf-8-sig")
    assert len(list(csv.DictReader(io.StringIO(everything)))) == 40


def test_a_formula_looking_cell_is_never_a_live_formula_in_an_export(server):
    run = run_file(server, file_id=upload(server, practice.csv_bytes(), "permits.csv")["id"])
    sheet = load_workbook(io.BytesIO(server.client.get(f"/api/runs/{run['id']}/export", params={"format": "xlsx"}).content)).active
    cells = [cell for row in sheet.iter_rows(min_row=2) for cell in row if isinstance(cell.value, str) and "SUM(" in cell.value]
    assert len(cells) == 1 and cells[0].data_type == "s", "stored as text: Excel shows it and never runs it"
    as_csv = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"}).content.decode("utf-8-sig")
    assert "'=SUM(A1:A9)" in as_csv and ",=SUM(A1:A9)" not in as_csv, "a CSV marks it so a spreadsheet shows it as text"


def test_the_columns_a_person_keeps_and_renames_decide_the_results(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    run = run_file(server, file_id=sent["id"], file_columns=[
        {"source": "permit_id", "name": "ID"}, {"source": "city", "name": "Town"}, {"source": "status", "name": "State"},
        {"source": "note", "name": "note", "include": False}],
        file_filters=[{"column": "State", "op": "equals", "value": "Pending"}], file_dedupe="key", file_dedupe_keys=["Town"])
    answer = rows_of(server, run)
    assert answer["columns"] == ["ID", "Town", "State", "source_url", "scraped_at"]
    towns = [row["Town"] for row in answer["rows"]]
    assert len(towns) == len(set(towns)) and run["items"] == len(towns) > 0  # one pending permit per town
    assert {row["State"] for row in answer["rows"]} == {"Pending"}


def test_the_preview_shows_what_would_be_kept(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    settings = {"name": "p", "mode": "file", "file_id": sent["id"],
                "file_columns": [{"source": "permit_id", "name": "ID"}, {"source": "status", "name": "State"}],
                "file_filters": [{"column": "State", "op": "equals", "value": "Open"}]}
    answer = server.client.post("/api/preview", json=settings)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["previewed"] == 40 and 0 < body["count"] < 40 and body["detail_preview_limit"] == 0
    assert all(set(row) == {"ID", "State"} and row["State"] == "Open" for row in body["rows"])
    assert body["file"]["kind"] == "csv" and body["file"]["name"] == "permits.csv"


def test_a_preview_or_scraper_with_a_choice_that_does_not_fit_says_what_is_wrong(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    base = {"name": "p", "mode": "file", "file_id": sent["id"]}
    missing = server.client.post("/api/preview", json={**base, "file_columns": [{"source": "no_such_column", "name": "x"}]})
    assert missing.status_code == 422 and "no_such_column" in missing.text
    wrong_filter = server.client.post("/api/preview", json={**base, "file_filters": [{"column": "nope", "op": "equals", "value": "1"}]})
    assert wrong_filter.status_code == 422 and "nope" in wrong_filter.text
    for settings, said in [({"file_id": ""}, "Upload a file"), ({"start_url": "https://example.com/x.csv"}, "not both"),
                           ({"file_dedupe": "key"}, "identify a duplicate"),
                           ({"file_columns": [{"source": "a", "name": "a", "include": False}]}, "Keep at least one")]:
        refused = server.client.post("/api/scrapers", json={**base, **settings})
        assert refused.status_code == 422 and said in refused.text, (settings, refused.text)


def test_a_scraper_cannot_be_saved_for_a_file_that_is_not_there(server):
    refused = file_scraper(server, expect=422, file_id="0" * 32)
    assert "no longer there" in refused.text or "Upload it again" in refused.text


def test_a_file_in_use_is_kept_until_its_scrapers_are_removed(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    scraper_id = file_scraper(server, name="Permit importer", file_id=sent["id"])
    in_use = server.client.get("/api/files").json()[0]["used_by"]
    assert [entry["name"] for entry in in_use] == ["Permit importer"]
    refused = server.client.delete(f"/api/files/{sent['id']}")
    assert refused.status_code == 409 and "Permit importer" in refused.text
    assert server.client.get("/api/files/inspect").status_code in (404, 405)
    assert server.client.post("/api/files/inspect", json={"file_id": sent["id"]}).json()["ok"], "it is still there"
    assert server.client.delete(f"/api/scrapers/{scraper_id}").status_code == 204
    assert server.client.delete(f"/api/files/{sent['id']}").status_code == 204


def test_runs_of_a_file_scraper_are_compared_by_the_column_that_identifies_a_row(server):
    first = upload(server, b"id,city,value\n1,Amman,10\n2,Irbid,20\n3,Zarqa,30\n", "week1.csv")
    scraper_id = file_scraper(server, file_id=first["id"], file_dedupe="key", file_dedupe_keys=["id"], key_field="id")
    before = server.run_to_end(scraper_id)
    assert before["items"] == 3
    unchanged = server.run_to_end(scraper_id)
    assert server.client.get(f"/api/runs/{unchanged['id']}/changes").json()["counts"] == {"added": 0, "removed": 0, "changed": 0}

    second = upload(server, b"id,city,value\n1,Amman,10\n2,Irbid,25\n4,Aqaba,40\n", "week2.csv")
    saved = server.client.get(f"/api/scrapers/{scraper_id}").json()["config"]
    assert server.client.put(f"/api/scrapers/{scraper_id}", json={**saved, "file_id": second["id"]}).status_code == 200
    after = server.run_to_end(scraper_id)
    changes = server.client.get(f"/api/runs/{after['id']}/changes").json()
    assert changes["counts"] == {"added": 1, "removed": 1, "changed": 1}, changes
    assert changes["added"][0]["city"] == "Aqaba" and changes["removed"][0]["city"] == "Zarqa"
    assert changes["changed"][0]["key"] == "2" and changes["changed"][0]["changes"]["value"] == {"old": "20", "new": "25"}


def test_runs_of_a_file_scraper_are_not_compared_by_page_fields_left_over_in_its_settings(server):
    """The dashboard sends the page-field rows it had before "Data file" was chosen (a "title" row, say). They mean nothing
    to a file, so the comparison must use the file's own first column and not a column that is not there."""
    first = upload(server, b"id,city\n1,Amman\n2,Irbid\n3,Zarqa\n", "left-over-1.csv")
    leftover = [{"name": "title", "selector": "h1", "type": "text"}]
    scraper_id = file_scraper(server, file_id=first["id"], fields=leftover)
    before = server.run_to_end(scraper_id)
    second = upload(server, b"id,city\n2,Irbid\n3,Zarqa\n4,Aqaba\n", "left-over-2.csv")
    saved = server.client.get(f"/api/scrapers/{scraper_id}").json()["config"]
    assert server.client.put(f"/api/scrapers/{scraper_id}", json={**saved, "file_id": second["id"]}).status_code == 200
    after = server.run_to_end(scraper_id)
    changes = server.client.get(f"/api/runs/{after['id']}/changes").json()
    assert changes["previous_run"] == before["id"] and changes["key_field"] == "id", changes
    assert changes["counts"] == {"added": 1, "removed": 1, "changed": 0}
    assert changes["added"][0]["id"] == "4" and changes["removed"][0]["id"] == "1"


def test_a_scraper_whose_upload_has_vanished_says_so_and_its_run_fails_clearly(server):
    sent = upload(server, b"id,city\n1,Amman\n", "vanishing.csv")
    scraper_id = file_scraper(server, file_id=sent["id"])
    assert server.client.get(f"/api/scrapers/{scraper_id}").json()["source_label"] == "Uploaded file: vanishing.csv"
    with server.connect() as database:  # what the person can't do (the app refuses to delete a file in use)
        database.execute("DELETE FROM files WHERE id = ?", (sent["id"],))
    assert server.client.get(f"/api/scrapers/{scraper_id}").json()["source_label"] == "An uploaded file that has been removed"
    assert server.client.post("/api/files/inspect", json={"file_id": sent["id"]}).status_code == 422
    run = server.run_to_end(scraper_id)
    assert run["status"] == "failed" and run["items"] == 0 and "no longer there" in run["message"], run
    assert run["source_label"] == "An uploaded file that has been removed"


def test_a_file_scraper_shows_up_in_the_lists_of_scrapers_and_runs(server):
    sent = upload(server, practice.csv_bytes(), "permits.csv")
    scraper_id = file_scraper(server, name="Listed file scraper", file_id=sent["id"])
    run = server.run_to_end(scraper_id)
    scrapers = {s["id"]: s for s in server.client.get("/api/scrapers").json()}
    assert scrapers[scraper_id]["config"]["mode"] == "file" and scrapers[scraper_id]["config"]["start_url"] == ""
    assert run["id"] in [r["id"] for r in server.client.get("/api/runs", params={"scraper_id": scraper_id}).json()]
    assert server.client.get("/api/stats").status_code == 200
    assert "Read 40 rows" in server.client.get(f"/api/runs/{run['id']}").json()["message"]


# ---------------------------------------------------------------- every format from the practice portal

PORTAL_FORMATS = ["permits.csv", "permits.tsv", "permits-latin1.csv", "permits-arabic.csv", "permits.xlsx", "permits.json",
                  "permits.jsonl", "permits.xml", "permits.zip", "permits.csv.gz", "get?id=7"]


@pytest.mark.parametrize("name", PORTAL_FORMATS)
def test_every_kind_of_practice_file_is_read_from_its_web_address(server, name):
    answer = inspect(server, start_url=practice_url(server, name))
    assert answer["ok"], answer
    columns = [column["name"] for column in answer["columns"]]
    assert answer["rows"][0][0] == "P-0001" and len(answer["rows"]) == 40
    assert answer["source"]["url"].endswith(name) and answer["source"]["size"] > 0
    owners = {"permits-latin1.csv": practice.OWNERS_LATIN, "permits-arabic.csv": practice.OWNERS_ARABIC}.get(name, practice.OWNERS_MIXED)
    expected = [row["owner"] for row in practice.permits(40, owners)]
    assert [row[columns.index("owner")] for row in answer["rows"]] == expected  # every name arrives intact, whatever the encoding


def test_a_remote_file_is_imported_by_a_run_and_remembers_where_it_came_from(server):
    run = run_file(server, start_url=practice_url(server, "permits.xlsx"), file_sheet="Permits")
    assert run["status"] == "completed" and run["items"] == 40, run
    row = rows_of(server, run)["rows"][0]
    assert row["source_url"] == practice_url(server, "permits.xlsx") and row["permit_id"] == "P-0001"


def test_a_pdf_report_is_read_as_a_table_across_its_pages(server):
    answer = inspect(server, start_url=practice_url(server, "permits.pdf"))
    assert answer["ok"] and answer["kind"] == "pdf" and len(answer["rows"]) == 50  # a preview shows the first 50 rows
    assert [column["name"] for column in answer["columns"]] == ["Permit", "Address", "City", "Value", "Status"]
    assert answer["layout"]["pages"] == 3 and answer["layout"]["mode"] == "tables"
    run = run_file(server, start_url=practice_url(server, "permits.pdf"))
    assert run["status"] == "completed" and run["items"] == 100, run
    rows = rows_of(server, run)["rows"]
    assert rows[0]["Permit"] == "P-0001" and rows[-1]["Permit"] == "P-0100"
    assert "Permit" not in {row["Permit"] for row in rows}, "the header repeated on each page is not a row"


def test_a_zip_with_several_files_asks_which_one_and_then_reads_it(server):
    asked = inspect(server, start_url=practice_url(server, "multi.zip"))
    assert asked["ok"] is False and asked["needs_member"] is True
    shown = {member["name"]: member for member in asked["members"]}
    assert shown["permits-2026.csv"]["usable"] and shown["__MACOSX/._permits-2026.csv"]["noise"]
    chosen = inspect(server, start_url=practice_url(server, "multi.zip"), file_member="permits-2025.csv")
    assert chosen["ok"] and chosen["rows"][0][0].startswith("P-")
    run = run_file(server, start_url=practice_url(server, "multi.zip"), file_member="permits-2026.csv")
    assert run["status"] == "completed" and run["items"] == 40
    wrong = inspect(server, start_url=practice_url(server, "multi.zip"), file_member="permits-1999.csv")
    assert wrong["ok"] is False and "permits-1999.csv" in message_of(wrong)


def test_a_download_page_offers_its_data_files(server):
    page = inspect(server, start_url=portal_url(server))
    assert page["ok"] is False and page["page"] is True
    links = {link["label"]: link for link in page["links"]}
    assert links["Permits (CSV)"]["kind"] == "csv" and links["Permits (CSV)"]["source"] == "dataset description"
    assert links["Permits workbook"]["kind"] == "xlsx" and links["Permits report (PDF)"]["kind"] == "pdf"
    assert all(link["url"].startswith(server.url) for link in page["links"])
    followed = inspect(server, start_url=links["Permits (CSV)"]["url"])
    assert followed["ok"] and followed["kind"] == "csv"
    assert inspect(server, start_url=portal_url(server) + "/")["page"] is True, "the address with a closing slash is the same page"


def test_a_scraper_pointed_at_a_download_page_fails_clearly_instead_of_guessing(server):
    run = run_file(server, start_url=portal_url(server))
    assert run["status"] == "failed" and "web page" in run["message"].lower() and run["items"] == 0, run


def test_the_choices_for_a_workbook_are_offered_and_hidden_sheets_are_marked(server):
    answer = inspect(server, start_url=practice_url(server, "permits.xlsx"))
    sheets = {sheet["name"]: sheet for sheet in answer["sheets"]}
    assert [sheet["state"] for sheet in answer["sheets"]] == ["visible", "visible", "hidden"]
    assert set(sheets) == {"Permits", "Notes", "Hidden"} and answer["sheet"] == "Permits"
    notes = inspect(server, start_url=practice_url(server, "permits.xlsx"), file_sheet="Notes")
    assert notes["ok"] and notes["sheet"] == "Notes" and notes["rows"] != answer["rows"]
    missing = inspect(server, start_url=practice_url(server, "permits.xlsx"), file_sheet="Nope")
    assert missing["ok"] is False and "Nope" in message_of(missing)


# ---------------------------------------------------------------- what is refused

def test_a_file_the_site_asks_programs_not_to_fetch_is_refused_unless_robots_is_unticked(server):
    refused = inspect(server, start_url=practice_url(server, "private/secret.csv"))
    assert refused["ok"] is False and refused["error"]["code"] == "robots" and "robots.txt" in message_of(refused)
    allowed = inspect(server, start_url=practice_url(server, "private/secret.csv"), obey_robots=False)
    assert allowed["ok"], allowed


def test_a_redirect_to_the_persons_own_computer_is_refused(server):
    refused = inspect(server, start_url=practice_url(server, "redirect-away.csv"))
    assert refused["ok"] is False and refused["error"]["code"] == "unsafe" and "your own computer" in message_of(refused)
    assert inspect(server, start_url=practice_url(server, "redirect.csv"))["ok"], "a redirect inside the site is fine"


@pytest.mark.parametrize("address, said", [("http://169.254.169.254/latest/meta-data/", "link-local"),
                                           ("http://192.168.1.1/export.csv", "private"),
                                           ("http://127.0.0.1:9/x.csv", "your own computer"),
                                           ("file:///etc/passwd", "http")])
def test_an_address_inside_the_network_is_refused_when_it_is_saved_or_previewed(server, address, said):
    for path, body in (("/api/files/inspect", {"start_url": address}),
                       ("/api/scrapers", {"name": "x", "mode": "file", "start_url": address})):
        refused = server.client.post(path, json=body)
        assert refused.status_code == 422 and said in refused.text.lower(), (path, refused.text)


def test_a_file_that_needs_a_login_is_refused_without_one_and_read_with_the_login_helper(server):
    url = practice_url(server, "needs-key.csv")
    refused = inspect(server, start_url=url)
    assert refused["ok"] is False and "401" in message_of(refused) and "login helper" in message_of(refused)
    forbidden = inspect(server, start_url=practice_url(server, "forbidden.csv"))
    assert forbidden["ok"] is False and "403" in message_of(forbidden)

    login = {"api_auth_type": "api_key_header", "api_auth_name": "X-Demo-Key", "api_headers": {"X-Demo-Key": KEY}}
    answer = inspect(server, start_url=url, **login)
    assert answer["ok"] and answer["rows"][0][0] == "P-0001"
    assert KEY not in json.dumps(answer), "a key is never sent back"

    wrong = inspect(server, start_url=url, **{**login, "api_headers": {"X-Demo-Key": "not-the-key"}})
    assert wrong["ok"] is False and "401" in message_of(wrong) and "not-the-key" not in json.dumps(wrong)

    by_parameter = inspect(server, start_url=url, api_auth_type="api_key_query", api_auth_name="api_key", api_params={"api_key": KEY})
    assert by_parameter["ok"], by_parameter


def test_a_saved_login_key_is_hidden_everywhere_it_could_be_shown(server):
    login = {"api_auth_type": "api_key_header", "api_auth_name": "X-Demo-Key", "api_headers": {"X-Demo-Key": KEY}}
    scraper_id = file_scraper(server, start_url=practice_url(server, "needs-key.csv"), **login)
    saved = server.client.get(f"/api/scrapers/{scraper_id}")
    assert KEY not in saved.text and "api_headers" in saved.json()["config"]
    run = server.run_to_end(scraper_id)
    assert run["status"] == "completed" and run["items"] == 40, run
    shown = [saved.text, json.dumps(run), json.dumps(rows_of(server, run)), server.client.get(f"/api/runs/{run['id']}/log").text,
             server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"}).text,
             server.client.get(f"/api/runs/{run['id']}/export", params={"format": "json"}).text,
             json.dumps(server.client.get("/api/scrapers").json()), json.dumps(server.client.get("/api/runs").json())]
    assert all(KEY not in text for text in shown)
    reused = server.client.post("/api/files/inspect", params={"scraper_id": scraper_id}, json={
        "start_url": practice_url(server, "needs-key.csv"), "api_auth_type": "api_key_header", "api_auth_name": "X-Demo-Key",
        "api_headers": {"X-Demo-Key": MARKER}})
    assert reused.status_code == 200 and reused.json()["ok"] and KEY not in reused.text, "the saved key is used, not shown"


def test_a_zip_bomb_is_refused_before_anything_is_unpacked(server):
    refused = inspect(server, start_url=practice_url(server, "bomb.zip"))
    assert refused["ok"] is False and refused["error"]["code"] == "unsafe" and "zip bomb" in message_of(refused)
    run = run_file(server, start_url=practice_url(server, "bomb.zip"))
    assert run["status"] == "failed" and "zip bomb" in run["message"]
    assert [path for path in (server.database.parent / "tmp").rglob("*") if path.is_file()] == [], "no work files are left behind"


def test_a_picture_of_a_page_needs_ocr_and_says_how_to_turn_it_on(server):
    answer = inspect(server, start_url=practice_url(server, "scan.pdf"))
    assert answer["ok"] is False and answer["needs_ocr"] is True and answer["error"]["code"] == "ocr"
    assert "OCR" in message_of(answer) and answer["ocr"]["available"] in (True, False)
    status = server.client.get("/api/files/ocr").json()
    assert set(status) >= {"available", "path", "languages", "reason"}


@pytest.mark.skipif(not pdffile.ocr_status()["available"], reason="Tesseract is not installed on this computer")
def test_a_scanned_pdf_is_read_with_ocr_when_the_person_turns_it_on(server):
    answer = inspect(server, start_url=practice_url(server, "scan.pdf"), file_pdf_mode="text", file_ocr=True)
    assert answer["ok"], answer
    text = json.dumps(answer["rows"])
    assert "P-0001" in text or "PERMIT" in text.upper()


# ---------------------------------------------------------------- limits (a second app, started with tiny limits)

@pytest.fixture(scope="module")
def small(tmp_path_factory):
    folder = tmp_path_factory.mktemp("small-limits")
    port = free_port()
    environment = {**os.environ, "DATA_DIR": str(folder / "data"), "PORT": str(port), "OPEN_BROWSER": "0", "HOST": "127.0.0.1",
                   "MAX_UPLOAD_MB": "1", "MAX_DOWNLOAD_MB": "1", "MAX_IMPORT_ROWS": "25", "MAX_UNPACKED_MB": "1"}
    process = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL)
    instance = Server(f"http://127.0.0.1:{port}", None, folder / "data" / "scrapedesk.db")
    for _ in range(150):
        try:
            instance.client.get("/api/meta").raise_for_status()
            break
        except httpx.HTTPError:
            time.sleep(0.2)
    else:
        process.kill()
        raise RuntimeError("the small-limits app did not start")
    yield instance
    process.terminate()
    process.wait(timeout=30)


def leftovers(app) -> list:
    uploads = app.database.parent / "uploads"
    return sorted(path.name for path in uploads.glob("*")) if uploads.exists() else []


def test_an_upload_over_the_limit_is_refused_while_it_arrives_and_nothing_is_kept(small):
    two_megabytes = b"id,value\n" + b"1,abcdefghij\n" * 160_000
    declared = small.client.post("/api/files/upload", params={"name": "big.csv"}, content=two_megabytes)
    assert declared.status_code == 413 and "MAX_UPLOAD_MB" in declared.text

    def pieces():  # no declared length: the size is only known by counting what arrives
        for start in range(0, len(two_megabytes), 65536):
            yield two_megabytes[start:start + 65536]

    streamed = small.client.post("/api/files/upload", params={"name": "big.csv"}, content=pieces())
    assert streamed.status_code == 413 and "MAX_UPLOAD_MB" in streamed.text
    assert small.client.get("/api/files").json() == [] and leftovers(small) == []
    fits = small.client.post("/api/files/upload", params={"name": "ok.csv"}, content=practice.csv_bytes())
    assert fits.status_code == 201, "the limit is about size, not about the app being stuck after a refusal"


def test_an_upload_that_announces_a_size_over_the_limit_is_refused_before_the_body_is_sent(small):
    """A browser (or a script) says how big the file is before it sends it. The answer must not wait for 50 MB to arrive."""
    before = leftovers(small)  # earlier tests may have left uploads of their own: only a new one would be wrong
    host, port = small.url.removeprefix("http://").split(":")
    request = (f"POST /api/files/upload?name=big.csv HTTP/1.1\r\nHost: {host}:{port}\r\nX-ScrapeDesk: 1\r\n"
               "Content-Type: application/octet-stream\r\nContent-Length: 50000000\r\n\r\n").encode()
    with socket.create_connection((host, int(port)), timeout=10) as connection:
        connection.settimeout(5)
        connection.sendall(request)  # and then nothing: the body is never sent
        answer = b""
        while b"\r\n\r\n" not in answer or len(answer.split(b"\r\n\r\n", 1)[1]) < int(
                re.search(rb"content-length: (\d+)", answer, re.IGNORECASE).group(1)):
            chunk = connection.recv(4096)  # a socket timeout here means the server was waiting for the body
            assert chunk, "the connection closed before the answer was complete"
            answer += chunk
    assert answer.startswith(b"HTTP/1.1 413"), answer[:100]
    assert b"MAX_UPLOAD_MB" in answer and leftovers(small) == before


def test_a_web_file_over_the_download_limit_is_stopped_while_it_downloads(small):
    answer = small.client.post("/api/files/inspect", json={"start_url": practice_url(small, "big.csv?rows=60000&width=40")}).json()
    assert answer["ok"] is False and answer["error"]["code"] == "too_large" and "MAX_DOWNLOAD_MB" in message_of(answer), answer
    assert small.client.post("/api/files/inspect", json={"start_url": practice_url(small, "permits.csv")}).json()["ok"]


def test_a_file_that_would_unpack_to_more_than_the_limit_is_refused(small):
    answer = small.client.post("/api/files/inspect", json={"start_url": practice_url(small, "bomb.zip")}).json()
    assert answer["ok"] is False and answer["error"]["code"] == "unsafe", answer
    assert "MAX_UNPACKED_MB" in message_of(answer) and "zeros.csv" in message_of(answer), answer


def test_an_import_stops_at_the_row_limit_and_says_so(small):
    sent = small.client.post("/api/files/upload", params={"name": "p.csv"}, content=practice.csv_bytes()).json()
    body = {"name": "limited", "mode": "file", "file_id": sent["id"]}
    scraper = small.client.post("/api/scrapers", json=body).json()["id"]
    run = small.run_to_end(scraper)
    assert run["status"] == "completed" and run["items"] == 25, run
    assert "row limit" in run["message"]
    own = small.client.post("/api/scrapers", json={**body, "name": "own limit", "file_row_limit": 7}).json()["id"]
    assert small.run_to_end(own)["items"] == 7
