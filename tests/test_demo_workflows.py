"""The demonstration script (DEMO_WORKFLOWS.md) is true, and so are the pictures the documents show.

Every number in the script's table is compared with what the example promises, and the scenes the viewer does by hand are
repeated through the real application on the practice site: nothing here contacts a real website. The examples themselves
are run and checked in test_examples.py. The pictures were made by scripts/make_screenshots.py; the one slow test here starts
that tool for real, as an installed ScrapeDesk would run, without the allowance that only the automated tests have."""

import csv
import importlib.util
import io
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT

DOCUMENT = ROOT / "DEMO_WORKFLOWS.md"
SCREENSHOTS = ROOT / "docs" / "screenshots"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


loader = load("load_examples")
shots = load("make_screenshots")
FOUND = loader.available()


def numbers_table():
    """(scene, example, pages, rows) for each row of the table in the script that names an example."""
    rows = []
    for line in DOCUMENT.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"`[a-z0-9-]+`", cells[1]):
            rows.append((cells[0], cells[1].strip("`"), cells[2], cells[3]))
    return rows


def count(cell):
    return None if cell == "–" else int(cell)


def example(server, name):
    """Save an example on the test server and run it. Returns (scraper id, finished run)."""
    _, body = loader.read_example(FOUND[name])
    created = server.client.post("/api/scrapers", json=loader.fill(body, server.url))
    assert created.status_code == 201, created.text
    return created.json()["id"], server.run_to_end(created.json()["id"], timeout=150)


def completeness(server, run):
    answer = server.client.get(f"/api/runs/{run['id']}/completeness").json()
    return answer["total"], {column["name"]: column["missing"] for column in answer["columns"]}


# ---------------------------------------------------------------- the script's own numbers

def test_the_numbers_in_the_script_are_the_ones_each_example_promises():
    table = numbers_table()
    assert len(table) >= 8, table
    for scene, name, pages, rows in table:
        assert name in FOUND, f"{scene}: there is no example called {name}"
        promised = loader.read_example(FOUND[name])[0]["expect"]
        assert (count(pages), count(rows)) == (promised["pages"], promised["rows"]), (scene, name, promised)


def test_every_scene_that_runs_an_example_calls_it_by_the_name_the_dashboard_shows():
    text = DOCUMENT.read_text(encoding="utf-8")
    for scene, name, _, _ in numbers_table():
        if scene.startswith("3."):      # the viewer builds this one by hand; the example is the same thing saved
            continue
        shown = loader.read_example(FOUND[name])[1]["name"]
        assert f"**{shown}**" in text, f"{scene}: the script never says to run {shown}"


def test_every_offline_example_is_in_the_script_so_none_goes_unshown():
    in_table = {name for _, name, _, _ in numbers_table()}
    offline = {name for name, path in FOUND.items() if not loader.read_example(path)[0]["needs_internet"]}
    assert in_table == offline, (offline - in_table, in_table - offline)


# ---------------------------------------------------------------- scenes the viewer does by hand

def test_scene_2_find_data_finds_six_items_and_six_columns_and_the_test_gives_six_rows(server):
    found = server.client.post("/api/detect", json={"start_url": server.url + "/demo/shop"}).json()["suggestions"][0]
    assert found["count"] == 6
    assert [field["name"] for field in found["fields"]] == ["title", "link", "price", "image", "rating", "category"]
    tested = server.client.post("/api/preview", json={"start_url": server.url + "/demo/shop",
                                                      "item_selector": found["item_selector"], "fields": found["fields"]})
    assert tested.status_code == 200 and tested.json()["count"] == 6, tested.text


def test_scene_3_what_find_data_found_runs_to_three_pages_and_eighteen_rows_and_downloads_as_csv(server):
    found = server.client.post("/api/detect", json={"start_url": server.url + "/demo/shop"}).json()["suggestions"][0]
    saved = server.client.post("/api/scrapers", json={"name": "demo scene 3", "start_url": server.url + "/demo/shop",
                                                      "mode": "http", "item_selector": found["item_selector"],
                                                      "fields": found["fields"]})
    assert saved.status_code == 201, saved.text
    try:
        run = server.run_to_end(saved.json()["id"])
        assert (run["status"], run["pages"], run["items"]) == ("completed", 3, 18), run
        exported = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"})
        table = list(csv.reader(io.StringIO(exported.content.decode("utf-8-sig"))))
        assert table[0][:6] == ["title", "link", "price", "image", "rating", "category"] and len(table) == 19
    finally:
        server.client.delete(f"/api/scrapers/{saved.json()['id']}")


