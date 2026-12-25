"""Finding the data files a download page offers (app/files/discover.py). Nothing is fetched here."""

import json

import pytest

from app.files import discover

BASE = "https://data.city.test/portal/permits"


def page(body="", head=""):
    return f"<!doctype html><html><head>{head}</head><body>{body}</body></html>"


def kinds(links):
    return {link["url"]: link["kind"] for link in links}


def test_links_to_data_files_are_found_by_their_ending():
    html = page('<a href="/files/permits.csv">Permits</a> <a href="data.xlsx">Workbook</a>'
                '<a href="https://other.test/x.JSON?v=2">JSON</a> <a href="/about">About us</a>'
                '<a href="/a.zip">zip</a> <a href="/r.pdf">report</a> <a href="/x.xml">xml</a> <a href="/d.csv.gz">gz</a>')
    found = kinds(discover.find_data_links(html, BASE))
    assert found == {"https://data.city.test/files/permits.csv": "csv",
                     "https://data.city.test/portal/data.xlsx": "xlsx", "https://other.test/x.JSON?v=2": "json",
                     "https://data.city.test/a.zip": "zip", "https://data.city.test/r.pdf": "pdf",
                     "https://data.city.test/x.xml": "xml", "https://data.city.test/d.csv.gz": "gzip"}


def test_a_download_button_without_a_file_ending_is_found_by_its_words():
    html = page('<a href="/get?id=7">Download the latest export</a><a href="/export/xlsx/9">Export to Excel</a>'
                '<a href="/o" download="all.csv">Everything</a><a href="/contact">Contact</a>')
    found = {link["url"]: link for link in discover.find_data_links(html, BASE)}
    assert set(found) == {"https://data.city.test/get?id=7", "https://data.city.test/export/xlsx/9",
                          "https://data.city.test/o"}
    assert found["https://data.city.test/get?id=7"]["kind"] == ""  # only the download itself will tell
    assert found["https://data.city.test/export/xlsx/9"]["kind"] == "xlsx"
    assert found["https://data.city.test/o"]["kind"] == "csv"  # from the download="all.csv" attribute
    assert found["https://data.city.test/get?id=7"]["label"] == "Download the latest export"


def test_a_dataset_description_lists_its_files():
    description = {"@context": "https://schema.org", "@type": "Dataset", "name": "City permits", "distribution": [
        {"@type": "DataDownload", "encodingFormat": "text/csv", "name": "Permits (CSV)", "contentUrl": "/d/permits.csv"},
        {"@type": "DataDownload", "encodingFormat": "application/json; charset=utf-8", "url": "https://cdn.test/p"},
        {"@type": "DataDownload", "encodingFormat": "Microsoft Excel", "contentUrl": "/d/p"},
        "not even an object", {"@type": "DataDownload"}]}
    html = page(head=f'<script type="application/ld+json">{json.dumps(description)}</script>')
    links = discover.find_data_links(html, BASE)
    by_url = {link["url"]: link for link in links}
    assert by_url["https://data.city.test/d/permits.csv"]["label"] == "Permits (CSV)"
    assert by_url["https://data.city.test/d/permits.csv"]["source"] == "dataset description"
    assert by_url["https://cdn.test/p"]["kind"] == "json"
    assert by_url["https://data.city.test/d/p"]["kind"] == "xlsx"
    assert by_url["https://data.city.test/d/p"]["label"] == "City permits"
    assert len(links) == 3


def test_a_dataset_inside_a_graph_or_a_list_is_found():
    graph = {"@graph": [{"@type": "Organization"}, {"@type": ["Thing", "Dataset"], "distribution": {
        "contentUrl": "/one.csv", "encodingFormat": "text/csv"}}]}
    listed = [{"@type": "Dataset", "distribution": [{"contentUrl": "/two.csv"}]}]
    html = page(head="".join(f'<script type="application/ld+json">{json.dumps(item)}</script>' for item in (graph, listed)))
    assert set(kinds(discover.find_data_links(html, BASE))) == {"https://data.city.test/one.csv",
                                                                "https://data.city.test/two.csv"}


