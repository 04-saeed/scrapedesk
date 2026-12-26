import json
import logging
from collections import deque
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from playwright.sync_api import sync_playwright

from app import db, scrapedo, vault
from test_vault import world  # noqa: F401

FAKE = "synthetic-test-value"
STATS = dict(IsActive=True, MaxMonthlyRequest=1000, RemainingMonthlyRequest=668,
             ConcurrentRequest=5, RemainingConcurrentRequest=4)


def test_encrypted_settings(world, monkeypatch, caplog):
    monkeypatch.setattr(scrapedo, "_recent", deque())
    response = SimpleNamespace(status=200, body=json.dumps(STATS).encode())

    def account(url, **options):
        assert url == "https://api.scrape.do/info?token=" + FAKE
        assert options["max_redirects"] == 0
        logging.getLogger("httpx").warning("GET %s", url)
        return response

    monkeypatch.setattr(scrapedo.netguard, "guarded_get", account)
    def call(action, token=""):
        return json.loads(scrapedo.settings(scrapedo.Action(action=action, token=token)).body)

    assert not call("test", FAKE)["configured"]
    assert db.meta_get(scrapedo.KEY) is None
    assert call("save", FAKE)["configured"]
    stored = db.meta_get(scrapedo.KEY)
    assert FAKE not in stored and vault.decrypt(stored) == FAKE
    assert call("refresh")["usage"]["remaining"] == 668
    assert FAKE not in caplog.text and FAKE.encode() not in scrapedo.settings().body
    for status, body, expected in [(401, FAKE, 422), (200, "[]", 502), (429, "", 429), (200, FAKE, 502)]:
        response.status, response.body = status, body.encode()
        with pytest.raises(HTTPException) as failure:
            call("save", FAKE)
        assert failure.value.status_code == expected and FAKE not in failure.value.detail
        assert db.meta_get(scrapedo.KEY) == stored
    assert not call("remove")["configured"]


def test_scrapedo_panel(server):
    assert server.client.get("/api/scrapedo/settings").json() == {"configured": False, "usage": None}
    assert server.client.post("/api/scrapedo/settings", json={"action": "refresh"}).status_code == 422
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(6000)
            actions = []

            def respond(route):
                if route.request.method == "GET":
                    return route.continue_()
                data = route.request.post_data_json
                actions.append(data["action"])
                assert ("token" in data) == (data["action"] in ("test", "save"))
                route.fulfill(json={"configured": data["action"] in ("save", "refresh"),
                                    "usage": None if data["action"] == "remove" else
                                    dict(active=True, limit=1000, remaining=668, available=4, concurrency=5)})

            page.route("**/api/scrapedo/settings", respond)
            page.goto(server.url + "/#/settings")
            field = page.get_by_label("Scrape.do API token")
            assert field.get_attribute("type") == "password"
            field.fill(FAKE)
            page.get_by_text("Test connection", exact=True).click()
            page.get_by_text("668 of 1,000 monthly credits remaining").wait_for()
            page.get_by_text("Verify and save token").click()
            page.get_by_text("Token saved in the encrypted vault.").wait_for()
            assert not field.input_value()
            page.get_by_text("Refresh credits").click()
            page.once("dialog", lambda dialog: dialog.accept())
            page.get_by_text("Remove saved token").click()
            page.get_by_text("No token saved.").wait_for()
            assert actions == ["test", "save", "refresh", "remove"]
        finally:
            browser.close()
