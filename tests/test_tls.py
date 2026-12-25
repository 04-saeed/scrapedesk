"""HTTPS certificates are checked in every mode, and nothing can turn the check off.

Real HTTPS servers on this computer, with certificates made for the test (tests/certs.py), are loaded by
the real engine in a separate process (tests/engine_probe.py). A fake DNS answer maps the made-up name
"secure.test" to this computer, and the test exemption lets the engine reach that one port.
"""

import os
import re
import ssl
import sys
from pathlib import Path

import pytest
from certs import Authority, self_signed
from conftest import ROOT
from netsupport import Site, probe, reply

from app import config, tls
from app.engine.spider import crawl_settings
from app.models import PageSource

LIST = b"<ul><li>One</li><li>Two</li></ul>"
JSON = b'{"items": [{"name": "Alpha"}, {"name": "Beta"}]}'
NAME = "secure.test"
DNS = {NAME: [["127.0.0.1"]]}


def secure_site(certificate, routes=None) -> Site:
    return Site(routes or {"/": lambda handler: reply(handler, 200, LIST)}, certificate=certificate, host=NAME)


def load(site: Site, env: dict | None = None, **source) -> dict:
    return probe({"start_url": site.url + "/list", **source}, allow=[site.allow], dns=DNS, env=env)


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path)


# ---------------------------------------------------------------- Fast mode checks the certificate

def test_a_certificate_from_an_unknown_authority_is_refused(authority):
    site = secure_site(authority.issue(NAME))
    result = load(site)
    assert result["page"] is None
    assert "could not be verified" in result["error"] and "CA_BUNDLE" in result["error"], result["error"]
    site.stop()


def test_a_self_signed_certificate_is_refused(tmp_path):
    site = secure_site(self_signed(NAME, tmp_path))
    result = load(site)
    assert result["page"] is None and "could not be verified" in result["error"], result["error"]
    site.stop()


def test_an_expired_certificate_is_refused_even_from_a_trusted_authority(authority):
    site = secure_site(authority.issue(NAME, expired=True))
    result = load(site, env={"CA_BUNDLE": str(authority.pem)})
    assert result["page"] is None and "could not be verified" in result["error"], result["error"]
    site.stop()


def test_a_certificate_for_another_name_is_refused_even_from_a_trusted_authority(authority):
    site = secure_site(authority.issue("some-other-site.test"))
    result = load(site, env={"CA_BUNDLE": str(authority.pem)})
    assert result["page"] is None
    assert "different website name" in result["error"], result["error"]
    site.stop()


def test_an_authority_the_owner_added_is_trusted(authority):
    site = secure_site(authority.issue(NAME))
    result = load(site, env={"CA_BUNDLE": str(authority.pem)})
    assert not result["error"] and result["page"]["html"] == LIST.decode(), result
    site.stop()


def test_adding_one_authority_does_not_trust_another(tmp_path, authority):
    other = Authority(tmp_path, "an authority nobody added")
    site = secure_site(other.issue(NAME))
    result = load(site, env={"CA_BUNDLE": str(authority.pem)})
    assert result["page"] is None and "could not be verified" in result["error"], result["error"]
    site.stop()


@pytest.mark.parametrize("content", ["this is not a certificate", ""])
def test_an_unusable_ca_bundle_is_ignored_and_the_check_stays_strict(tmp_path, authority, content):
    broken = tmp_path / "broken.pem"
    broken.write_text(content)
    site = secure_site(authority.issue(NAME))
    result = load(site, env={"CA_BUNDLE": str(broken)})
    assert result["page"] is None and "could not be verified" in result["error"], result["error"]
    site.stop()


def test_a_missing_ca_bundle_is_ignored_and_the_check_stays_strict(tmp_path, authority):
    site = secure_site(authority.issue(NAME))
    result = load(site, env={"CA_BUNDLE": str(tmp_path / "does-not-exist.pem")})
    assert result["page"] is None and "could not be verified" in result["error"], result["error"]
    site.stop()


def test_api_mode_checks_certificates_too(authority):
    site = secure_site(authority.issue(NAME), {"/": lambda h: reply(h, 200, JSON, "application/json")})
    refused = load(site, mode="api")
    assert refused["page"] is None and "could not be verified" in refused["error"], refused["error"]
    trusted = load(site, env={"CA_BUNDLE": str(authority.pem)}, mode="api")
    assert not trusted["error"] and trusted["page"], trusted
    site.stop()


def test_robots_txt_is_fetched_over_a_verified_connection_too(authority):
    """With robots.txt obeyed (the default) the very first request is for /robots.txt: an unverified
    connection there would be as bad as one for the page."""
    site = secure_site(authority.issue(NAME))
    result = probe({"start_url": site.url + "/list", "obey_robots": True}, allow=[site.allow], dns=DNS)
    assert result["page"] is None and site.requests == [], (result, site.requests)
    site.stop()


