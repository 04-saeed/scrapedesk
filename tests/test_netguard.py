"""The rules that decide which addresses ScrapeDesk may contact (app/netguard.py), without any scraper:
address classification, address parsing, the explicit exceptions, DNS pinning, redirects and size limits."""

import ipaddress
import threading
import time

import pytest
from netsupport import Site, redirect, reply, streaming

from app import config, netguard
from app.netguard import AllowRule, BlockedDestination, Policy


@pytest.fixture(autouse=True)
def strict_defaults(monkeypatch):
    """No test exemption unless a test asks for one: this is how the app behaves for a person."""
    monkeypatch.delenv(netguard.TEST_ENV, raising=False)
    monkeypatch.setenv(netguard.APP_PORT_ENV, "8123")
    monkeypatch.setattr(config, "PROXY_URL", "")


def blocked(url, **kwargs) -> BlockedDestination:
    with pytest.raises(BlockedDestination) as problem:
        netguard.check_url(url, **kwargs)
    return problem.value


# ---------------------------------------------------------------- which addresses are public

NOT_PUBLIC = [
    "127.0.0.1", "127.9.9.9", "0.0.0.0", "10.0.0.1", "10.255.255.255", "172.16.5.4", "172.31.255.255", "192.168.1.1",
    "169.254.169.254", "169.254.0.1", "100.64.0.1", "100.127.255.255", "192.0.0.8", "198.18.0.1", "192.0.2.1",
    "198.51.100.7", "203.0.113.5", "224.0.0.1", "239.255.255.250", "240.0.0.1", "255.255.255.255",
    "::1", "::", "fe80::1", "fc00::1", "fd12:3456:789a::1", "ff02::1", "2001:db8::1",
    "::ffff:127.0.0.1", "::ffff:10.0.0.1", "::ffff:169.254.169.254", "::ffff:192.168.0.9",
    "64:ff9b::7f00:1", "64:ff9b::a00:1", "2002:7f00:1::", "2002:c0a8:101::", "2001:0:7f00:1::",
]
PUBLIC = ["93.184.216.34", "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111", "2001:4860:4860::8888", "::ffff:8.8.8.8",
          "64:ff9b::808:808"]


@pytest.mark.parametrize("address", NOT_PUBLIC)
def test_non_public_addresses_are_recognised(address):
    assert netguard.forbidden_kind(ipaddress.ip_address(address)), address


@pytest.mark.parametrize("address", PUBLIC)
def test_public_addresses_are_allowed(address):
    assert netguard.forbidden_kind(ipaddress.ip_address(address)) is None, address


# ---------------------------------------------------------------- reading addresses

@pytest.mark.parametrize("spelling", [
    "2130706433", "0x7f000001", "0x7f.0.0.1", "0177.0.0.1", "127.1", "127.0.1", "0", "0x0", "017700000001",
    "3232235777", "2852039166",  # 192.168.1.1 and 169.254.169.254 as single numbers
])
def test_unusual_ways_of_writing_an_ip_address_are_understood(spelling):
    assert netguard.parse_ip_literal(spelling) is not None
    assert blocked(f"http://{spelling}/").code == "address"


BLOCKED_ADDRESSES = [
    "http://127.0.0.1/", "http://127.0.0.1:8123/api/scrapers", "http://127.0.0.1:8123/", "http://localhost/",
    "http://LOCALHOST./", "http://localhost:8123/api/runs", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
    "http://[::ffff:7f00:1]/", "http://[::]/", "http://0.0.0.0/", "http://10.1.2.3/", "http://192.168.0.10:8080/",
    "http://172.16.0.1/", "http://169.254.169.254/latest/meta-data/", "http://[fe80::1]/", "http://[fd00::1]/",
    "http://metadata.google.internal/", "http://metadata/", "http://printer.local/", "http://intranet/",
    "http://service.internal/", "http://nas.lan/", "http://router.home.arpa/", "http://100.64.0.1/",
    "http://[64:ff9b::a00:1]/", "https://[2002:7f00:1::]/", "http://host.docker.internal/",
]