def test_scene_6_every_detail_column_of_every_listing_is_filled(server):
    scraper, run = example(server, "practice-directory-details")
    try:
        total, missing = completeness(server, run)
        assert total == 8 and len(missing) >= 6 and not any(missing.values()), missing
    finally:
        server.client.delete(f"/api/scrapers/{scraper}")


def test_scene_7_three_records_are_kept_empty_cells_stay_empty_and_the_hubspot_file_has_hubspots_columns(server):
    scraper, run = example(server, "practice-business-listings")
    try:
        total, missing = completeness(server, run)
        # the sentence in the script: two of the three have no website, one has no phone and one has no email
        assert (total, missing["Website"], missing["Phone"], missing["Email"]) == (3, 2, 1, 1), missing

        mapping = {"business_name": "Business name", "phone": "Phone", "email": "Email", "website": "Website",
                   "address": "Address", "city": "City", "state": "State", "zip_code": "ZIP code", "country": "Country",
                   "industry": "Industry", "category": "Category"}
        request = {"authorized": True, "sources": [{"run_id": run["id"], "mapping": mapping}]}
        preview = server.client.post("/api/workspaces/business", json=request, params={"offset": 0}).json()
        assert preview["counts"] == {"read": 3, "suppressed": 0, "duplicate": 0, "filtered": 0, "kept": 3, "empty": 0}

        hubspot = server.client.post("/api/workspaces/business", json=request, params={"format": "csv", "crm": "hubspot"})
        rows = list(csv.DictReader(io.StringIO(hubspot.content.decode("utf-8-sig"))))
        assert list(rows[0]) == ["Company name", "Website URL", "Phone number", "Street address", "City", "State/Region",
                                 "Postal code", "Country/Region", "Source URL"]
        assert len(rows) == 3 and [row["Company name"] for row in rows].count("") == 0
        assert [row["Website URL"] for row in rows].count("") == 2, "a missing website is left empty, never guessed"
    finally:
        server.client.delete(f"/api/scrapers/{scraper}")


# ---------------------------------------------------------------- scene 10: what is refused

def run_page(server, path, **settings):
    saved = server.client.post("/api/scrapers", json={"name": f"demo refusal {path}", "start_url": server.url + path, "mode": "http",
                                                      "item_selector": "p", "fields": [{"name": "text", "selector": "p"}],
                                                      "delay": 0, "max_pages": 1, **settings})
    assert saved.status_code == 201, saved.text
    try:
        return server.run_to_end(saved.json()["id"])
    finally:
        server.client.delete(f"/api/scrapers/{saved.json()['id']}")


def test_scene_10_a_page_robots_txt_disallows_is_not_loaded_and_the_run_says_so(server):
    run = run_page(server, "/demo/private")
    assert run["status"] == "failed" and "robots.txt asks scrapers not to load this page" in run["message"], run


def test_scene_10_a_page_that_refuses_scrapers_ends_blocked_and_the_run_says_it_is_not_got_around(server):
    run = run_page(server, "/demo/blocked")
    assert run["status"] == "blocked" and "doesn't get around" in run["message"], run


@pytest.mark.parametrize("address", ["http://10.0.0.1/", "http://169.254.169.254/latest/meta-data/"])
def test_scene_10_a_private_network_address_cannot_even_be_saved(server, address):
    refused = server.client.post("/api/scrapers", json={"name": "private", "start_url": address, "mode": "http",
                                                        "item_selector": "p", "fields": [{"name": "t", "selector": "p"}]})
    assert refused.status_code == 422
    assert "not a public website" in refused.text and "ScrapeDesk only loads public web addresses" in refused.text


# ---------------------------------------------------------------- the pictures

def png_size(path):
    data = path.read_bytes()[:24]
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR", f"{path.name} is not a PNG"
    return struct.unpack(">II", data[16:24])


def test_there_is_one_picture_for_each_one_the_tool_makes_of_the_size_it_makes_them():
    expected = {shot["name"]: shot for shot in shots.SHOTS}
    assert len(expected) >= 8
    assert {path.stem for path in SCREENSHOTS.glob("*.png")} == set(expected), "pictures and the tool's list differ"
    for name, shot in expected.items():
        width, height = png_size(SCREENSHOTS / f"{name}.png")
        wanted = shots.PHONE if shot.get("phone") else shots.DESKTOP
        assert width == wanted["width"] and height >= shot.get("height", wanted["height"]) - 1, (name, width, height)


