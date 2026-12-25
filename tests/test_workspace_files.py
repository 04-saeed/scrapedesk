"""A government dataset that was imported from a file feeds the property workspace like any other run.

Everything is synthetic: the practice open-data portal's permits file (/demo/data), imported on this computer by the real
app and its real worker. Nothing here is a live website, and nothing here was tried on Windows."""

import csv
import io
import uuid

import pytest
from filesupport import remove_file_scrapers_and_uploads

from app.demo import datafiles as practice

PROPERTY = {"parcel_id": "permit_id", "address": "address", "city": "city", "zip_code": "zip",
            "assessed_value": "value", "classification": "status"}
AMMAN = sum(1 for row in practice.permits() if row["city"] == "Amman")


@pytest.fixture(autouse=True)
def clean_files(server):
    remove_file_scrapers_and_uploads(server)
    yield
    remove_file_scrapers_and_uploads(server)


def imported(server, content: bytes, name: str, **settings) -> dict:
    sent = server.client.post("/api/files/upload", params={"name": name}, content=content,
                              headers={"Content-Type": "application/octet-stream"})
    assert sent.status_code == 201, sent.text
    saved = server.client.post("/api/scrapers", json={"name": f"workspace {uuid.uuid4().hex[:6]}", "mode": "file",
                                                      "file_id": sent.json()["id"], **settings})
    assert saved.status_code == 201, saved.text
    run = server.run_to_end(saved.json()["id"])
    assert run["status"] == "completed" and run["items"] == 40, run
    return run


def property_request(*runs, **extra) -> dict:
    return {"authorized": True, "sources": [{"run_id": run["id"], "mapping": PROPERTY} for run in runs], **extra}


def test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records(server):
    run = imported(server, practice.csv_bytes(), "permits.csv")
    offered = {source["id"]: source for source in server.client.get("/api/workspaces/property").json()["sources"]}
    assert offered[run["id"]]["items"] == 40
    assert offered[run["id"]]["columns"][:4] == ["permit_id", "address", "city", "zip"]

    body = property_request(run, filters=[{"name": "city", "test": "equals", "value": "amman"}])
    refused = server.client.post("/api/workspaces/property", json={**body, "authorized": False})
    assert refused.status_code == 422 and "permission" in refused.text
    preview = server.client.post("/api/workspaces/property", json=body).json()
    assert preview["counts"] == dict(read=40, duplicate=0, kept=AMMAN, filtered=40 - AMMAN, suppressed=0, empty=0)
    assert len(preview["rows"]) == AMMAN
    row = preview["rows"][0]
    assert row["city"] == "Amman" and row["parcel_id"].startswith("P-") and row["assessed_value"]
    assert row["run_id"] == run["id"] and row["source_url"] and row["scraped_at"], "the source stays attached"
    assert "owner" not in row and "phone" not in row and "email" not in row


def test_the_same_dataset_from_a_csv_and_from_a_zip_is_merged_without_repeats(server):
    plain = imported(server, practice.csv_bytes(), "permits.csv")
    zipped = imported(server, practice.zip_bytes(), "permits.zip")
    preview = server.client.post("/api/workspaces/property", json=property_request(plain, zipped)).json()
    assert preview["counts"]["read"] == 80 and preview["counts"]["duplicate"] == 40 and preview["counts"]["kept"] == 40
    assert {row["run_id"] for row in preview["rows"]} == {plain["id"]}, "each record keeps the first source it came from"
    keep_all = property_request(plain, zipped, distinct=False)
    assert server.client.post("/api/workspaces/property", json=keep_all).json()["counts"]["kept"] == 80


def test_the_owner_column_of_an_imported_file_cannot_enter_property_data(server):
    run = imported(server, practice.csv_bytes(), "permits.csv")
    body = property_request(run)
    body["sources"][0]["mapping"] = {"address": "owner"}
    answer = server.client.post("/api/workspaces/property", json=body)
    assert answer.status_code == 422 and "personal" in answer.text.lower()


def test_a_harmless_column_of_the_same_file_can_still_be_mapped(server):
    run = imported(server, practice.csv_bytes(), "permits.csv")
    body = property_request(run)
    body["sources"][0]["mapping"] = {"address": "note"}
    assert server.client.post("/api/workspaces/property", json=body).status_code == 200


def test_property_records_from_an_imported_file_download_as_csv(server):
    run = imported(server, practice.csv_bytes(), "permits.csv")
    body = property_request(run, filters=[{"name": "city", "test": "equals", "value": "Amman"}])
    answer = server.client.post("/api/workspaces/property", json=body, params={"format": "csv"})
    assert answer.status_code == 200, answer.text
    rows = list(csv.DictReader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert len(rows) == AMMAN
    assert {"parcel_id", "address", "city", "zip_code", "assessed_value", "classification", "source_url"} <= set(rows[0])
    assert all(row["city"] == "Amman" for row in rows)
