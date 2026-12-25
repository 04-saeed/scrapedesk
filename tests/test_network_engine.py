"""Network safety, seen from outside the scraping engine.

Every test runs a REAL fetch through Scrapy (a separate process, see engine_probe.py) against
throwaway local servers. The "victim" server stands for something that must never be reached -
your own dashboard, a router page, a cloud metadata service - and each test checks that it
received nothing.
"""

import gzip
from urllib.parse import parse_qs, quote, urlsplit

import pytest
from netsupport import Site, probe, redirect, reply, streaming

from app.jobs import FetchError, fetch_page
from app.models import PageSource


def go(handler):
    """/go?to=<address> redirects to that address."""
    redirect(parse_qs(urlsplit(handler.path).query)["to"][0])(handler)


@pytest.fixture
def victim():
    site = Site({"/": lambda handler: reply(handler, 200, b"VICTIM-SECRET")})
    yield site
    site.stop()


@pytest.fixture
def attacker():
    """A website that is allowed to be loaded and that sends the scraper somewhere else."""
    site = Site({"/go": go, "/ok": lambda handler: reply(handler, 200, b"<p>fine</p>")})
    yield site
    site.stop()


# What a malicious website might point the scraper at. {v} is the victim's port.
INSIDE = [
    ("http://127.0.0.1:{v}/secret", "your own computer"),
    ("http://2130706433:{v}/secret", "your own computer"),  # 127.0.0.1 written as one number
    ("http://0x7f.1:{v}/secret", "your own computer"),  # 127.0.0.1 in hex and short form
    ("http://[::1]:{v}/secret", "your own computer"),
    ("http://[::ffff:7f00:1]:{v}/secret", "your own computer"),  # IPv4 hidden inside IPv6
    ("http://localhost:{v}/secret", "own computer or network"),
    ("http://169.254.169.254/latest/meta-data/", "link-local"),  # cloud metadata
    ("http://192.168.1.1/", "private network"),  # a home router
    ("http://10.0.0.8/admin", "private network"),
    ("http://100.64.0.1/", "non-public"),  # shared (carrier-grade NAT) space
    ("http://example.com@127.0.0.1:{v}/secret", "user name or password"),  # the "userinfo" trick
]


@pytest.mark.parametrize(("address", "reason"), INSIDE, ids=[address for address, _ in INSIDE])
def test_a_redirect_into_a_private_place_is_not_followed(attacker, victim, address, reason):
    target = address.format(v=victim.port)
    result = probe({"start_url": f"{attacker.url}/go?to={quote(target, safe='')}"}, allow=[attacker.allow])
    assert reason in result["error"], result
    assert "not a public website" in result["error"] or "user name or password" in result["error"]
    assert victim.requests == []
    assert result["page"] is None


@pytest.mark.parametrize(("address", "reason"), INSIDE, ids=[address for address, _ in INSIDE])
def test_a_private_address_typed_in_directly_is_refused_when_the_run_starts(victim, address, reason):
    """Saved scrapers keep loading, but the engine refuses to start a run on a forbidden address."""
    result = probe({"start_url": address.format(v=victim.port)})
    assert reason in result["error"], result
    assert victim.requests == []


def test_a_redirect_to_a_file_or_other_scheme_is_not_followed(attacker):
    for target in ("file:///etc/passwd", "ftp://127.0.0.1/", "gopher://example.com/", "data:text/html,x"):
        result = probe({"start_url": f"{attacker.url}/go?to={quote(target, safe='')}"}, allow=[attacker.allow])
        assert "redirected somewhere" in result["error"], (target, result)  # it did not follow
        assert result["page"] is None


def test_a_start_address_with_another_scheme_is_refused():
    for address in ("file:///etc/passwd", "ftp://example.com/", "data:text/html,hello"):
        result = probe({"start_url": address})
        assert "only loads http://" in result["error"], (address, result)
        assert result["page"] is None