# ---------------------------------------------------------------- the computer's own proxy settings are not used

def test_probe_uses_disposable_certificate_cache(authority):
    site = secure_site(authority.issue(NAME))
    try:
        result = probe({"start_url": site.url + "/list"}, allow=[site.allow], dns=DNS,
                       env={"CA_BUNDLE": str(authority.pem)})
        assert result["page"] is not None
        assert (config.DATA_DIR / "tls" / "ca-bundle.pem").is_file()
    finally:
        site.stop()


def test_the_computers_proxy_settings_are_not_used(authority):
    """Scrapy would send requests through HTTPS_PROXY / HTTP_PROXY if they were set. The guard cannot vouch for a
    proxy nobody chose for ScrapeDesk, so only PROXY_URL (from .env) counts."""
    elsewhere = Site({"/": lambda handler: reply(handler, 200, b"a proxy that must stay unused")})
    site = secure_site(authority.issue(NAME))
    settings = {"HTTPS_PROXY": elsewhere.url, "HTTP_PROXY": elsewhere.url, "ALL_PROXY": elsewhere.url,
                "https_proxy": elsewhere.url, "http_proxy": elsewhere.url, "CA_BUNDLE": str(authority.pem)}
    result = probe({"start_url": site.url + "/list"}, allow=[site.allow, elsewhere.allow], dns=DNS, env=settings)
    assert not result["error"] and result["page"], result
    assert elsewhere.requests == [], "the request went through the proxy named in the environment"
    plain = Site({"/": lambda handler: reply(handler, 200, LIST)})
    result = probe({"start_url": plain.url + "/list"}, allow=[plain.allow, elsewhere.allow], env=settings)
    assert result["page"] and elsewhere.requests == [], result
    for each in (site, elsewhere, plain):
        each.stop()


# ---------------------------------------------------------------- Browser mode checks the certificate

def test_browser_mode_refuses_an_untrusted_certificate_too(authority):
    site = secure_site(authority.issue(NAME))
    result = load(site, mode="browser")
    assert result["page"] is None
    assert "not trusted" in result["error"] and "certificate" in result["error"], result["error"]
    site.stop()


# ---------------------------------------------------------------- nothing turns the check off

def test_every_crawl_is_told_to_verify_certificates():
    for mode in ("http", "api"):
        source = PageSource.model_validate({"start_url": "https://example.com/", "mode": mode})
        assert crawl_settings(source, fetch_only=True)["DOWNLOAD_VERIFY_CERTIFICATES"] is True


FORBIDDEN = [
    r"verify\s*=\s*False", r"ignore_https_errors", r"ignore-certificate-errors", r"DOWNLOAD_VERIFY_CERTIFICATES\"?\s*[:=]\s*False",
    r"_create_unverified_context", r"CERT_NONE", r"check_hostname\s*=\s*False", r"ACCEPT_INSECURE_CERTS", r"acceptInsecureCerts",
]


def test_no_part_of_the_program_can_skip_the_check():
    """A scan, like tests/test_single_door.py: if someone adds a way around the certificate check, this fails."""
    files = [*(ROOT / "app").rglob("*.py"), ROOT / "run.py", ROOT / "launch.py"]
    found = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN:
            for match in re.finditer(pattern, text):
                found.append(f"{path.relative_to(ROOT)}: {match.group(0)}")
    assert not found, found


def test_no_setting_in_the_environment_can_skip_the_check():
    """The only certificate settings that exist add trust; nothing named like 'verify' or 'insecure' is read."""
    text = (ROOT / "app" / "config.py").read_text(encoding="utf-8")
    assert not re.search(r"getenv\(\s*['\"][A-Z_]*(VERIFY|INSECURE|UNSAFE|NO_CHECK)", text)


# ---------------------------------------------------------------- the list of trusted authorities

def certificate_count(text: str) -> int:
    return text.count("-----BEGIN CERTIFICATE-----")


def test_with_nothing_added_the_list_is_the_public_list(monkeypatch):
    monkeypatch.setattr(config, "CA_BUNDLE", "")
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    import certifi

    assert tls.bundle_file() == certifi.where()


def test_an_added_file_is_put_after_the_public_list(monkeypatch, authority):
    monkeypatch.setattr(config, "CA_BUNDLE", str(authority.pem))
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    import certifi

    path = Path(tls.bundle_file())
    combined = path.read_text(encoding="ascii")
    assert path.parent == config.DATA_DIR / "tls"
    assert certificate_count(combined) == certificate_count(Path(certifi.where()).read_text()) + 1
    assert authority.pem.read_text().strip().splitlines()[1] in combined


