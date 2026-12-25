"""The example scrapers in examples/scrapers: each one is a valid scraper, safe to share, and (offline ones) does what it says.

The offline examples run against the built-in practice site through the real application and its worker. The two
examples that need the internet are only checked for shape here; nothing in this file contacts a real website."""

import importlib.util
import json
import re

import pytest
from conftest import ROOT

from app.models import ScraperConfig

spec = importlib.util.spec_from_file_location("load_examples", ROOT / "scripts" / "load_examples.py")
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)

FOUND = loader.available()
OFFLINE = [name for name, path in FOUND.items() if not loader.read_example(path)[0]["needs_internet"]]
ONLINE = [name for name in FOUND if name not in OFFLINE]
REAL_HOSTS = {"books.toscrape.com", "quotes.toscrape.com", "earthquake.usgs.gov"}   # a shop made for scraping practice and a public open-data feed
PRACTICE_SECRETS = {"demo-secret-key", "demo-bearer-token", "demo-password"}


def test_the_examples_cover_every_way_of_collecting_and_both_kinds_of_source():
    modes = {loader.read_example(path)[1]["mode"] for path in FOUND.values()}
    assert modes == {"http", "browser", "api", "file"}
    assert len(OFFLINE) >= 8 and len(ONLINE) == 3
    assert {"practice-shop", "practice-shop-offset", "practice-shop-load-more", "practice-shop-scroll",
            "practice-directory-details", "practice-business-listings", "practice-api-cursor", "practice-data-file"} <= set(OFFLINE)


@pytest.mark.parametrize("name", list(FOUND))
def test_every_example_is_a_valid_scraper_and_says_what_it_is_for(name):
    info, body = loader.read_example(FOUND[name])
    assert set(info) == {"title", "teaches", "needs_internet", "expect"}, info
    assert info["title"] and len(info["teaches"]) > 40 and isinstance(info["needs_internet"], bool)
    assert set(info["expect"]) == {"status", "pages", "rows"}
    assert body["name"].startswith("Example: ")
    ScraperConfig(**loader.fill(body, "http://127.0.0.1:8000"))        # the same checks a save goes through
    assert "{BASE}" not in json.dumps(loader.fill(body, "http://127.0.0.1:8000"))


@pytest.mark.parametrize("name", ONLINE)
def test_an_example_for_a_real_site_is_polite_and_names_only_the_public_source_it_was_written_for(name):
    _, body = loader.read_example(FOUND[name])
    assert body["start_url"].startswith("https://") and re.match(r"https://([^/]+)/", body["start_url"]).group(1) in REAL_HOSTS
    assert body.get("obey_robots", True) is True and body.get("use_proxy", False) is False
    assert body["delay"] >= 2 and body["max_pages"] <= 2


@pytest.mark.parametrize("name", OFFLINE)
def test_an_offline_example_only_points_at_the_practice_site(name):
    _, body = loader.read_example(FOUND[name])
    assert body["start_url"].startswith("{BASE}/demo/")


def test_no_example_holds_a_real_secret_or_a_login():
    for name, path in FOUND.items():
        _, body = loader.read_example(path)
        assert not body.get("api_headers") and not body.get("api_auth"), name
        for key, value in (body.get("api_params") or {}).items():
            assert value in PRACTICE_SECRETS, f"{name}: {key} is not a practice value"
        if "{BASE}" not in body["start_url"]:
            assert "@" not in body["start_url"].split("/")[2], f"{name}: a login inside the address"


@pytest.mark.parametrize("address", ["http://192.168.1.20:8000", "http://10.0.0.5", "https://127.0.0.1:8000",
                                     "http://scrapedesk.example", "http://0.0.0.0:8000", "ftp://127.0.0.1"])
def test_the_loader_refuses_any_address_that_is_not_this_computer(address):
    with pytest.raises(SystemExit):
        loader.check_local(address)


