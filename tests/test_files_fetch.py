"""Getting a data file from a web address (app/files/fetch.py): every connection goes through the network guard, robots.txt
is respected, a login helper can be used, and everything that goes wrong is explained in plain words."""

import socket

import httpx
import pytest
from certs import Authority
from netsupport import Site, redirect, reply, streaming

from app import config, netguard
from app.files import fetch
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE, Limits

CSV = b"id,name\n1,Alpha\n2,Beta\n"
DNS = {"files.test": ["127.0.0.1"]}


@pytest.fixture
def fake_dns(monkeypatch):
    real = socket.getaddrinfo

    def getaddrinfo(host, port, *args, **kwargs):
        if host in DNS:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in DNS[host]]
        return real(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def csv_route(name=None, content=CSV, content_type="text/csv; charset=utf-8"):
    disposition = [("Content-Disposition", f'attachment; filename="{name}"')] if name else []
    return lambda handler: reply(handler, 200, content, content_type, disposition)


def get(site, path="/data.csv", folder=None, **options):
    return fetch.download(site.url + path, folder, **{"obey_robots": False, **options})


@pytest.fixture
def folder(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    return work


# ---------------------------------------------------------------- a normal download

def test_a_file_is_downloaded_with_its_name_type_and_size(allow, folder):
    site = Site({"/data.csv": csv_route("permits-2026.csv")})
    allow(site)
    got = get(site, folder=folder)
    assert got.path == folder / "data.bin" and got.path.read_bytes() == CSV
    assert got.name == "permits-2026.csv" and got.content_type == "text/csv" and got.size == len(CSV)
    assert got.status == 200 and got.url == site.url + "/data.csv"
    assert [p.name for p in folder.iterdir()] == ["data.bin"], "no part file may be left behind"


@pytest.mark.parametrize("disposition, expected", [
    ('attachment; filename="report 2026.csv"', "report 2026.csv"),
    ("attachment; filename=report.csv", "report.csv"),
    ("attachment; filename*=UTF-8''%D9%85%D9%84%D9%81.csv", "ملف.csv"),
    ('attachment; filename="old.csv"; filename*=UTF-8\'\'new%20name.csv', "new name.csv"),
    ('attachment; filename="../../etc/passwd"', "passwd"),
    ('attachment; filename="a\\b\\c.csv"', "c.csv"),
    ("inline", "data.csv"),
    ("", "data.csv"),
])
def test_the_name_comes_from_the_server_else_from_the_address(allow, folder, disposition, expected):
    site = Site({"/data.csv": lambda h: reply(h, 200, CSV, "text/csv", [("Content-Disposition", disposition)]
                                              if disposition else [])})
    allow(site)
    assert get(site, folder=folder).name == expected


def test_an_address_with_no_file_name_is_named_after_the_site(allow, folder):
    site = Site({"/": csv_route()})
    allow(site)
    assert get(site, "/", folder=folder).name == "127.0.0.1"


def test_the_content_type_is_reduced_to_its_type(allow, folder):
    site = Site({"/data.csv": csv_route(content_type="Text/CSV ; Charset=UTF-8")})
    allow(site)
    assert get(site, folder=folder).content_type == "text/csv"


def test_redirects_are_followed_and_the_final_address_is_reported(allow, folder):
    site = Site({"/old": redirect("/new"), "/new": redirect("/data.csv"), "/data.csv": csv_route("d.csv")})
    allow(site)
    got = get(site, "/old", folder=folder)
    assert got.url == site.url + "/data.csv" and got.path.read_bytes() == CSV


def test_a_redirect_loop_is_stopped(allow, folder):
    site = Site({"/a": redirect("/b"), "/b": redirect("/a")})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, "/a", folder=folder)
    assert caught.value.code == "network" and "redirect" in caught.value.message.lower()
    assert list(folder.iterdir()) == []


# ---------------------------------------------------------------- the login helper

def test_parameters_are_sent_but_never_kept_in_the_reported_address(allow, folder):
    site = Site({"/data.csv": csv_route()})
    allow(site)
    got = get(site, "/data.csv?year=2026", folder=folder, params={"api_key": "KEY-12345", "year": "2027"})
    asked = site.requests[-1]["path"]
    assert "api_key=KEY-12345" in asked and "year=2027" in asked and "year=2026" not in asked
    assert "KEY-12345" not in got.url and "api_key" not in got.url and "year=2026" not in got.url


def test_parameters_are_removed_from_the_final_address_after_a_redirect(allow, folder):
    site = Site({"/start": redirect("/data.csv?api_key=KEY-12345&page=1"), "/data.csv": csv_route()})
    allow(site)
    got = get(site, "/start", folder=folder, params={"api_key": "KEY-12345"})
    assert "KEY-12345" not in got.url and got.url.endswith("page=1")


def test_headers_are_sent_with_the_request(allow, folder):
    site = Site({"/data.csv": csv_route()})
    allow(site)
    get(site, folder=folder, headers={"X-Demo-Key": "demo-secret-key", "Authorization": "Bearer abc"})
    sent = site.requests[-1]["headers"]
    assert sent["x-demo-key"] == "demo-secret-key" and sent["authorization"] == "Bearer abc"


def test_login_headers_are_not_sent_to_another_site_after_a_redirect(allow, folder):
    other = Site({"/data.csv": csv_route()})
    site = Site({"/go": redirect(other.url + "/data.csv")})
    allow(site, other)
    got = get(site, "/go", folder=folder, headers={"X-Demo-Key": "demo-secret-key", "Authorization": "Bearer abc"})
    assert got.path.read_bytes() == CSV
    assert "x-demo-key" in site.requests[0]["headers"]
    arrived = other.requests[-1]["headers"]
    assert "x-demo-key" not in arrived and "authorization" not in arrived, arrived


# ---------------------------------------------------------------- when the server says no

@pytest.mark.parametrize("status, words", [
    (401, "login"), (403, "refused"), (404, "no file at that address"), (410, "no file at that address"),
    (429, "too many requests"), (500, "error 500"), (503, "error 503"),
])
def test_an_error_from_the_server_is_explained_and_leaves_nothing_behind(allow, folder, status, words):
    site = Site({"/data.csv": lambda h: reply(h, status, b"nope", "text/plain")})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder)
    assert caught.value.code == "network" and words in caught.value.message.lower(), caught.value.message
    assert list(folder.iterdir()) == []


