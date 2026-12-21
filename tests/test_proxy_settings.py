from urllib.parse import unquote, urlsplit

import pytest
from playwright.sync_api import sync_playwright

from app import db, netguard, vault
from app.engine import proxy
from app.engine.guard import RunBudget


def test_private_route():
    db.init()
    vault.reset()
    try:
        route = proxy.Route(mode="dataimpulse", username="testuser", password="pw@/!",
                            session="fixed123", country="AU", authorized=True, allow_plain_http=True)
        proxy.save(route)
        for secret in ("testuser", "pw@/!", "fixed123"):
            assert secret not in str(proxy.public()) + str(db.meta_get("proxy-route"))
        parsed = urlsplit(proxy.current().url())
        assert parsed.netloc.endswith("@gw.dataimpulse.com:823")
        assert unquote(parsed.username) == "testuser__cr.au;sessid.fixed123"
        assert unquote(parsed.password) == "pw@/!"
    finally:
        vault.reset()


def test_public_only(monkeypatch):
    with pytest.raises(ValueError):
        proxy.Route(mode="custom", host="127.0.0.1", authorized=True)
    with pytest.raises(ValueError):
        proxy.Route(mode="custom", host="proxy.example.org", scheme="http", username="demo", authorized=True)
    monkeypatch.setattr(netguard, "resolve", lambda *_: ["8.8.8.8", "127.0.0.1"])
    monkeypatch.setattr(proxy.socket, "create_connection", lambda *_a, **_kw: pytest.fail("unexpected dial"))
    assert proxy.probe("https://proxy.example.org", "example.org:443", 1, False,
                       strict=True) == proxy.PROXY_UNREACHABLE


def test_budget_resume():
    db.init()
    scraper = db.create_scraper({}, None)
    run = db.create_run(scraper, {}, "manual")
    route = proxy.Route(budget_mb=1, usd_per_gb=2)
    for _ in range(2):
        budget = RunBudget(10**7)
        proxy.monitor(route, run, budget)
        assert budget.add(100)
        assert budget.add(524288, proxied=True)
    assert proxy.usage(run)["estimated_usd"] == pytest.approx(2 * 1048576 / 1e9)
    assert not budget.add(1, proxied=True)
    with pytest.raises(ValueError, match="exhausted"):
        proxy.monitor(route, run, RunBudget(10**7))
    db.delete_scraper(scraper)
    assert proxy.usage(run) is None


def test_local_tunnel(server):
    assert server.client.post("/api/proxy/test").status_code == 409
    result = server.client.post("/api/proxy/test?confirmed=true").json()
    assert result["ok"]
    saved = server.client.get("/api/proxy/settings").json()
    assert saved["health"] == result
    assert "secret-pass" not in str(saved)


def test_dashboard_tunnel(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(server.url + "/#/proxy")
            page.get_by_label("Connection route").select_option("environment")
            with page.expect_response(lambda r: r.url.endswith("/proxy/settings") and r.request.method == "PUT"):
                page.get_by_text("Save proxy settings", exact=True).click()
            page.get_by_text("Test saved proxy", exact=True).click()
            page.get_by_text("Tunnel accepted.", exact=False).wait_for()
        finally:
            browser.close()