@pytest.mark.parametrize("url", BLOCKED_ADDRESSES)
def test_private_and_local_destinations_are_refused(url):
    problem = blocked(url)
    assert problem.code in ("address", "name") and "public" in problem.message


@pytest.mark.parametrize(("url", "code"), [
    ("file:///etc/passwd", "scheme"), ("ftp://example.com/x", "scheme"), ("gopher://example.com/", "scheme"),
    ("data:text/html,hi", "scheme"), ("javascript:alert(1)", "scheme"), ("example.com/path", "scheme"),
    ("http://user:pw@example.com/", "credentials"), ("http://user@example.com/", "credentials"),
    ("http://example.com@evil.example/", "credentials"), ("http:///path", "host"),
    ("http://example.com:99999/", "url"), ("http://a..b/", "host"), ("http://-bad.example/", "host"),
    ("http://exa mple.com/", "host"), ("http://" + "a" * 300 + ".com/", "host"), ("http://example.com/" + "a" * 2100, "url"),
])
def test_malformed_and_unsupported_addresses_are_refused(url, code):
    assert blocked(url).code == code


@pytest.mark.parametrize("url", [
    "https://example.com/", "http://93.184.216.34/page?x=1", "https://[2606:4700:4700::1111]/", "http://example.com:8080/",
    "https://www.wikipedia.org/wiki/Web_scraping", "https://xn--bcher-kva.example/", "https://münchen.example/",
])
def test_public_addresses_pass_the_checks_that_need_no_lookup(url):
    assert netguard.check_url(url).host


def test_names_are_written_in_one_canonical_form():
    assert netguard.check_url("https://EXAMPLE.com./a").host == "example.com"
    assert netguard.check_url("https://münchen.example/").host == "xn--mnchen-3ya.example"
    assert netguard.check_url("http://[2606:4700:4700::1111]:81/").host == "2606:4700:4700::1111"


def test_paths_are_normalised_before_a_rule_looks_at_them():
    assert netguard.normalise_path("/demo/../api/x") == "/api/x"
    assert netguard.normalise_path("/demo/%2e%2e/api") == "/api"
    assert netguard.normalise_path("/demo/%252e%252e/api") == "/api"
    assert netguard.normalise_path("/demo\\..\\api") == "/api"
    assert netguard.normalise_path("") == "/"


# ---------------------------------------------------------------- the explicit exceptions

def test_by_default_only_the_practice_site_on_the_apps_own_port_is_reachable():
    for url in ("http://127.0.0.1:8123/demo/shop", "http://localhost:8123/demo/api/businesses",
                "http://[::1]:8123/robots.txt", "http://127.0.0.1:8123/demo"):
        assert netguard.check_url(url).host in ("127.0.0.1", "localhost", "::1")


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8123/", "http://127.0.0.1:8123/api/scrapers", "http://127.0.0.1:8123/api/runs/1/export",
    "http://127.0.0.1:8123/demonstration", "http://127.0.0.1:8123/demo/../api/scrapers",
    "http://127.0.0.1:8123/demo/%2e%2e/api/scrapers", "http://127.0.0.1:8123/demo/%252e%252e/api/scrapers",
    "http://127.0.0.1:8123/DEMO/shop", "http://127.0.0.1:8124/demo/shop", "http://127.0.0.1:80/demo/shop",
    "http://10.0.0.5:8123/demo/shop",  # the exception is for this computer's own loopback names only
])
def test_the_exception_for_the_practice_site_is_narrow(url):
    blocked(url)


def test_a_tunnel_to_the_practice_site_is_not_allowed():
    """A tunnel (HTTPS through the browser's guard) hides its paths, so an exception limited to /demo can't apply."""
    blocked("https://127.0.0.1:8123/demo/shop", tunnel=True)
    with pytest.raises(BlockedDestination):
        netguard.check_endpoint("127.0.0.1", 8123, None)
    assert netguard.check_endpoint("127.0.0.1", 8123, "/demo/shop") == "127.0.0.1"  # a plain request shows its path