def test_a_refusal_does_not_suggest_getting_around_it(allow, folder):
    site = Site({"/data.csv": lambda h: reply(h, 403, b"no", "text/plain")})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder)
    assert "doesn't get around access restrictions" in caught.value.message


def test_a_server_that_cannot_be_reached_is_explained(folder):
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    with pytest.raises(FileProblem):
        fetch.download(f"http://127.0.0.1:{port}/data.csv", folder, obey_robots=False)
    assert list(folder.iterdir()) == []


def test_a_slow_server_is_reported_as_slow(monkeypatch, folder):
    def slow(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(netguard, "guarded_download", slow)
    with pytest.raises(FileProblem) as caught:
        fetch.download("https://example.com/data.csv", folder, obey_robots=False)
    assert caught.value.code == "network" and "too long" in caught.value.message


# ---------------------------------------------------------------- size

def test_a_file_over_the_limit_is_stopped_while_it_downloads(allow, folder):
    sent = []
    site = Site({"/data.csv": streaming(300, sent)})  # 300 MB, no Content-Length
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, limits=Limits(download_bytes=MEGABYTE))
    assert caught.value.code == "too_large" and "MAX_DOWNLOAD_MB" in caught.value.message and "1 MB" in caught.value.message
    assert sum(sent) < 60 * MEGABYTE, "the download must stop long before the 300 MB the site wanted to send"
    assert list(folder.iterdir()) == []