def test_the_saved_scrapers_page_load_button_explains_a_refusal(victim):
    """The path behind Test / Auto-detect: the person gets a plain-language reason."""
    source = PageSource.model_validate({"start_url": f"http://127.0.0.1:{victim.port}/secret"}, context={"stored": True})
    with pytest.raises(FetchError, match="your own computer"):
        fetch_page(source)
    assert victim.requests == []


# ---------------------------------------------------------------- names that lie about where they point

def test_a_name_that_points_inside_is_refused(victim):
    result = probe({"start_url": f"http://rebind.example.test:{victim.port}/secret"},
                   dns={"rebind.example.test": [["127.0.0.1"]]})
    assert "points at your own computer" in result["error"], result
    assert victim.requests == []


def test_one_bad_address_among_good_ones_blocks_the_name(victim):
    result = probe({"start_url": f"http://mixed.example.test:{victim.port}/"},
                   dns={"mixed.example.test": [["93.184.216.34", "10.0.0.7"]]})
    assert "points at a private network address" in result["error"], result
    assert victim.requests == []


def test_an_address_found_in_ipv6_is_checked_too(victim):
    result = probe({"start_url": f"http://six.example.test:{victim.port}/"},
                   dns={"six.example.test": [["2606:4700:4700::1111", "::ffff:127.0.0.1"]]})
    assert "your own computer" in result["error"], result
    assert victim.requests == []


def test_a_name_that_changes_its_answer_after_the_check_gains_nothing(victim):
    """DNS rebinding: first a public answer (passes the check), then 127.0.0.1 (the real target)."""
    result = probe({"start_url": f"http://rebind.example.test:{victim.port}/secret"},
                   dns={"rebind.example.test": [["93.184.216.34"], ["127.0.0.1"]]})
    assert victim.requests == [], result
    assert result["page"] is None


def test_the_checked_address_is_the_one_connected_to(victim):
    """Resolved once per connection, then connected by address - the name is not looked up again.
    The name is allowed (for this port only) so the connection can succeed; a second lookup would
    have answered 10.9.9.9 and been refused."""
    result = probe({"start_url": f"http://pinned.example.test:{victim.port}/"}, allow=[f"pinned.example.test:{victim.port}"],
                   dns={"pinned.example.test": [["127.0.0.1"], ["10.9.9.9"]]})
    assert result["page"] and result["page"]["html"] == "VICTIM-SECRET", result
    assert result["lookups"] == {"pinned.example.test": 1}
    assert len(victim.requests) == 1


# ---------------------------------------------------------------- secrets and redirects

def test_an_api_key_header_does_not_follow_a_redirect_to_another_site(attacker):
    elsewhere = Site({"/": lambda handler: reply(handler, 200, b'{"ok": true}', "application/json")})
    try:
        key = {"X-Api-Key": "key-abcdef123456", "Authorization": "Bearer token-abcdef123456"}
        common = {"mode": "api", "api_headers": key}
        away = probe({**common, "start_url": f"{attacker.url}/go?to={quote(elsewhere.url + '/data', safe='')}"},
                     allow=[attacker.allow, elsewhere.allow])
        assert away["page"]["status"] == 200, away
        assert attacker.requests[0]["headers"]["x-api-key"] == "key-abcdef123456"  # the site it was meant for
        assert "x-api-key" not in elsewhere.requests[0]["headers"]  # the other site never sees it
        assert "authorization" not in elsewhere.requests[0]["headers"]

        # A redirect inside the same site keeps the header - an API can legitimately redirect itself.
        attacker.requests.clear()
        home = probe({**common, "start_url": f"{attacker.url}/go?to={quote(attacker.url + '/ok', safe='')}"},
                     allow=[attacker.allow])
        assert home["page"]["status"] == 200, home
        assert [r["headers"].get("x-api-key") for r in attacker.requests] == ["key-abcdef123456"] * 2
    finally:
        elsewhere.stop()


