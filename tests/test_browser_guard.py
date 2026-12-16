"""Browser mode: Chromium may only reach the internet through the guard proxy.

The first half talks to the guard proxy directly with plain sockets (fast, precise). The second
half drives a REAL Chromium through a real fetch and checks what it could and could not reach.
They need Chromium installed, like the other end-to-end tests.
"""

import base64
import socket
import threading
import time

import pytest
from conftest import FAKE_PAGE, PROXY_PASSWORD, PROXY_USER, FakeServices
from netsupport import Site, probe, redirect, reply, streaming

from app import config, netguard
from app.engine import browserguard, guard


@pytest.fixture
def victim():
    site = Site({"/": lambda handler: reply(handler, 200, b"VICTIM-SECRET")})
    yield site
    site.stop()


@pytest.fixture
def budget():
    return guard.RunBudget(10**9)


@pytest.fixture
def make_proxy(budget):
    started = []

    def make(upstream=None, budget_override=None):
        proxy = browserguard.GuardProxy(budget_override or budget, upstream).start()
        started.append(proxy)
        return proxy

    yield make
    for proxy in started:
        proxy.stop()


def fake_dns(monkeypatch, answers: dict) -> dict:
    """Names in `answers` get the listed addresses (one list per successive lookup); other names
    resolve normally. Returns how many times each fake name was looked up."""
    real = socket.getaddrinfo
    lookups: dict[str, int] = {}

    def lookup(host, port, *args, **kwargs):
        if host not in answers:
            return real(host, port, *args, **kwargs)
        count = lookups[host] = lookups.get(host, 0) + 1
        addresses = answers[host][min(count, len(answers[host])) - 1]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in addresses]

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    return lookups


def allow(monkeypatch, *entries):
    monkeypatch.setenv("SCRAPEDESK_TEST_ALLOW_LOCAL", ",".join(["127.0.0.1:1", *entries]))


def talk(proxy, first_line: str, headers=(), authorized=True, read_for=3.0) -> bytes:
    """Send one request to the proxy like a browser would and return everything it answers."""
    lines = [first_line, *headers]
    if authorized:
        token = base64.b64encode(f"{browserguard.USERNAME}:{proxy.password}".encode()).decode()
        lines.append(f"Proxy-Authorization: Basic {token}")
    with socket.create_connection(("127.0.0.1", proxy.port), timeout=read_for) as connection:
        connection.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        received = b""
        deadline = time.monotonic() + read_for
        while time.monotonic() < deadline:
            try:
                data = connection.recv(65536)
            except (TimeoutError, ConnectionError):
                break
            if not data:
                break
            received += data
        return received


# ---------------------------------------------------------------- the proxy itself

def test_the_proxy_demands_its_password(make_proxy, victim, monkeypatch):
    allow(monkeypatch, victim.allow)
    proxy = make_proxy()
    url = f"http://127.0.0.1:{victim.port}/"
    assert talk(proxy, f"GET {url} HTTP/1.1", [f"Host: 127.0.0.1:{victim.port}"], authorized=False).startswith(b"HTTP/1.1 407")
    assert victim.requests == []
    assert b"VICTIM-SECRET" in talk(proxy, f"GET {url} HTTP/1.1", [f"Host: 127.0.0.1:{victim.port}"])


def test_a_tunnel_to_a_private_place_is_refused(make_proxy, victim):
    proxy = make_proxy()
    for target in (f"127.0.0.1:{victim.port}", f"localhost:{victim.port}", "169.254.169.254:80", "10.0.0.8:443",
                   f"[::1]:{victim.port}", f"[::ffff:7f00:1]:{victim.port}", f"2130706433:{victim.port}"):
        answer = talk(proxy, f"CONNECT {target} HTTP/1.1", [f"Host: {target}"])
        assert answer.startswith(b"HTTP/1.1 403"), (target, answer)
    assert victim.requests == []
    assert any("your own computer" in message for message in proxy.refusals)


def test_a_plain_request_to_a_private_place_is_dropped(make_proxy, victim):
    proxy = make_proxy()
    for target in (f"http://127.0.0.1:{victim.port}/secret", f"http://localhost:{victim.port}/secret",
                   "http://169.254.169.254/latest/meta-data/", "http://192.168.0.1/"):
        assert talk(proxy, f"GET {target} HTTP/1.1", ["Host: x"]) == b"", target  # no answer at all
    assert victim.requests == []


