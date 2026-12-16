"""The dashboard form, in a real browser: a saved API key is only a placeholder, typing replaces it,
leaving it alone keeps it, and Test uses the saved key."""

import json
import uuid

import pytest
from playwright.sync_api import sync_playwright

from app import vault

KEY = "demo-secret-key"
FIELDS = [{"name": "name", "path": "name"}, {"name": "city", "path": "city"}]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


@pytest.fixture
def saved(server):
    response = server.client.post("/api/scrapers", json={
        "name": "ui secret " + uuid.uuid4().hex[:6], "start_url": server.url + "/demo/api/businesses", "mode": "api",
        "api_item_path": "results", "api_fields": FIELDS, "delay": 0.1, "api_headers": {"X-Demo-Key": KEY},
        "api_params": {"unused": "param-value-1234"}})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def open_editor(browser, server, scraper_id):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{server.url}/#/edit/{scraper_id}")
    page.get_by_text("Headers, parameters and pagination").click()
    return page, errors


def test_a_saved_key_shows_as_a_placeholder_and_cannot_be_read_back(browser, server, saved):
    page, errors = open_editor(browser, server, saved)
    try:
        header = page.get_by_label("Header 1 value")
        assert header.get_attribute("type") == "password"
        assert header.input_value() == vault.MARKER
        assert KEY not in page.content() and "param-value-1234" not in page.content()
        assert "can’t be read back" in page.content() or "can't be read back" in page.content()
        assert errors == []
    finally:
        page.close()


def test_clicking_into_a_saved_key_clears_the_placeholder_and_leaving_it_empty_restores_it(browser, server, saved):
    page, _ = open_editor(browser, server, saved)
    try:
        header = page.get_by_label("Header 1 value")
        header.focus()
        assert header.input_value() == "" and header.get_attribute("placeholder") == "saved - type to replace"
        page.get_by_label("Header 1 name").focus()  # leave without typing
        assert header.input_value() == vault.MARKER
    finally:
        page.close()


def test_testing_a_saved_scraper_sends_its_id_and_works_with_the_saved_key(browser, server, saved):
    page, _ = open_editor(browser, server, saved)
    try:
        with page.expect_response(lambda r: "/api/preview" in r.url) as response:
            page.get_by_role("button", name="Test on first page").click()
        reply = response.value
        assert reply.request.url.endswith(f"/api/preview?scraper_id={saved}")
        sent = json.loads(reply.request.post_data)
        assert sent["api_headers"] == {"X-Demo-Key": vault.MARKER}  # the browser never held the key
        assert reply.ok and reply.json()["count"] == 3
    finally:
        page.close()


def test_saving_without_touching_the_key_keeps_it_and_typing_a_new_one_replaces_it(browser, server, saved):
    page, _ = open_editor(browser, server, saved)
    try:
        page.get_by_label("Header 1 value").focus()
        page.get_by_label("Header 1 name").focus()  # clicked in and out
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_url("**/#/scrapers")
        assert server.run_to_end(saved)["status"] == "completed"  # still the saved key

        page.goto(f"{server.url}/#/edit/{saved}")
        page.get_by_text("Headers, parameters and pagination").click()
        page.get_by_label("Header 1 value").fill("a-wrong-key-4455")
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_url("**/#/scrapers")
        assert server.run_to_end(saved)["status"] == "blocked"  # the typed value replaced the saved one
        shown = server.client.get(f"/api/scrapers/{saved}").json()["config"]["api_headers"]
        assert shown == {"X-Demo-Key": vault.MARKER}
    finally:
        page.close()


def test_a_new_scraper_form_keeps_typed_keys_masked(browser, server):
    page = browser.new_page()
    try:
        page.goto(f"{server.url}/#/new")
        page.get_by_label("Page address").fill(server.url + "/demo/api/businesses")
        page.locator("input[type=radio][value=api]").check(force=True)
        page.get_by_text("Headers, parameters and pagination").click()
        page.get_by_role("button", name="Add header").click()
        page.get_by_label("Header 1 name").fill("X-Demo-Key")
        value = page.get_by_label("Header 1 value")
        value.fill(KEY)
        assert value.get_attribute("type") == "password"
    finally:
        page.close()