def test_a_next_page_address_on_another_site_gets_no_api_key():
    from app.engine.api_spider import ApiSpider
    from app.engine.spider import Outcome

    source = PageSource.model_validate({"start_url": "https://api.example.test/v1/items", "mode": "api",
                                        "api_headers": {"X-Api-Key": "key-abcdef123456"}}, context={"stored": True})
    spider = ApiSpider(source=source, outcome=Outcome())
    assert spider.headers_for("https://api.example.test/v1/items?page=2") == {"X-Api-Key": "key-abcdef123456"}
    assert spider.headers_for("https://api.example.test:8443/v1/items") == {}
    assert spider.headers_for("https://evil.example.test/steal") == {}
    assert spider.headers_for("http://api.example.test/v1/items") == {}  # never downgrade to plain http


def test_redirects_stop_after_the_limit(attacker):
    attacker.routes["/chain/"] = lambda handler: redirect(f"/chain/{int(handler.path.rsplit('/', 1)[1]) + 1}")(handler)
    result = probe({"start_url": f"{attacker.url}/chain/0"}, allow=[attacker.allow], env={"MAX_REDIRECTS": "3"})
    assert len(attacker.requests) == 4  # the first request and three redirects, then Scrapy gives up
    assert "redirected more than 3 times" in result["error"], result


# ---------------------------------------------------------------- response size

@pytest.mark.parametrize("declared", [False, True], ids=["unannounced stream", "announced size"])
def test_a_huge_response_is_cut_off(declared):
    sent: list[int] = []
    site = Site({"/": streaming(300, sent, declared)})
    try:
        result = probe({"start_url": site.url + "/"}, allow=[site.allow], env={"MAX_RESPONSE_MB": "1"})
        assert "larger than the limit of 1 MB" in result["error"], result
        assert "MAX_RESPONSE_MB" in result["error"]
        assert sum(sent) < 60 * 1024 * 1024  # stopped long before the 300 MB the site wanted to send
        assert result["page"] is None
    finally:
        site.stop()


def test_a_compressed_bomb_is_cut_off_when_it_expands():
    bomb = gzip.compress(b"0" * (200 * 1024 * 1024), compresslevel=9)  # a few hundred KB on the wire
    assert len(bomb) < 1024 * 1024
    site = Site({"/": lambda handler: reply(handler, 200, bomb, headers=[("Content-Encoding", "gzip")])})
    try:
        result = probe({"start_url": site.url + "/"}, allow=[site.allow], env={"MAX_RESPONSE_MB": "1"})
        assert "larger than the limit of 1 MB" in result["error"], result
        assert result["page"] is None
    finally:
        site.stop()


def test_a_response_under_the_limit_still_loads():
    site = Site({"/": lambda handler: reply(handler, 200, b"<p>" + b"a" * 300_000 + b"</p>")})
    try:
        result = probe({"start_url": site.url + "/"}, allow=[site.allow], env={"MAX_RESPONSE_MB": "1"})
        assert result["page"]["status"] == 200 and len(result["page"]["html"]) > 1000, result
    finally:
        site.stop()


def test_a_bad_limit_in_the_settings_falls_back_to_the_default():
    result = probe({"start_url": "http://127.0.0.1:1/"}, env={"MAX_RESPONSE_MB": "lots", "MAX_REDIRECTS": "-4"})
    assert result["error"]  # still ran, with the defaults


# ---------------------------------------------------------------- the whole app: deep scraping and saved scrapers

def start_app(tmp_path, allow: str):
    """A separate ScrapeDesk, allowed to reach only `allow` (an explicit, test-only exception) - like a person's own."""
    import os
    import subprocess
    import sys
    import time

    import httpx
    from conftest import ROOT, free_port

    port = free_port()
    environment = {**os.environ, "DATA_DIR": str(tmp_path / "data"), "PORT": str(port), "OPEN_BROWSER": "0",
                   "SCRAPEDESK_TEST_ALLOW_LOCAL": allow}
    app = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment, stdout=subprocess.DEVNULL)
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-ScrapeDesk": "1"}, timeout=60, trust_env=False)
    for _ in range(150):
        try:
            client.get("/api/meta").raise_for_status()
            return app, client
        except httpx.HTTPError:
            time.sleep(0.2)
    app.kill()
    raise AssertionError("the app did not start")