def test_the_practice_site_is_reachable_but_nothing_else_on_that_port(make_proxy, monkeypatch):
    site = Site({"/demo": lambda handler: reply(handler, 200, b"PRACTICE"),
                 "/api": lambda handler: reply(handler, 200, b"PRIVATE-API"), "/": lambda handler: reply(handler, 200, b"HOME")})
    try:
        monkeypatch.setenv("SCRAPEDESK_APP_PORT", str(site.port))
        monkeypatch.setenv("SCRAPEDESK_TEST_ALLOW_LOCAL", "127.0.0.1:1")
        proxy = make_proxy()
        base = f"http://127.0.0.1:{site.port}"
        assert b"PRACTICE" in talk(proxy, f"GET {base}/demo/shop HTTP/1.1", ["Host: x"])
        for blocked in ("/api/scrapers", "/", "/demo/../api/scrapers", "/demo/%2e%2e/api/scrapers"):
            assert talk(proxy, f"GET {base}{blocked} HTTP/1.1", ["Host: x"]) == b"", blocked
        assert talk(proxy, f"CONNECT 127.0.0.1:{site.port} HTTP/1.1", ["Host: x"]).startswith(b"HTTP/1.1 403")
        assert site.paths() == ["/demo/shop"]
    finally:
        site.stop()


def test_a_name_that_points_inside_is_refused_by_the_proxy(make_proxy, victim, monkeypatch):
    fake_dns(monkeypatch, {"evil.example.test": [["127.0.0.1"]]})
    proxy = make_proxy()
    assert talk(proxy, f"GET http://evil.example.test:{victim.port}/ HTTP/1.1", ["Host: evil.example.test"]) == b""
    assert talk(proxy, f"CONNECT evil.example.test:{victim.port} HTTP/1.1", ["Host: x"]).startswith(b"HTTP/1.1 403")
    assert victim.requests == []
    assert any("points at your own computer" in message for message in proxy.refusals)


def test_the_proxy_looks_a_name_up_once_and_connects_to_what_it_checked(make_proxy, victim, monkeypatch):
    allow(monkeypatch, f"pinned.example.test:{victim.port}")  # allowed for this one port only
    lookups = fake_dns(monkeypatch, {"pinned.example.test": [["127.0.0.1"], ["10.9.9.9"]]})
    proxy = make_proxy()
    answer = talk(proxy, f"GET http://pinned.example.test:{victim.port}/ HTTP/1.1", ["Host: pinned.example.test"])
    assert b"VICTIM-SECRET" in answer
    assert lookups == {"pinned.example.test": 1}  # one lookup, then the checked address was used
    assert len(victim.requests) == 1


def test_tunnels_carry_bytes_both_ways(make_proxy, monkeypatch):
    echo = socket.socket()
    echo.bind(("127.0.0.1", 0))
    echo.listen()
    port = echo.getsockname()[1]
    allow(monkeypatch, f"127.0.0.1:{port}")

    def serve():
        connection, _ = echo.accept()
        with connection:
            connection.sendall(connection.recv(100).upper())

    threading.Thread(target=serve, daemon=True).start()
    proxy = make_proxy()
    token = base64.b64encode(f"{browserguard.USERNAME}:{proxy.password}".encode()).decode()
    with socket.create_connection(("127.0.0.1", proxy.port), timeout=5) as connection:
        connection.sendall((f"CONNECT 127.0.0.1:{port} HTTP/1.1\r\nHost: x\r\nProxy-Authorization: Basic {token}\r\n\r\n").encode())
        assert connection.recv(200).startswith(b"HTTP/1.1 200")
        connection.sendall(b"hello through the tunnel")
        assert connection.recv(200) == b"HELLO THROUGH THE TUNNEL"
    echo.close()