def test_the_combined_file_is_only_rewritten_when_it_changes(monkeypatch, authority):
    monkeypatch.setattr(config, "CA_BUNDLE", str(authority.pem))
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    path = Path(tls.bundle_file())
    first = path.stat().st_mtime_ns
    assert Path(tls.bundle_file()) == path and path.stat().st_mtime_ns == first
    assert not list(path.parent.glob("*.tmp"))


def test_system_certificates_are_added_only_when_asked(monkeypatch, tmp_path):
    extra = Authority(tmp_path, "a system authority")
    der = extra.certificate.public_bytes(__import__("cryptography").hazmat.primitives.serialization.Encoding.DER)
    monkeypatch.setattr(tls, "system_certificates", lambda: [der])
    monkeypatch.setattr(config, "CA_BUNDLE", "")
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    import certifi

    assert tls.bundle_file() == certifi.where()
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", True)
    combined = Path(tls.bundle_file()).read_text(encoding="ascii")
    assert certificate_count(combined) == certificate_count(Path(certifi.where()).read_text()) + 1


def test_the_windows_store_is_read_the_way_pythons_own_ssl_module_reads_it(monkeypatch, tmp_path):
    """Windows cannot be run here. This checks the selection rule with a made-up answer from the store."""
    good = Authority(tmp_path, "usable").certificate.public_bytes(__import__("cryptography").hazmat.primitives.serialization.Encoding.DER)
    for_email_only = b"email-only certificate"
    not_x509 = b"some other encoding"
    server_auth = ssl.Purpose.SERVER_AUTH.oid

    def enum_certificates(store):
        return [(good, "x509_asn", True), (good + b"1", "x509_asn", {server_auth}),
                (for_email_only, "x509_asn", {"1.3.6.1.5.5.7.3.4"}), (not_x509, "pkcs_7_asn", True)]

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ssl, "enum_certificates", enum_certificates, raising=False)
    found = tls.system_certificates()
    assert good in found and good + b"1" in found
    assert for_email_only not in found and not_x509 not in found


def test_the_environment_points_openssl_at_exactly_the_list(monkeypatch, authority):
    monkeypatch.setattr(config, "CA_BUNDLE", str(authority.pem))
    monkeypatch.setattr(config, "TRUST_SYSTEM_CERTIFICATES", False)
    monkeypatch.setenv("SSL_CERT_FILE", "somewhere-else.pem")
    monkeypatch.setenv("SSL_CERT_DIR", "/usr/lib/ssl/certs")
    path = tls.apply_to_environment()
    assert os.environ["SSL_CERT_FILE"] == path
    assert Path(os.environ["SSL_CERT_DIR"]).is_dir() and not list(Path(os.environ["SSL_CERT_DIR"]).iterdir())


def test_problems_with_the_setting_are_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CA_BUNDLE", str(tmp_path / "nothing-here.pem"))
    assert any("CA_BUNDLE" in problem for problem in tls.problems())
    broken = tmp_path / "broken.pem"
    broken.write_text("no certificate in here")
    monkeypatch.setattr(config, "CA_BUNDLE", str(broken))
    assert any("does not contain a PEM certificate" in problem for problem in tls.problems())
    monkeypatch.setattr(config, "CA_BUNDLE", "")
    assert tls.problems() == []


def test_a_file_with_one_good_and_one_broken_certificate_is_refused_whole(monkeypatch, authority):
    broken = authority.pem.read_text() + "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    path = authority.pem.with_name("half.pem")
    path.write_text(broken)
    _, problem = tls.read_certificates(path)
    assert problem


# ---------------------------------------------------------------- what the person is told

@pytest.mark.parametrize("text, expected", [
    ("[<twisted.python.failure.Failure OpenSSL.SSL.Error: [('SSL routines', '', 'certificate verify failed')]>]",
     "could not be verified"),
    ("[<Failure service_identity.exceptions.VerificationError: VerificationError(errors=[DNSMismatch(mismatched_id=DNS_ID(hostname=b'a.test'))])>]",
     "different website name"),
    ("Page.goto: net::ERR_CERT_AUTHORITY_INVALID at https://a.test/", "not trusted"),
    ("Page.goto: net::ERR_CERT_DATE_INVALID at https://a.test/", "has expired"),
    ("Page.goto: net::ERR_CERT_COMMON_NAME_INVALID at https://a.test/", "different website name"),
    ("Page.goto: net::ERR_CERT_REVOKED at https://a.test/", "revoked"),
    ("Page.goto: net::ERR_CERT_WEAK_KEY at https://a.test/", "ERR_CERT_WEAK_KEY"),
])
def test_certificate_failures_are_explained(text, expected):
    assert expected in tls.explain_failure(text)


@pytest.mark.parametrize("text", ["Page.goto: net::ERR_CONNECTION_REFUSED at https://a.test/", "The page took too long",
                                  "DNS lookup failed", "Connection was refused by other side"])
def test_other_failures_are_not_called_certificate_problems(text):
    assert tls.explain_failure(text) == ""
