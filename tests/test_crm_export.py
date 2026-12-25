"""The business workspace can export its records under a CRM's own column names (generic, or HubSpot's company properties).

The records are synthetic: a small business list is imported from a file on this computer by the real app and its real worker,
merged in the business workspace and downloaded through the API. No CRM was contacted and no file was imported into one."""

import csv
import io
import uuid
from datetime import datetime

import pytest
from filesupport import remove_file_scrapers_and_uploads
from openpyxl import load_workbook

from app import workspace

BUSINESSES = (
    "name,phone,email,site,street,town,state,postcode,country,sector,kind\r\n"
    "Al Noor Bakery,+962 6 555 0101,hello@alnoor.example,https://alnoor.example,12 Rainbow St,Amman,Amman,11183,Jordan,Food,Bakery\r\n"
    "Petra Tours,+962 3 215 0202,,https://petra-tours.example,5 Wadi Musa Rd,Petra,Ma'an,71811,Jordan,Travel,Agency\r\n"
    '"=HYPERLINK(""http://evil.example"",""click"")",+962 2 777 0303,info@irbid.example,https://irbid.example,3 Univ St,Irbid,Irbid,21110,Jordan,Retail,Shop\r\n'
).encode()
MAPPING = {"business_name": "name", "phone": "phone", "email": "email", "website": "site", "address": "street",
           "city": "town", "state": "state", "zip_code": "postcode", "country": "country", "industry": "sector",
           "category": "kind"}


@pytest.fixture
def business_run(server):
    remove_file_scrapers_and_uploads(server)
    sent = server.client.post("/api/files/upload", params={"name": "businesses.csv"}, content=BUSINESSES,
                              headers={"Content-Type": "application/octet-stream"})
    assert sent.status_code == 201, sent.text
    saved = server.client.post("/api/scrapers", json={"name": f"crm {uuid.uuid4().hex[:6]}", "mode": "file",
                                                      "file_id": sent.json()["id"]})
    assert saved.status_code == 201, saved.text
    run = server.run_to_end(saved.json()["id"])
    assert run["status"] == "completed" and run["items"] == 3, run
    yield run
    remove_file_scrapers_and_uploads(server)


def request(run, **extra) -> dict:
    return {"authorized": True, "sources": [{"run_id": run["id"], "mapping": MAPPING}], **extra}


def download(server, run, crm, fmt="csv", **extra):
    params = {"format": fmt, **({"crm": crm} if crm else {})}
    return server.client.post("/api/workspaces/business", json=request(run, **extra), params=params)


def table(answer) -> list[dict]:
    return list(csv.DictReader(io.StringIO(answer.content.decode("utf-8-sig"))))


def test_the_profiles_name_only_fields_the_workspace_has():
    business = set(workspace.FIELDS["business"]) | {"source_url", "scraped_at"}
    for profile, columns in workspace.CRM_PROFILES.items():
        fields = [field for field, _ in columns]
        assert set(fields) <= business, profile
        assert len(set(fields)) == len(fields) and len(set(workspace.crm_headers(profile))) == len(fields), profile


def test_the_generic_crm_file_has_plain_crm_column_names_and_the_source(server, business_run):
    answer = download(server, business_run, "generic")
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("text/csv")
    assert "business-generic" in answer.headers["content-disposition"]
    assert answer.content.startswith(b"\xef\xbb\xbf"), "UTF-8 with a byte-order mark, which Excel and CRMs read correctly"
    rows = table(answer)
    assert list(rows[0]) == ["Company", "Phone", "Email", "Website", "Street", "City", "State", "Postal code",
                             "Country", "Industry", "Category", "Social links", "Source URL", "Collected at"]
    first = rows[0]
    # A CSV file marks a value that starts with + as text, so a spreadsheet never reads it as a formula. That guard (the same
    # in every CSV export) leaves a leading apostrophe on international phone numbers; an Excel file keeps them as they were.
    assert first["Company"] == "Al Noor Bakery" and first["Phone"] == "'+962 6 555 0101"
    assert first["Email"] == "hello@alnoor.example" and first["Website"] == "https://alnoor.example"
    assert first["Street"] == "12 Rainbow St" and first["City"] == "Amman" and first["Postal code"] == "11183"
    assert first["Industry"] == "Food" and first["Category"] == "Bakery" and first["Social links"] == ""
    assert first["Source URL"] and datetime.fromisoformat(first["Collected at"].replace("Z", "+00:00")), "the source stays attached"
    assert rows[1]["Email"] == "", "an email that was not collected is left empty, never guessed"