def test_a_file_that_announces_it_is_too_big_is_refused_before_it_is_read(allow, folder):
    sent = []
    site = Site({"/data.csv": streaming(300, sent, declared=True)})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, limits=Limits(download_bytes=MEGABYTE))
    assert caught.value.code == "too_large" and "MAX_DOWNLOAD_MB" in caught.value.message
    assert sum(sent) < 60 * MEGABYTE, "the body of a file that announced its size must not be downloaded"
    assert list(folder.iterdir()) == []


def test_a_file_just_under_the_limit_is_accepted(allow, folder):
    body = b"x" * (MEGABYTE - 1)
    site = Site({"/data.csv": csv_route(content=body)})
    allow(site)
    assert get(site, folder=folder, limits=Limits(download_bytes=MEGABYTE)).size == len(body)


# ---------------------------------------------------------------- robots.txt

def with_robots(text, status=200, extra=None):
    routes = {"/robots.txt": lambda h: reply(h, status, text.encode(), "text/plain"), "/data.csv": csv_route(),
              "/open/data.csv": csv_route(), "/private/data.csv": csv_route(), **(extra or {})}
    return Site(routes)


def test_a_file_robots_txt_disallows_is_not_downloaded(allow, folder):
    site = with_robots("User-agent: *\nDisallow: /private/\n")
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, "/private/data.csv", folder=folder, obey_robots=True)
    assert caught.value.code == "robots" and "untick" in caught.value.message.lower()
    assert "/private/data.csv" not in site.paths(), "the disallowed file itself must never be requested"
    assert get(site, "/open/data.csv", folder=folder, obey_robots=True).path.read_bytes() == CSV


def test_a_rule_for_this_program_by_name_is_followed(allow, folder):
    site = with_robots("User-agent: ScrapeDesk\nDisallow: /\n")
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, obey_robots=True)
    assert caught.value.code == "robots"


def test_a_rule_for_another_program_is_not_ours(allow, folder):
    site = with_robots("User-agent: Googlebot\nDisallow: /\n")
    allow(site)
    assert get(site, folder=folder, obey_robots=True).size == len(CSV)


def test_without_a_robots_txt_everything_is_allowed(allow, folder):
    for status in (404, 410, 403, 401):
        site = with_robots("", status)
        allow(site)
        assert get(site, folder=folder, obey_robots=True).size == len(CSV), status


@pytest.mark.parametrize("status", [404, 403])
def test_what_an_error_page_says_where_robots_txt_should_be_is_not_a_rule(allow, folder, status):
    """RFC 9309: when robots.txt is unavailable (any 4xx) the site has set no rules. A "not found" page that happens to
    contain rule-like lines is a page, not rules."""
    site = with_robots("User-agent: *\nDisallow: /\n", status)
    allow(site)
    assert get(site, folder=folder, obey_robots=True).size == len(CSV)


@pytest.mark.parametrize("address", ["http://169.254.169.254/data.csv", "http://10.0.0.5/data.csv", "http://localhost/data.csv",
                                     "file:///etc/passwd"])
def test_the_robots_check_itself_refuses_an_address_the_guard_refuses(address):
    """robots_problem() can be asked about any address: for one that may not be contacted it says why and connects to
    nothing, instead of saying "allowed"."""
    with pytest.raises(netguard.BlockedDestination) as blocked:
        netguard.check_url(address)
    assert fetch.robots_problem(address) == blocked.value.message != ""


@pytest.mark.parametrize("status", [500, 502, 503])
def test_a_broken_robots_txt_means_the_file_is_not_fetched(allow, folder, status):
    site = with_robots("", status)
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, obey_robots=True)
    assert caught.value.code == "robots" and "can't tell" in caught.value.message
    assert "/data.csv" not in site.paths()


