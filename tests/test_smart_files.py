"""Smart Mode and the file importer: a data file, or a page that only links to data files, is sent to Data file mode
(engine D), and Smart Mode says why. Pages that hold a list or table are still read as pages."""

import pytest

from app.engine.smart import decide

PORTAL = '<html><body><a href="/a.csv">A</a><a href="/b.xlsx">B</a><a href="/c.zip">C</a><p>Open data</p></body></html>'


@pytest.mark.parametrize("url", [
    "https://example.org/data/permits.csv", "https://example.org/data/permits.TSV", "https://example.org/permits.xlsx",
    "https://example.org/permits.zip", "https://example.org/permits.pdf", "https://example.org/data/permits.xml"])
def test_an_address_that_ends_like_a_data_file_goes_to_data_file_mode(url):
    decision = decide(200, "application/octet-stream", url, "")
    assert (decision.mode, decision.classification) == ("file", "file")
    assert "unavailable" not in decision.reason and "Data file mode" in decision.reason


@pytest.mark.parametrize("content_type", ["text/csv", "application/pdf", "application/zip", "application/xml",
                                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet; charset=binary"])
def test_what_the_server_says_the_file_is_counts_even_without_a_file_ending(content_type):
    decision = decide(200, content_type, "https://example.org/download?id=7", "")
    assert (decision.mode, decision.classification) == ("file", "file")


def test_a_page_that_mostly_links_to_files_goes_to_data_file_mode_so_the_files_can_be_listed():
    decision = decide(200, "text/html", "https://example.org/open-data", PORTAL)
    assert (decision.mode, decision.classification) == ("file", "directory")
    assert "official API" in decision.reason


def test_a_page_with_a_table_and_a_few_file_links_is_still_read_as_a_page():
    html = ("<table><tr><th>Name</th><th>Price</th></tr>" + "".join(
        f"<tr><td>Item {n}</td><td>{n}.00</td></tr>" for n in range(1, 6)) + "</table>"
            '<a href="/a.csv">CSV</a><a href="/b.csv">CSV 2</a>')
    decision = decide(200, "text/html", "https://example.org/prices", html)
    assert decision.mode == "http" and decision.classification == "table"


def test_a_blocked_address_is_not_sent_to_another_engine():
    decision = decide(403, "text/csv", "https://example.org/permits.csv", "")
    assert decision.classification == "blocked" and decision.mode == "http"


def test_detect_in_smart_mode_names_data_file_mode_for_each_practice_file(server):
    for name in ("permits.csv", "permits.xlsx", "permits.pdf", "multi.zip"):
        result = server.client.post("/api/detect", json={"start_url": f"{server.url}/demo/data/{name}", "mode": "auto"})
        assert result.status_code == 200, (name, result.text)
        engine = result.json()["engine"]
        assert (engine["mode"], engine["classification"]) == ("file", "file"), name
        assert result.json()["suggestions"] == [], "a file has no page selectors to suggest"


def test_detect_in_smart_mode_names_data_file_mode_for_the_download_page(server):
    result = server.client.post("/api/detect", json={"start_url": f"{server.url}/demo/data", "mode": "auto"}).json()
    assert (result["engine"]["mode"], result["engine"]["classification"]) == ("file", "directory")
    # and the file importer can then list what the page links to, so the person can choose one
    answer = server.client.post("/api/files/inspect", json={"start_url": f"{server.url}/demo/data", "mode": "file"}).json()
    assert answer["page"] and any(link["url"].endswith("/permits.csv") for link in answer["links"])


def test_detect_in_smart_mode_still_reads_a_shop_page_as_a_page(server):
    result = server.client.post("/api/detect", json={"start_url": f"{server.url}/demo/shop", "mode": "auto"}).json()
    assert result["engine"]["mode"] == "http" and result["suggestions"][0]["count"] == 6