def test_every_picture_is_shown_in_a_document_with_a_description_and_the_documents_show_no_other_pictures():
    shown = {}
    for path in [*ROOT.glob("*.md"), ROOT / "examples" / "README.md"]:
        for alt, target in re.findall(r"!\[([^\]]*)\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
            assert alt.strip(), f"{path.name}: the picture {target} has no description"
            shown.setdefault((path.parent / target).resolve(), []).append(path.name)
    assert {path.stem for path in shown if path.parent == SCREENSHOTS.resolve()} == {shot["name"] for shot in shots.SHOTS}, \
        "a picture is not used by any document, or a document shows one the tool does not make"
    assert all(path.exists() for path in shown), [path for path in shown if not path.exists()]


def test_the_picture_tools_copy_of_scrapedesk_ignores_the_owners_settings_and_the_testers_allowance():
    owner = {"PROXY_URL": "http://login:secret@proxy.example:8080", "AI_API_KEY": "the-owners-key-0000", "AI_BASE_URL": "http://ai.example",
             "TESSERACT_PATH": "C:/tools/tesseract.exe", "CA_BUNDLE": "C:/private/ca.pem", "HOST": "0.0.0.0", "PORT": "9999",
             "DATA_DIR": "C:/Users/owner/scrapedesk-data", "SCRAPEDESK_TEST_ALLOW_LOCAL": "127.0.0.1:1", "MAX_RESPONSE_MB": "5",
             "SCRAPEDESK_ALLOW_REMOTE": "1", "UNRELATED": "kept"}
    environment = shots.server_environment(Path("/tmp/copy"), 4242, inherited=owner)
    for name in ("PROXY_URL", "AI_API_KEY", "AI_BASE_URL", "TESSERACT_PATH", "CA_BUNDLE", "MAX_RESPONSE_MB", "SCRAPEDESK_ALLOW_REMOTE"):
        assert environment[name] == "", name
    assert "SCRAPEDESK_TEST_ALLOW_LOCAL" not in environment
    assert (environment["HOST"], environment["PORT"], environment["OPEN_BROWSER"]) == ("127.0.0.1", "4242", "0")
    assert Path(environment["DATA_DIR"]) == Path("/tmp/copy/data") and environment["UNRELATED"] == "kept"
    assert environment["MAX_CONCURRENT_RUNS"] == "2" and environment["AI_PROVIDER"] == "compatible"


def test_every_setting_the_application_reads_is_covered_by_the_picture_tools_copy():
    """A setting added to app/config.py later must not slip past the tool and let an owner's value show up in a picture."""
    read = set(re.findall(r'(?:getenv|environ\.get)\(\s*"([A-Z0-9_]+)"', (ROOT / "app" / "config.py").read_text(encoding="utf-8")))
    read |= set(re.findall(r'_limit\(\s*"([A-Z0-9_]+)"', (ROOT / "app" / "config.py").read_text(encoding="utf-8")))
    environment = shots.server_environment(Path("/tmp/copy"), 1, inherited={})
    assert read and not (read - set(environment)), read - set(environment)


def test_the_picture_tool_works_as_an_installed_scrapedesk_would_run_it(tmp_path):
    """Starts the tool for real: its own server, the practice examples run (the Browser one too), two pages photographed.
    The test-only allowance is removed from the environment, so this also shows the practice site loads on its own port
    in a normal installation."""
    environment = {name: value for name, value in os.environ.items() if name != "SCRAPEDESK_TEST_ALLOW_LOCAL"}
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_screenshots.py"), "--out", str(tmp_path), "overview", "scrapers"],
                          capture_output=True, text=True, timeout=240, cwd=ROOT, env=environment)
    assert done.returncode == 0, done.stdout + done.stderr
    assert sorted(path.name for path in tmp_path.iterdir()) == ["overview.png", "scrapers.png"]
    for path in tmp_path.iterdir():
        assert png_size(path) == (1280, 800) and path.stat().st_size > 20_000, path


def test_the_picture_tool_names_what_it_does_not_know_and_lists_what_it_makes():
    listing = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_screenshots.py"), "--list"], capture_output=True, text=True,
                             timeout=60, cwd=ROOT)
    assert listing.returncode == 0 and all(shot["name"] in listing.stdout for shot in shots.SHOTS)
    unknown = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_screenshots.py"), "no-such-picture"], capture_output=True,
                             text=True, timeout=60, cwd=ROOT)
    assert unknown.returncode == 2 and "No such picture" in unknown.stderr