def test_an_unreadable_robots_txt_means_the_file_is_not_fetched(allow, folder):
    site = with_robots("")
    site.routes["/robots.txt"] = lambda h: reply(h, 200, b"x" * (fetch.ROBOTS_BYTES + 10), "text/plain")
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, obey_robots=True)
    assert caught.value.code == "robots"
    assert "/data.csv" not in site.paths()


def test_robots_txt_is_not_asked_for_when_the_person_unticked_the_option(allow, folder):
    site = with_robots("User-agent: *\nDisallow: /\n")
    allow(site)
    assert get(site, folder=folder, obey_robots=False).size == len(CSV)
    assert "/robots.txt" not in site.paths()


def test_robots_txt_is_checked_for_the_address_that_was_typed(allow, folder):
    site = with_robots("User-agent: *\nDisallow: /private/\n", extra={"/go": redirect("/open/data.csv")})
    allow(site)
    assert get(site, "/go", folder=folder, obey_robots=True).size == len(CSV)


def test_redirect_to_disallowed_file_is_refused(allow, folder):
    site = with_robots("User-agent: *\nDisallow: /private/\n", extra={"/go": redirect("/private/data.csv")})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, "/go", folder=folder, obey_robots=True)
    assert caught.value.code == "robots" and "/private/data.csv" not in site.paths()
    assert not list(folder.iterdir())


def test_file_redirect_checks_new_origin_without_credentials(allow, folder):
    other = with_robots("User-agent: *\nDisallow: /data.csv\n")
    site = with_robots("", extra={"/go": redirect(other.url + "/data.csv")})
    allow(site, other)
    with pytest.raises(FileProblem) as caught:
        get(site, "/go", folder=folder, obey_robots=True, headers={"X-Demo-Key": "demo-secret-key"})
    assert caught.value.code == "robots" and other.paths() == ["/robots.txt"]
    assert "x-demo-key" not in other.requests[0]["headers"]


def test_rate_limited_rules_stop_download(allow, folder):
    site = with_robots("", 429)
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder, obey_robots=True)
    assert caught.value.code == "robots" and site.paths() == ["/robots.txt"]


# ---------------------------------------------------------------- the network guard

@pytest.mark.parametrize("address", [
    "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/data.csv", "http://192.168.1.1/data.csv",
    "http://127.0.0.1:9/data.csv", "http://localhost/data.csv", "http://[::1]/data.csv", "http://0.0.0.0/data.csv",
    "http://2130706433/data.csv", "http://0x7f.0.0.1/data.csv", "http://[::ffff:127.0.0.1]/data.csv",
    "file:///etc/passwd", "ftp://example.com/data.csv", "gopher://example.com/x", "javascript:alert(1)",
    "http://user:password@example.com/data.csv",
])
@pytest.mark.parametrize("obey_robots", [True, False])
def test_addresses_on_this_computer_or_private_networks_are_refused_before_any_connection(address, obey_robots, folder):
    with pytest.raises(FileProblem) as caught:
        fetch.download(address, folder, obey_robots=obey_robots)
    assert caught.value.code in ("unsafe", "robots"), (address, caught.value.code, caught.value.message)
    assert list(folder.iterdir()) == []


def test_a_redirect_to_a_private_address_is_refused(allow, folder):
    site = Site({"/go": redirect("http://169.254.169.254/latest/meta-data/")})
    allow(site)
    with pytest.raises(FileProblem) as caught:
        get(site, "/go", folder=folder)
    assert caught.value.code == "unsafe"
    assert list(folder.iterdir()) == []


def test_a_redirect_to_another_port_on_this_computer_is_refused(allow, folder):
    secret = Site({"/data.csv": csv_route()})  # running here, but not on the list of allowed servers
    site = Site({"/go": redirect(secret.url + "/data.csv")})
    allow(site)
    try:
        with pytest.raises(FileProblem) as caught:
            get(site, "/go", folder=folder)
        assert caught.value.code == "unsafe" and secret.requests == [], "the forbidden server must never be contacted"
    finally:
        secret.stop()