def test_without_the_test_setting_local_servers_stay_blocked(monkeypatch):
    blocked("http://127.0.0.1:9999/anything")
    monkeypatch.setenv(netguard.TEST_ENV, "127.0.0.1:9999")
    assert netguard.check_url("http://127.0.0.1:9999/anything").port == 9999  # the explicit, isolated test exception
    blocked("http://127.0.0.1:9998/anything")
    blocked("http://10.0.0.1:9999/anything")
    monkeypatch.delenv(netguard.TEST_ENV)
    blocked("http://127.0.0.1:9999/anything")  # read each time: nothing is remembered


def test_a_nonsense_test_setting_allows_nothing(monkeypatch):
    for value in ("", "garbage", "127.0.0.1", "127.0.0.1:0", "127.0.0.1:99999", ":80", "[::1"):
        monkeypatch.setenv(netguard.TEST_ENV, value)
        blocked("http://127.0.0.1:80/")


def test_the_configured_proxy_may_be_local_but_nothing_else_is(monkeypatch):
    monkeypatch.setattr(config, "PROXY_URL", "http://login:secret@127.0.0.1:3128")
    policy = netguard.current_policy()
    assert policy.trusts_proxy("127.0.0.1", 3128) and not policy.trusts_proxy("127.0.0.1", 3129)
    assert netguard.vet("127.0.0.1", 3128, ["127.0.0.1"], policy) == ["127.0.0.1"]
    with pytest.raises(BlockedDestination):
        netguard.vet("127.0.0.1", 3129, ["127.0.0.1"], policy)
    blocked("http://127.0.0.1:3128/")  # trusting it as a proxy does not make it a place to scrape


# ---------------------------------------------------------------- names that point inside