@pytest.mark.parametrize("address", ["http://127.0.0.1:8000", "http://localhost:8001/", "http://[::1]:8000"])
def test_the_loader_accepts_this_computers_own_address(address):
    assert loader.check_local(address) == address.rstrip("/")


def test_the_loader_saves_each_example_once_and_leaves_the_second_try_alone(server):
    import httpx
    with httpx.Client(base_url=server.url, headers={"X-ScrapeDesk": "1"}, trust_env=False, timeout=30) as client:
        first = loader.load(client, server.url, OFFLINE[:2])
        second = loader.load(client, server.url, OFFLINE[:2])
        try:
            assert [result for _, _, result in first] == ["saved", "saved"]
            assert [result for _, _, result in second] == ["already saved", "already saved"]
            assert [identifier for _, identifier, _ in first] == [identifier for _, identifier, _ in second]
        finally:
            for _, identifier, _ in first:
                client.delete(f"/api/scrapers/{identifier}")


@pytest.mark.parametrize("name", OFFLINE)
def test_each_offline_example_runs_and_gives_what_it_promises(server, name):
    info, body = loader.read_example(FOUND[name])
    created = server.client.post("/api/scrapers", json=loader.fill(body, server.url))
    assert created.status_code == 201, created.text
    scraper = created.json()["id"]
    try:
        run = server.run_to_end(scraper, timeout=150)
        expect = info["expect"]
        assert run["status"] == expect["status"], run
        if expect["rows"] is not None:
            assert run["items"] == expect["rows"], run
        if expect["pages"] is not None:
            assert run["pages"] == expect["pages"], run
        rows = server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 50}).json()["rows"]
        assert rows and all(any(str(value).strip() for key, value in row.items() if key not in ("source_url", "scraped_at")) for row in rows)
    finally:
        server.client.delete(f"/api/scrapers/{scraper}")


def run_loader(*arguments):
    import subprocess
    import sys
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "load_examples.py"), *arguments], capture_output=True, text=True,
                          timeout=90, cwd=ROOT)


def test_the_command_line_loader_lists_saves_and_refuses_as_it_says(server):
    listing = run_loader("--list")
    assert listing.returncode == 0 and all(name in listing.stdout for name in FOUND)
    assert listing.stdout.count("needs the internet") == len(ONLINE)

    refused = run_loader("--url", "http://192.168.1.20:8000", "practice-shop")
    assert refused.returncode != 0 and "not this computer" in refused.stderr

    unknown = run_loader("--url", server.url, "no-such-example")
    assert unknown.returncode == 2 and "No such example" in unknown.stderr

    saved = run_loader("--url", server.url, "practice-shop")
    try:
        assert saved.returncode == 0 and "saved" in saved.stdout and "press Run" in saved.stdout, saved.stdout + saved.stderr
        again = run_loader("--url", server.url, "practice-shop")
        assert again.returncode == 0 and "already saved" in again.stdout
    finally:
        for scraper in server.client.get("/api/scrapers").json():
            if scraper["config"]["name"] == "Example: practice shop":
                server.client.delete(f"/api/scrapers/{scraper['id']}")


def test_the_readme_in_the_examples_folder_lists_every_example_with_its_mode_and_whether_it_needs_the_internet():
    text = (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
    rows = {cells[0].strip("`"): cells for cells in
            ([cell.strip() for cell in line.strip().strip("|").split("|")] for line in text.splitlines()
             if re.match(r"^\| `[a-z0-9-]+` \|", line))}
    assert set(rows) == set(FOUND), (set(FOUND) - set(rows), set(rows) - set(FOUND))
    modes = {"http": "Fast", "browser": "Browser", "api": "JSON / API", "file": "Data file"}
    for name, path in FOUND.items():
        info, body = loader.read_example(path)
        assert rows[name][1] == modes[body["mode"]], name
        assert rows[name][-1] == ("yes" if info["needs_internet"] else "no"), name
