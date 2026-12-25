"""The Browser sessions page names every state of a saved session in plain words and says what it means.

The list of saved sessions is replaced by a fixed answer in the browser, so every state can be shown without a real site or a
real sign-in. Nothing here is a live website, and none of it was run on Windows."""

import pytest
from playwright.sync_api import expect, sync_playwright

PROFILES = [
    {"id": "a" * 32, "name": "Research portal", "origin": "https://portal.example", "updated": "2026-12-24T10:00:00+00:00", "status": "active"},
    {"id": "b" * 32, "name": "Old archive", "origin": "https://archive.example", "updated": "2026-12-01T10:00:00+00:00", "status": "expired"},
    {"id": "c" * 32, "name": "Members area", "origin": "https://members.example", "updated": "2026-12-20T10:00:00+00:00", "status": "verification"},
    {"id": "d" * 32, "name": "Closed library", "origin": "https://library.example", "updated": "2026-12-20T10:00:00+00:00", "status": "denied"},
]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


def test_each_session_state_has_a_plain_name_and_an_explanation(server, browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.route("**/api/profiles", lambda route: route.fulfill(json=PROFILES))
        page.goto(f"{server.url}/#/sessions")
        page.get_by_role("heading", name="Browser sessions").wait_for()
        rows = {row.locator("td").nth(0).inner_text(): row.locator("td").nth(2).inner_text()
                for row in page.locator("tbody tr").all()}
        assert rows == {"Research portal": "Active", "Old archive": "Expired", "Members area": "Authentication required",
                        "Closed library": "Permission denied"}
        legend = page.locator(".session-legend")
        for label, meaning in [("Active", "still valid"), ("Expired", "have expired"), ("Authentication required", "check by a person"),
                               ("Permission denied", "ScrapeDesk stops there")]:
            expect(legend.locator("dt", has_text=label).first).to_be_visible()
            assert meaning in legend.inner_text()
        assert "Key unavailable" not in legend.inner_text(), "only the states that are on the screen are explained"
        assert "Verify manually" not in page.inner_text("body") and "Saved" not in rows.values()
    finally:
        page.close()
    assert errors == [], errors
