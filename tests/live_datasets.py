"""Opt-in public datasets and practice pages. Run separately from the offline suite."""
import time

import pytest
from live_sources import permitted, record
from scripts import load_examples


@pytest.mark.parametrize("name", ["real-books-toscrape", "real-quotes-toscrape-js", "real-usgs-earthquakes"])
def test_saved_public_example(server, name):
    info, settings = load_examples.read_example(load_examples.available()[name])
    url, mode = settings["start_url"], settings["mode"]
    assert settings["obey_robots"] and settings["delay"] >= 2 and not settings.get("use_proxy")
    fields = [f["name"] for f in settings.get("fields", settings.get("api_fields"))]
    expected = info["expect"]
    limits = "Saved example configuration, public unauthenticated source"
    permitted(url, mode, fields, str(expected), limits)
    (_, scraper, status), = load_examples.load(server.client, server.url, [name])
    assert status == "saved"
    start, run, verdict = time.perf_counter(), None, "fail"
    try:
        run = server.run_to_end(scraper, timeout=150)
        assert run["status"] == expected["status"] and run["pages"] == expected["pages"]
        assert run["items"] == expected["rows"] if expected["rows"] is not None else run["items"] > 0
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        assert all(any(r.get(field) for r in rows) for field in fields)
        verdict = "pass"
    finally:
        record(url, mode, fields, str(expected), limits, run=run,
               seconds=time.perf_counter() - start, result=verdict)
        server.client.delete(f"/api/scrapers/{scraper}")


# Project a single classification on the server. Never request names, owners or addresses.
@pytest.mark.parametrize("dataset,column", [("w7w3-xahh", "business_category"), ("64uk-42ks", "bldgclass")])
def test_nyc_open_data(server, dataset, column):
    url = f"https://data.cityofnewyork.us/resource/{dataset}.json"
    expected = "At least one populated classification"
    limits = "25 public records projected to one category, duplicates removed"
    permitted(url, "api", [column], expected, limits)
    response = server.client.post("/api/scrapers", json={
        "mode": "api", "start_url": url, "max_pages": 1, "delay": 2, "obey_robots": True,
        "use_proxy": False, "api_params": {"$select": column, "$limit": "25"},
        "api_fields": [{"name": column, "path": column}]})
    response.raise_for_status()
    scraper = response.json()["id"]
    start, run, verdict = time.perf_counter(), None, "fail"
    try:
        run = server.run_to_end(scraper, timeout=120)
        assert run["status"] == "completed", run["status"]
        assert 0 < run["items"] <= 25
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        assert any(row.get(column) for row in rows)
        verdict = "pass"
    finally:
        record(url, "api", [column], expected, limits, run=run,
               seconds=time.perf_counter() - start, result=verdict)
        server.client.delete(f"/api/scrapers/{scraper}")


@pytest.mark.parametrize("url,mode,minimum,names,options", [
    ("https://www.scrapethissite.com/pages/forms/?page_num=1", "http", 50, ["team", "year"],
     dict(item_selector="tr.team", fields=[dict(name="team", selector="td.name"),
                                          dict(name="year", selector="td.year")],
          max_pages=2, html_page_param="page_num")),
    ("https://www.scrapingcourse.com/button-click", "browser", 13, ["product"],
     dict(item_selector=".product-item", fields=[dict(name="product", selector=".product-name")],
          load_more_selector="#load-more-btn", max_pages=2)),
    ("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.csv", "file", 1,
     ["time", "latitude", "longitude"], {}),
    ("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_counties_national.zip",
     "file", 100, ["GEOID", "NAME"], {}),
    ("https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf", "file", 1,
     ["text"], dict(file_pdf_mode="text")),
])
def test_public_data(server, url, mode, minimum, names, options):
    expected = f"completed with at least {minimum} records and populated sample fields"
    limits = "First 100 rows only" if mode == "file" else "Two practice pages or one Load More click"
    permitted(url, mode, names, expected, limits)
    settings = dict(start_url=url, mode=mode, delay=2, obey_robots=True, use_proxy=False,
                    file_row_limit=100, **options)
    response = server.client.post("/api/scrapers", json=settings)
    response.raise_for_status()
    scraper = response.json()["id"]
    start = time.perf_counter()
    run, verdict = None, "fail"
    try:
        run = server.run_to_end(scraper, timeout=150)
        assert run["status"] == "completed", run["message"]
        assert run["items"] >= minimum, run["items"]
        rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
        for name in names:
            assert any(row.get(name) for row in rows), name
        if mode == "http":
            assert run["pages"] == 2
        if url.endswith(".pdf"):
            assert "dummy pdf file" in rows[0]["text"].lower()
        verdict = "pass"
    finally:
        record(url, mode, names, expected, limits, run=run, seconds=time.perf_counter() - start,
               result=verdict, actual=f"{run['status']}, {run['items']} rows" if run else "No result")
        server.client.delete(f"/api/scrapers/{scraper}")