def finish(client, scraper_id, timeout=90):
    import time

    run_id = client.post(f"/api/scrapers/{scraper_id}/run").json()["run_id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("queued", "running"):
            return run
        time.sleep(0.3)
    raise AssertionError("the run did not finish")


def test_deep_scraping_does_not_follow_a_detail_link_into_a_private_place(tmp_path, victim):
    listing = f"""<ul>
      <li class="item"><a href="http://127.0.0.1:{victim.port}/secret">Alpha</a></li>
      <li class="item"><a href="http://127.0.0.1:{victim.port}/other-secret">Beta</a></li>
      <li class="item"><a href="/detail/3">Gamma</a></li></ul>""".encode()
    attacker = Site({"/list": lambda handler: reply(handler, 200, listing),
                     "/detail/3": lambda handler: reply(handler, 200, b"<h1>Gamma in detail</h1>"),
                     "/robots.txt": lambda handler: reply(handler, 404)})
    app, client = start_app(tmp_path, attacker.allow)
    try:
        settings = {"name": "deep", "start_url": attacker.url + "/list", "mode": "http", "obey_robots": False, "delay": 0.1,
                    "item_selector": "li.item", "fields": [{"name": "title", "selector": "a"}],
                    "detail_link_selector": "a", "detail_depth": 1, "detail_fields": [{"name": "heading", "selector": "h1"}]}
        created = client.post("/api/scrapers", json=settings)
        assert created.status_code == 201, created.text
        run = finish(client, created.json()["id"])
        rows = client.get(f"/api/runs/{run['id']}/items", params={"limit": 20}).json()["rows"]
        by_title = {row["title"]: row for row in rows}
        assert run["status"] == "completed" and set(by_title) == {"Alpha", "Beta", "Gamma"}, (run, rows)
        assert by_title["Gamma"]["heading"] == "Gamma in detail"  # a detail page on the same site still works
        assert "heading" not in by_title["Alpha"] and "heading" not in by_title["Beta"]  # refused: the listing row is kept
        assert victim.requests == []  # nothing was ever sent to the private place
        assert "your own computer" in client.get(f"/api/runs/{run['id']}/log").json()["log"]
    finally:
        app.terminate()
        app.wait(timeout=30)
        attacker.stop()


def test_a_saved_scraper_that_points_inside_is_refused_when_it_runs(tmp_path, victim):
    """Settings saved by an older version (or edited by hand) are not trusted: the engine checks again."""
    import json

    from conftest import database

    app, client = start_app(tmp_path, "127.0.0.1:1")
    try:
        settings = {"name": "old", "mode": "http", "start_url": f"http://127.0.0.1:{victim.port}/secret", "obey_robots": False,
                    "delay": 0.1, "item_selector": "p", "fields": [{"name": "t", "selector": "p"}], "api_headers": {}, "api_params": {}}
        with database(tmp_path / "data" / "scrapedesk.db") as connection:
            connection.execute("INSERT INTO scrapers (config, created_at, updated_at) VALUES (?, 'x', 'x')", (json.dumps(settings),))
        run = finish(client, 1)
        assert run["status"] == "failed" and "your own computer" in run["message"], run
        assert victim.requests == []
    finally:
        app.terminate()
        app.wait(timeout=30)


def test_the_apps_own_dashboard_and_api_cannot_be_scraped(tmp_path):
    app, client = start_app(tmp_path, "127.0.0.1:1")
    own = str(client.base_url).rstrip("/")
    try:
        for path in ("/api/scrapers", "/", "/api/runs", "/demo/../api/scrapers"):
            answer = client.post("/api/scrapers", json={"name": "x", "start_url": own + path, "mode": "http",
                                                         "item_selector": "p", "fields": [{"name": "t", "selector": "p"}]})
            assert answer.status_code == 422 and "public" in answer.text, (path, answer.text)
        practice = client.post("/api/scrapers", json={"name": "ok", "start_url": own + "/demo/shop", "mode": "http",
                                                       "item_selector": "article.product-card", "fields": [{"name": "t", "selector": "h3"}]})
        assert practice.status_code == 201  # the built-in practice site is the one exception
    finally:
        app.terminate()
        app.wait(timeout=30)