def test_a_name_that_points_at_this_computer_is_refused(folder, fake_dns):
    with pytest.raises(FileProblem) as caught:
        fetch.download("http://files.test/data.csv", folder, obey_robots=False)
    assert caught.value.code == "unsafe"


# ---------------------------------------------------------------- HTTPS

def secure(tmp_path, allow, fake_dns):
    authority = Authority(tmp_path)
    site = Site({"/data.csv": csv_route("secure.csv"), "/robots.txt": lambda h: reply(h, 404, b"", "text/plain")},
                certificate=authority.issue("files.test"), host="files.test")
    allow(site)
    return authority, site


def test_a_certificate_from_an_unknown_authority_is_refused(tmp_path, allow, fake_dns, folder, monkeypatch):
    monkeypatch.setattr(config, "CA_BUNDLE", "")
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    _, site = secure(tmp_path, allow, fake_dns)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder)
    assert caught.value.code == "network" and "CA_BUNDLE" in caught.value.message, caught.value.message
    assert list(folder.iterdir()) == []


def test_a_certificate_from_an_authority_the_owner_added_is_accepted(tmp_path, allow, fake_dns, folder, monkeypatch):
    authority, site = secure(tmp_path, allow, fake_dns)
    monkeypatch.setattr(config, "CA_BUNDLE", str(authority.pem))
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    got = get(site, folder=folder, obey_robots=True)  # robots.txt is read over HTTPS, verified, too
    assert got.name == "secure.csv" and got.path.read_bytes() == CSV


def test_a_certificate_for_another_name_is_refused_even_from_a_trusted_authority(tmp_path, allow, fake_dns, folder,
                                                                              monkeypatch):
    authority = Authority(tmp_path)
    site = Site({"/data.csv": csv_route()}, certificate=authority.issue("other.test"), host="files.test")
    allow(site)
    monkeypatch.setattr(config, "CA_BUNDLE", str(authority.pem))
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    with pytest.raises(FileProblem) as caught:
        get(site, folder=folder)
    assert caught.value.code == "network"
    assert list(folder.iterdir()) == []


# ---------------------------------------------------------------- the helpers

def test_parameters_are_added_and_replace_the_ones_with_the_same_name():
    assert fetch.with_params("https://x.test/a.csv", None) == "https://x.test/a.csv"
    assert fetch.with_params("https://x.test/a.csv", {"k": "v"}) == "https://x.test/a.csv?k=v"
    assert fetch.with_params("https://x.test/a.csv?k=old&p=1", {"k": "new"}) == "https://x.test/a.csv?p=1&k=new"
    assert fetch.with_params("https://x.test/a?x=1#part", {"k": "a b&c"}) == "https://x.test/a?x=1&k=a+b%26c#part"
    assert fetch.with_params("https://x.test/a?flag", {"k": "v"}) == "https://x.test/a?flag=&k=v"


def test_parameters_are_taken_out_again():
    assert fetch.without_params("https://x.test/a.csv?k=v&p=1", {"k": "v"}) == "https://x.test/a.csv?p=1"
    assert fetch.without_params("https://x.test/a.csv?k=v", {"k": "v"}) == "https://x.test/a.csv"
    assert fetch.without_params("https://x.test/a.csv?k=v", None) == "https://x.test/a.csv?k=v"
    roundtrip = fetch.without_params(fetch.with_params("https://x.test/a?p=1", {"k": "s e c"}), {"k": "s e c"})
    assert roundtrip == "https://x.test/a?p=1"


@pytest.mark.parametrize("status, words", [(401, "login"), (403, "access restrictions"), (404, "404"), (410, "404"),
                                            (429, "too many"), (418, "error 418")])
def test_every_status_has_a_plain_explanation(status, words):
    assert words in fetch.explain_status(status).lower()