def test_broken_or_odd_descriptions_are_ignored():
    html = page(head='<script type="application/ld+json">{not json</script>'
                     '<script type="application/ld+json">{"@type": "Dataset", "distribution": 5}</script>'
                     '<script type="application/ld+json">[[[[[[[[[[{"@type": "Dataset", "distribution": '
                     '{"contentUrl": "/deep.csv"}}]]]]]]]]]]</script>'
                     '<script type="application/ld+json">{"@type": "Dataset", "distribution": '
                     '{"contentUrl": ["a", "b"]}}</script>')
    assert discover.find_data_links(html, BASE) == []


def test_alternate_versions_of_the_page_are_offered():
    html = page(head='<link rel="alternate" type="text/csv" href="/permits.csv" title="As CSV">'
                     '<link rel="alternate" type="application/json" href="/permits.json">'
                     '<link rel="alternate" type="application/rss+xml" href="/feed">'
                     '<link rel="stylesheet" href="/s.css">')
    links = discover.find_data_links(html, BASE)
    assert kinds(links) == {"https://data.city.test/permits.csv": "csv", "https://data.city.test/permits.json": "json"}
    assert links[0]["label"] == "As CSV" and links[0]["source"] == "alternate version"


@pytest.mark.parametrize("address", ["javascript:download()", "mailto:x@y.test", "data:text/csv,a,b", "ftp://x.test/a.csv",
                                     "file:///etc/a.csv", "#top", "", "   "])
def test_only_web_addresses_are_offered(address):
    html = page(f'<a href="{address}" download>Download CSV</a>')
    assert discover.find_data_links(html, BASE) == []


def test_the_same_file_is_offered_once_and_the_first_label_wins():
    html = page('<a href="/a.csv">First</a><a href="/a.csv">Second</a><a href="https://data.city.test/a.csv">Third</a>')
    links = discover.find_data_links(html, BASE)
    assert [link["label"] for link in links] == ["First"]


def test_a_page_with_thousands_of_links_offers_a_manageable_list():
    html = page("".join(f'<a href="/file{n}.csv">File {n}</a>' for n in range(500)))
    links = discover.find_data_links(html, BASE)
    assert len(links) == discover.MAX_LINKS and links[0]["label"] == "File 0"


def test_labels_are_tidied_and_short():
    html = page('<a href="/a.csv">  Lots   of\n whitespace  <b>and</b> markup ' + "x" * 500 + "</a>"
                '<a href="/b.csv"><img src="i.png"></a>')
    first, second = discover.find_data_links(html, BASE)
    assert first["label"].startswith("Lots of whitespace and markup") and len(first["label"]) <= discover.MAX_LABEL
    assert second["label"] == "b.csv"  # nothing to read: the file's own name


def test_relative_addresses_are_made_absolute_against_the_page():
    html = page('<a href="../files/a.csv">a</a><a href="b.csv">b</a><a href="//cdn.test/c.csv">c</a><a href="/d.csv">d</a>')
    assert set(kinds(discover.find_data_links(html, BASE))) == {
        "https://data.city.test/files/a.csv", "https://data.city.test/portal/b.csv", "https://cdn.test/c.csv",
        "https://data.city.test/d.csv"}


def test_a_page_with_nothing_to_download_offers_nothing():
    assert discover.find_data_links(page("<h1>Hello</h1><a href='/shop'>Shop</a>"), BASE) == []
    assert discover.find_data_links("", BASE) == []
    assert discover.find_data_links("<<<not html at all>>>", BASE) == []


def test_a_link_to_the_page_itself_is_not_a_file():
    html = page('<a href="#top" download>Download CSV</a><a href="' + BASE + '#section">Download PDF</a>'
                '<a href="/a.csv#part">a</a>')
    assert list(kinds(discover.find_data_links(html, BASE))) == ["https://data.city.test/a.csv"]


def test_ordinary_words_do_not_make_a_link_a_download():
    html = page('<a href="/downloads-policy">Our download policy</a><a href="/exporting-goods">Exporting goods</a>')
    found = kinds(discover.find_data_links(html, BASE))
    # "download" as a whole word in the text counts (the person can see the label and choose); "Exporting" does not
    assert found == {"https://data.city.test/downloads-policy": ""}