def test_the_proxy_service_login_is_added_by_the_guard(make_proxy, fake_services, monkeypatch):
    """The browser only knows the guard's own password; the proxy-service login is added here."""
    monkeypatch.setattr(config, "PROXY_URL", f"http://{PROXY_USER}:{PROXY_PASSWORD}@127.0.0.1:{fake_services}")
    FakeServices.proxied.clear()
    upstream = browserguard.Upstream.from_url(config.PROXY_URL)
    proxy = make_proxy(upstream)
    answer = talk(proxy, "GET http://shop.example.test/list HTTP/1.1", ["Host: shop.example.test"])
    assert b" 200 " in answer.split(b"\r\n")[0] and FAKE_PAGE in answer  # the proxy service's own answer, passed on
    assert "http://shop.example.test/list" in FakeServices.proxied
    assert PROXY_PASSWORD.encode() not in browserguard.GuardProxy(guard.RunBudget(1), upstream).password.encode()
    assert talk(proxy, "CONNECT shop.example.test:443 HTTP/1.1", ["Host: x"], read_for=1).startswith(b"HTTP/1.1 200")
    assert "CONNECT shop.example.test:443" in FakeServices.proxied


def test_a_wrong_proxy_service_login_does_not_open_a_tunnel(make_proxy, fake_services, monkeypatch):
    monkeypatch.setattr(config, "PROXY_URL", f"http://{PROXY_USER}:wrong@127.0.0.1:{fake_services}")
    proxy = make_proxy(browserguard.Upstream.from_url(config.PROXY_URL))
    assert talk(proxy, "CONNECT shop.example.test:443 HTTP/1.1", ["Host: x"], read_for=1).startswith(b"HTTP/1.1 403")


def test_only_http_proxies_are_supported_for_the_browser():
    assert browserguard.Upstream.from_url("") is None
    assert browserguard.Upstream.from_url("http://u:p%40ss@gw.example.test:823").login.startswith("Basic ")
    with pytest.raises(ValueError, match="http://"):
        browserguard.Upstream.from_url("socks5://u:p@gw.example.test:1080")


def test_a_big_plain_response_is_cut_off(make_proxy, monkeypatch):
    sent: list[int] = []
    site = Site({"/announced": streaming(20, sent, declared=True), "/stream": streaming(20, sent)})
    try:
        allow(monkeypatch, site.allow)
        monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", 1024 * 1024)
        proxy = make_proxy()
        announced = talk(proxy, f"GET {site.url}/announced HTTP/1.1", ["Host: x"], read_for=5)
        assert announced == b"" and any("MAX_RESPONSE_MB" in message for message in proxy.refusals)
        streamed = talk(proxy, f"GET {site.url}/stream HTTP/1.1", ["Host: x"], read_for=5)
        assert 0 < len(streamed) < 3 * 1024 * 1024  # a first part arrived, then the proxy hung up
        assert sum(sent) < 12 * 1024 * 1024  # the site was not read to the end
    finally:
        site.stop()


def test_the_run_budget_stops_downloads_and_refuses_new_connections(make_proxy, monkeypatch):
    site = Site({"/": streaming(20, [])})
    try:
        allow(monkeypatch, site.allow)
        monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", 50 * 1024 * 1024)
        small = guard.RunBudget(2 * 1024 * 1024)
        messages = []
        small.on_exceeded = messages.append
        proxy = make_proxy(budget_override=small)
        first = talk(proxy, f"GET {site.url}/ HTTP/1.1", ["Host: x"], read_for=5)
        assert len(first) < 6 * 1024 * 1024 and small.exceeded
        assert "MAX_RUN_MB" in messages[0]
        again = talk(proxy, f"CONNECT 127.0.0.1:{site.port} HTTP/1.1", ["Host: x"], read_for=2)
        assert again.startswith(b"HTTP/1.1 403")
    finally:
        site.stop()


def test_chromium_is_started_with_only_the_guard_as_its_way_out(make_proxy, monkeypatch):
    from app.engine.spider import crawl_settings
    from app.models import PageSource

    monkeypatch.setattr(config, "PROXY_URL", "http://login:very-secret-pw@gw.example.test:823")
    source = PageSource.model_validate({"start_url": "https://a.test/", "mode": "browser", "use_proxy": True})
    proxy = make_proxy(browserguard.Upstream.from_url(config.PROXY_URL))
    launch = crawl_settings(source, False, proxy)["PLAYWRIGHT_LAUNCH_OPTIONS"]
    assert launch["proxy"]["server"] == f"http://127.0.0.1:{proxy.port}"
    assert "very-secret-pw" not in str(launch) and "gw.example.test" not in str(launch)
    with pytest.raises(RuntimeError, match="guard"):
        crawl_settings(source, False)  # browser mode cannot be set up without the guard


# ---------------------------------------------------------------- a real Chromium