def test_the_hubspot_file_uses_hubspots_company_property_names_and_leaves_out_industry(server, business_run):
    rows = table(download(server, business_run, "hubspot"))
    assert list(rows[0]) == ["Company name", "Website URL", "Phone number", "Street address", "City", "State/Region",
                             "Postal code", "Country/Region", "Source URL"]
    assert rows[0]["Company name"] == "Al Noor Bakery" and rows[0]["State/Region"] == "Amman"
    assert rows[1]["City"] == "Petra" and rows[1]["State/Region"] == "Ma'an"
    for left_out in ("Industry", "Category", "Email", "Social links"):
        assert left_out not in rows[0]


def test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview(server, business_run):
    filtered = table(download(server, business_run, "hubspot", filters=[{"name": "city", "test": "equals", "value": "Petra"}]))
    assert [row["Company name"] for row in filtered] == ["Petra Tours"]
    suppressed = table(download(server, business_run, "generic", suppression="petra-tours.example"))
    assert [row["Company"] for row in suppressed][0:1] == ["Al Noor Bakery"] and len(suppressed) == 2


def test_spreadsheet_formulas_in_scraped_names_are_never_live_in_the_crm_file(server, business_run):
    rows = table(download(server, business_run, "hubspot"))
    assert rows[2]["Company name"] == "'=HYPERLINK(\"http://evil.example\",\"click\")"


def test_an_excel_crm_file_has_the_same_header_row(server, business_run, tmp_path):
    answer = download(server, business_run, "hubspot", "xlsx")
    assert answer.status_code == 200, answer.text
    path = tmp_path / "crm.xlsx"
    path.write_bytes(answer.content)
    sheet = load_workbook(path, read_only=True).active
    rows = list(sheet.iter_rows(values_only=True))
    assert list(rows[0]) == workspace.crm_headers("hubspot")
    assert len(rows) == 4  # the header and three businesses
    by_name = {row[0]: row for row in rows[1:]}
    assert by_name["Al Noor Bakery"][2] == "+962 6 555 0101", "a phone number keeps its + and has no apostrophe in Excel"
    assert by_name["Petra Tours"][1] == "https://petra-tours.example"


def test_without_a_crm_choice_the_download_keeps_the_scrapedesk_columns(server, business_run):
    columns = list(table(download(server, business_run, None))[0])
    assert columns[:3] == ["business_name", "industry", "category"] and "contact_completeness" in columns


@pytest.mark.parametrize("fmt", ["json", "jsonl", "xml", "sqlite"])
def test_crm_column_names_need_a_format_a_crm_can_import(server, business_run, fmt):
    answer = download(server, business_run, "hubspot", fmt)
    assert answer.status_code == 422 and "CSV or Excel" in answer.text


def test_crm_column_names_are_for_business_data_only(server, business_run):
    body = {"authorized": True, "sources": [{"run_id": business_run["id"], "mapping": {"address": "street"}}]}
    answer = server.client.post("/api/workspaces/property", json=body, params={"format": "csv", "crm": "generic"})
    assert answer.status_code == 422 and "business data" in answer.text


def test_an_unknown_crm_name_is_refused(server, business_run):
    assert download(server, business_run, "salesforce").status_code == 422
