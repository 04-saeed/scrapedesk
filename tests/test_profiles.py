"""Only synthetic test cookies and temporary key stores are used."""

import asyncio
import json
import queue
import time
from types import SimpleNamespace

import pytest
from playwright.async_api import BrowserType, async_playwright
from playwright.sync_api import sync_playwright

from app import config, db, profiles, vault
from app.login import manual
from app.engine import browsercap, browserguard, guard
from test_browser_guard import talk
from app.models import PageSource

SITE = "https://shop.example.org"
SECRET = "synthetic-cookie-897653"
COOKIE = {"name": "demo", "value": SECRET, "domain": "shop.example.org", "path": "/",
          "httpOnly": True, "secure": True, "expires": -1, "sameSite": "Lax"}


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(config, "SECRET_STORE", "file")
    vault.reset()
    db.init()
    yield
    vault.reset()


def login(**changes):
    return profiles.Login(**{"name": "test", "address": SITE, "authorized": True, **changes})


def create():
    settings = login()
    return profiles.save(profiles.seal(settings, [COOKIE, {**COOKIE, "domain": "other.example.org"}]), settings)


def test_profiles_encrypted_isolated_and_revoked(store):
    first, second = create(), create()
    assert first["id"] != second["id"]
    assert SECRET not in json.dumps(profiles.profiles())
    token, cookies = profiles.for_run(first["id"], SITE + "/list")
    assert SECRET not in token and cookies == [COOKIE]
    for wrong in ("https://shop.example.org:8443", "https://elsewhere.example.org", "http://shop.example.org"):
        with pytest.raises(profiles.ProfileError):
            profiles.for_run(first["id"], wrong)
    profiles.delete(first["id"])
    with pytest.raises(profiles.ProfileError):
        profiles.mark(token, "expired")
    assert profiles.profiles() == [second]


@pytest.mark.parametrize("status", ["denied", "expired"])
def test_status_and_reauthentication(store, status):
    identity = create()["id"]
    token, _ = profiles.for_run(identity, SITE)
    profiles.mark(token, status)
    with pytest.raises(profiles.ProfileError):
        profiles.for_run(identity, SITE)
    settings = login(profile_id=identity)
    profiles.save(profiles.seal(settings, [COOKIE]), settings)
    assert profiles.for_run(identity, SITE)[1] == [COOKIE]


def test_cookie_expiry_and_missing_key_preserve_other_secrets(store):
    with pytest.raises(profiles.ProfileError):
        profiles.seal(login(), [{**COOKIE, "expires": time.time() - 2}])
    old = create()
    key_check = db.meta_get(vault.KEY_CHECK)
    vault.reset()
    vault.key_file().unlink()
    with pytest.raises(vault.VaultError):
        profiles.seal(login(), [COOKIE])
    assert db.meta_get(vault.KEY_CHECK) == key_check
    assert profiles.profiles()[0]["id"] == old["id"]


def test_security_checks_and_redaction():
    with pytest.raises(ValueError):
        login(authorized=False)
    for site in ("http://shop.example.org", "https://127.0.0.1", SITE + "/?code=x"):
        with pytest.raises(ValueError):
            login(address=site)
    for option in ({"mode": "http"}, {"obey_robots": False}, {"use_proxy": True}):
        with pytest.raises(ValueError):
            PageSource(**{"mode": "browser", "start_url": SITE, "profile_id": "a" * 32, **option})
    assert SECRET not in str(profiles.scrub({"row": "prefix" + SECRET}, {SECRET}))


def test_browser_installs_cookie_and_detects_sign_in(monkeypatch):
    async def check():
        budget = guard.RunBudget(1024 * 1024)
        budget.session_cookies = [COOKIE]
        monkeypatch.setattr(guard, "BUDGET", budget)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await browsercap.attach(page, SimpleNamespace(meta={}))
                assert (await page.context.cookies(SITE))[0]["value"] == SECRET
                assert not await page.context.cookies("https://other.example.org")
                await page.set_content('<input type="password">')
                with pytest.raises(guard.BlockedRequest):
                    await browsercap.check_session(page)
                assert budget.session_status == "expired"
            finally:
                await browser.close()
    asyncio.run(check())


def test_session_proxy_rejects_other_hosts_and_plain_http():
    proxy = browserguard.GuardProxy(guard.RunBudget(1000000))
    proxy.session_origin = ("https", "shop.example.org", 443)
    proxy.start()
    try:
        assert b"403" in talk(proxy, "CONNECT other.example.org:443 HTTP/1.1")
        assert b"403" in talk(proxy, "CONNECT shop.example.org:8443 HTTP/1.1")
        assert not talk(proxy, "GET http://shop.example.org/ HTTP/1.1")
        assert len(proxy.refusals) == 3
    finally:
        proxy.stop()


def test_manual_session_round_trip_with_synthetic_site(store, monkeypatch):
    original = BrowserType.launch
    original_attach = browsercap.attach
    commands = queue.Queue()
    commands.put(b"save")

    async def headless(self, **kwargs):
        assert kwargs["headless"] is False and kwargs["proxy"]["server"].startswith("http://127.0.0.1:")
        kwargs["headless"] = True
        return await original(self, **kwargs)

    async def fake_page(page, request=None):
        await original_attach(page, request)
        await page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html",
                         body="<p>Signed in</p>", headers={"Set-Cookie": f"demo={SECRET}; Path=/; Secure; HttpOnly"}))

    monkeypatch.setattr(BrowserType, "launch", headless)
    monkeypatch.setattr(browsercap, "attach", fake_page)
    token = asyncio.run(manual(login(), commands))
    assert token and SECRET not in token
    profile = profiles.save(token, login())
    assert profiles.for_run(profile["id"], SITE)[1][0]["value"] == SECRET


def test_profile_api_and_wizard(server, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", server.database.parent)
    monkeypatch.setattr(config, "DB_PATH", server.database)
    vault.reset()
    try:
        profile = create()
        result = server.client.get("/api/profiles")
        assert SECRET not in result.text and profile in result.json()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                page.set_default_timeout(5000)
                page.goto(server.url + "/#/sessions")
                page.get_by_text(SITE, exact=True).first.wait_for()
                page.goto(server.url + "/#/new")
                page.locator('input[value="browser"]').check(force=True)
                page.get_by_label("Saved browser session").select_option(profile["id"])
                assert SECRET not in page.content()
            finally:
                browser.close()
        assert server.client.delete("/api/profiles/" + profile["id"]).status_code == 204
    finally:
        vault.reset()