def test_a_name_is_refused_if_any_of_its_addresses_is_not_public():
    assert netguard.vet("example.com", 80, ["93.184.216.34", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"])
    for answer in (["93.184.216.34", "10.0.0.5"], ["127.0.0.1"], ["::1", "93.184.216.34"], ["169.254.169.254"],
                   ["::ffff:192.168.1.1"], ["64:ff9b::7f00:1"]):
        with pytest.raises(BlockedDestination) as problem:
            netguard.vet("rebind.example", 80, answer)
        assert "points at" in problem.value.message
    for answer in ([], ["not an address"], ["93.184.216.34", ""]):
        with pytest.raises(BlockedDestination):
            netguard.vet("rebind.example", 80, answer)


def test_a_refusal_is_remembered_for_the_error_message():
    with pytest.raises(BlockedDestination):
        netguard.vet("remembered.example", 80, ["10.0.0.5"])
    assert "10.0.0.5" in netguard.explain_block("REMEMBERED.example.")
    assert "10.0.0.5" in netguard.last_block()
    netguard.clear_block("remembered.example")
    assert netguard.explain_block("remembered.example") == ""


def test_credentials_stay_with_the_site_they_were_meant_for():
    first = netguard.parse_url("http://api.example.com/a")
    assert netguard.same_site(first, netguard.parse_url("http://api.example.com/b?x=1"))
    assert netguard.same_site(first, netguard.parse_url("https://api.example.com/b"))  # http -> https upgrade
    assert not netguard.same_site(netguard.parse_url("https://api.example.com/"), netguard.parse_url("http://api.example.com/"))
    assert not netguard.same_site(first, netguard.parse_url("http://other.example.com/a"))
    assert not netguard.same_site(first, netguard.parse_url("http://api.example.com:8080/a"))
    assert not netguard.same_site(first, netguard.parse_url("http://api.example.com.evil.test/a"))


# ---------------------------------------------------------------- downloading, with every rule applied

def allow(*sites_or_hosts) -> Policy:
    rules = []
    for item in sites_or_hosts:
        host, port = ("127.0.0.1", item.port) if isinstance(item, Site) else item
        rules.append(AllowRule("test", frozenset({host}), port))
    return Policy(tuple(rules))


@pytest.fixture
def sites():
    made: list[Site] = []

    def make(routes):
        site = Site(routes)
        made.append(site)
        return site

    yield make
    for site in made:
        site.stop()


def test_a_connection_goes_to_the_checked_address_with_one_lookup_only(sites, monkeypatch):
    """DNS rebinding: a name that answers differently the second time must not matter."""
    site = sites({"/": lambda handler: reply(handler, 200, b"hello")})
    answers = iter([["127.0.0.1"], ["10.0.0.5"], ["169.254.169.254"]])
    lookups = []
    monkeypatch.setattr(netguard, "resolve", lambda host, port: lookups.append(host) or next(answers))
    result = netguard.guarded_get(f"http://rebind.example:{site.port}/page", policy=allow(("rebind.example", site.port)))
    assert result.body == b"hello" and lookups == ["rebind.example"]
    assert site.requests[0]["headers"]["host"] == f"rebind.example:{site.port}"  # the site still sees its own name


def test_a_name_that_resolves_inside_is_refused_before_any_connection(sites, monkeypatch):
    site = sites({"/": lambda handler: reply(handler, 200, b"secret")})
    monkeypatch.setattr(netguard, "resolve", lambda host, port: ["93.184.216.34", "127.0.0.1"])
    with pytest.raises(BlockedDestination, match="points at"):
        netguard.guarded_get(f"http://mixed.example:{site.port}/", policy=Policy())
    assert site.requests == []


def test_the_response_is_not_compressed_so_its_size_is_honest(sites):
    site = sites({"/": lambda handler: reply(handler, 200, b"x")})
    netguard.guarded_get(site.url + "/", policy=allow(site))
    assert site.requests[0]["headers"]["accept-encoding"] == "identity"


def test_every_redirect_is_checked_before_it_is_followed(sites):
    inside = sites({"/": lambda handler: reply(handler, 200, b"private data")})
    start = sites({
        "/to-metadata": redirect("http://169.254.169.254/latest/meta-data/"),
        "/to-loopback": redirect(inside.url + "/"),
        "/to-file": redirect("file:///etc/passwd"),
        "/to-userinfo": redirect("http://user:pw@example.com/"),
        "/to-name": redirect("http://printer.local/"),
        "/to-v6": redirect("http://[::ffff:7f00:1]/"),
        "/to-numeric": redirect("http://2130706433/"),
    })
    for path in ("to-metadata", "to-loopback", "to-file", "to-userinfo", "to-name", "to-v6", "to-numeric"):
        with pytest.raises(BlockedDestination):
            netguard.guarded_get(f"{start.url}/{path}", policy=allow(start))  # only the first site is exempt
    assert inside.requests == []


def test_a_redirect_to_an_allowed_place_is_followed(sites):
    target = sites({"/final": lambda handler: reply(handler, 200, b"arrived")})
    start = sites({"/go": redirect(target.url + "/final")})
    result = netguard.guarded_get(start.url + "/go", policy=allow(start, target))
    assert result.body == b"arrived" and result.url == target.url + "/final" and result.redirects == [start.url + "/go"]


def test_relative_redirects_are_followed(sites):
    site = sites({"/a": redirect("/b"), "/b": lambda handler: reply(handler, 200, b"b")})
    assert netguard.guarded_get(site.url + "/a", policy=allow(site)).body == b"b"


def test_a_redirect_loop_ends(sites):
    site = sites({"/loop": redirect("/loop")})
    with pytest.raises(netguard.TooManyRedirects, match="redirected more than 2 times"):
        netguard.guarded_get(site.url + "/loop", policy=allow(site), max_redirects=2)


def test_keys_are_dropped_when_a_redirect_leaves_the_site(sites):
    elsewhere = sites({"/": lambda handler: reply(handler, 200, b"ok")})
    start = sites({"/away": redirect(elsewhere.url + "/"), "/same": redirect("/ok"), "/ok": lambda handler: reply(handler, 200, b"ok")})
    headers = {"Authorization": "Bearer abc", "Cookie": "s=1", "X-Api-Key": "k", "X-Custom": "keep"}
    netguard.guarded_get(start.url + "/away", headers=headers, policy=allow(start, elsewhere), sensitive_headers=["X-Api-Key"])
    first, arrived = start.requests[0]["headers"], elsewhere.requests[0]["headers"]
    assert first["authorization"] == "Bearer abc" and first["x-api-key"] == "k"
    assert "authorization" not in arrived and "cookie" not in arrived and "x-api-key" not in arrived
    assert arrived["x-custom"] == "keep"
    netguard.guarded_get(start.url + "/same", headers=headers, policy=allow(start))
    assert start.requests[-1]["headers"]["authorization"] == "Bearer abc"  # same site: kept


def test_a_response_is_cut_off_at_the_size_limit_while_it_streams(sites):
    sent: list[int] = []
    site = sites({"/big": streaming(8, sent)})  # 8 MB, size not announced
    with pytest.raises(netguard.DownloadTooLarge, match="MAX_RESPONSE_MB"):
        netguard.guarded_get(site.url + "/big", policy=allow(site), max_bytes=1024 * 1024)
    time.sleep(0.3)
    assert sum(sent) < 8 * 1024 * 1024  # the server was hung up on, not read to the end


def test_an_announced_size_over_the_limit_is_refused_before_reading(sites):
    sent: list[int] = []
    site = sites({"/big": streaming(8, sent, declared=True)})
    with pytest.raises(netguard.DownloadTooLarge, match="not downloaded"):
        netguard.guarded_get(site.url + "/big", policy=allow(site), max_bytes=1024 * 1024)


def test_a_response_inside_the_limit_is_returned_whole(sites):
    site = sites({"/ok": lambda handler: reply(handler, 200, b"y" * 5000)})
    assert len(netguard.guarded_get(site.url + "/ok", policy=allow(site), max_bytes=10_000).body) == 5000


def test_the_default_limits_come_from_the_settings(monkeypatch):
    monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", 123)
    site = Site({"/": lambda handler: reply(handler, 200, b"z" * 500)})
    try:
        with pytest.raises(netguard.DownloadTooLarge):
            netguard.guarded_get(site.url + "/", policy=allow(site))
    finally:
        site.stop()


def test_a_download_is_written_to_a_file_and_a_failed_one_leaves_nothing_behind(sites, tmp_path):
    sent: list[int] = []
    site = sites({"/file": lambda handler: reply(handler, 200, b"contents"), "/big": streaming(6, sent),
                  "/missing": lambda handler: reply(handler, 404, b"no"), "/boom": redirect("http://10.0.0.1/x")})
    policy = allow(site)
    good = tmp_path / "good.bin"
    netguard.guarded_download(site.url + "/file", good, policy=policy)
    assert good.read_bytes() == b"contents" and not (tmp_path / "good.bin.part").exists()
    for path, error in (("/big", netguard.DownloadTooLarge), ("/missing", netguard.BadStatus), ("/boom", BlockedDestination)):
        target = tmp_path / ("x" + path.strip("/") + ".bin")
        with pytest.raises(error):
            netguard.guarded_download(site.url + path, target, policy=policy, max_bytes=1024 * 1024)
        assert not target.exists() and not target.with_name(target.name + ".part").exists(), path
    assert sorted(path.name for path in tmp_path.iterdir()) == ["good.bin"]


def test_a_download_limit_is_separate_from_the_response_limit(monkeypatch, sites, tmp_path):
    monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", 100)
    monkeypatch.setattr(config, "MAX_DOWNLOAD_BYTES", 10_000)
    site = sites({"/": lambda handler: reply(handler, 200, b"d" * 5000)})
    netguard.guarded_download(site.url + "/", tmp_path / "ok.bin", policy=allow(site))
    assert (tmp_path / "ok.bin").stat().st_size == 5000


def test_a_slow_server_cannot_hold_a_download_forever(sites):
    release = threading.Event()

    def trickle(handler):
        handler.send_response(200)
        handler.end_headers()
        try:
            while not release.is_set():
                handler.wfile.write(b"x")
                handler.wfile.flush()
                time.sleep(0.05)
        except OSError:
            pass

    site = sites({"/slow": trickle})
    try:
        with pytest.raises(netguard.DownloadTooLarge, match="too long"):
            netguard._fetch(site.url + "/slow", headers=None, limit=10**9, setting="MAX_RESPONSE_MB", max_redirects=0,
                            timeout=5, policy=allow(site), sensitive=(), sink=lambda chunk: None, max_seconds=0.5)
    finally:
        release.set()