PAGE_WITH_TRAPS = """<html><body><h1 id="ok">Loaded fine</h1>
<iframe src="http://127.0.0.1:{v}/from-iframe"></iframe>
<script src="http://127.0.0.1:{v}/from-script.js"></script>
<script>
fetch("http://127.0.0.1:{v}/from-fetch").catch(() => {{}});
fetch("http://localhost:{v}/from-localhost").catch(() => {{}});
fetch("http://169.254.169.254/latest/meta-data/").catch(() => {{}});
const request = new XMLHttpRequest(); request.open("GET", "http://[::1]:{v}/from-xhr"); request.send();
</script></body></html>"""


def test_chromium_cannot_reach_private_places_from_a_page(victim):
    page = Site({"/": lambda handler: reply(handler, 200, PAGE_WITH_TRAPS.format(v=victim.port).encode())})
    try:
        result = probe({"start_url": page.url + "/", "mode": "browser", "obey_robots": False}, allow=[page.allow], timeout=120)
        assert result["page"] and "Loaded fine" in result["page"]["html"], result
        time.sleep(1)  # let any late request arrive
        assert victim.requests == [], victim.requests
        assert "Refused a browser request" in result["log"]
    finally:
        page.stop()


def test_the_trap_page_does_reach_a_server_that_is_allowed(victim):
    """Control for the test above: if the victim IS allowed, the same page does hit it - so the
    empty request list above really is the guard's doing, not a page that never tried."""
    page = Site({"/": lambda handler: reply(handler, 200, PAGE_WITH_TRAPS.format(v=victim.port).encode())})
    try:
        probe({"start_url": page.url + "/", "mode": "browser", "obey_robots": False}, allow=[page.allow, victim.allow], timeout=120)
        time.sleep(1)
        assert {"/from-iframe", "/from-script.js", "/from-fetch"} <= set(victim.paths())
    finally:
        page.stop()


def test_chromium_does_not_follow_a_redirect_to_a_private_place(victim):
    site = Site({"/go": redirect(f"http://127.0.0.1:{victim.port}/secret")})
    try:
        result = probe({"start_url": site.url + "/go", "mode": "browser", "obey_robots": False}, allow=[site.allow], timeout=120)
        assert "your own computer" in result["error"], result
        assert result["page"] is None
        assert victim.requests == []
    finally:
        site.stop()


@pytest.mark.parametrize("address", ["http://169.254.169.254/latest/meta-data/", "http://192.168.1.1/", "http://localhost:9/"])
def test_chromium_refuses_private_start_addresses(address):
    result = probe({"start_url": address, "mode": "browser", "obey_robots": False}, timeout=120)
    assert "not a public website" in result["error"] or "own computer or network" in result["error"], result


def test_chromium_cannot_be_tricked_by_a_name_that_points_inside(victim):
    result = probe({"start_url": f"http://rebind.example.test:{victim.port}/secret", "mode": "browser", "obey_robots": False},
                   dns={"rebind.example.test": [["127.0.0.1"]]}, timeout=120)
    assert "points at your own computer" in result["error"], result
    assert victim.requests == []


def test_chromium_stops_a_response_over_the_size_limit():
    sent: list[int] = []
    site = Site({"/": streaming(30, sent, declared=True)})
    try:
        result = probe({"start_url": site.url + "/", "mode": "browser", "obey_robots": False}, allow=[site.allow],
                       env={"MAX_RESPONSE_MB": "1"}, timeout=120)
        assert "larger than the limit of 1 MB" in result["error"], result
        assert sum(sent) < 20 * 1024 * 1024
    finally:
        site.stop()


def test_chromium_stops_when_the_run_budget_is_used_up():
    site = Site({"/": streaming(30, [], declared=False)})
    try:
        result = probe({"start_url": site.url + "/", "mode": "browser", "obey_robots": False}, allow=[site.allow],
                       env={"MAX_RESPONSE_MB": "100", "MAX_RUN_MB": "10"}, timeout=120)
        assert "MAX_RUN_MB" in result["error"], result
    finally:
        site.stop()


def test_the_guard_stops_listening_when_it_is_stopped(budget):
    proxy = browserguard.GuardProxy(budget).start()
    socket.create_connection(("127.0.0.1", proxy.port), timeout=2).close()
    proxy.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", proxy.port), timeout=2)
