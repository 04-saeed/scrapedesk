"""The Workflow builder page shows the whole path of a run in one list, and keeps it in step with what is filled in.

Real Chromium against the real dashboard and the practice site; nothing here was run on Windows."""

import pytest
from playwright.sync_api import expect, sync_playwright


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


def stage(page, title):
    return page.locator(".workflow-map .map-stage").filter(has=page.locator("strong", has_text=title))


def state(page, title):
    return stage(page, title).locator(".map-state").inner_text()


def test_the_map_lists_every_stage_and_follows_the_settings(server, browser):
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.set_default_timeout(15000)
        page.goto(server.url + "/#/workflow")
        page.get_by_role("heading", name="Workflow builder").wait_for()
        titles = page.locator(".workflow-map .map-stage strong").all_inner_texts()
        assert titles == ["Open the page", "Browser steps", "Extract listings", "Follow detail links", "Extract details",
                          "Go to the next page", "Download a dataset", "Transform the data", "Export the results"]
        assert state(page, "Open the page") == "Missing" and state(page, "Browser steps") == "Off"
        assert state(page, "Follow detail links") == "Off" and state(page, "Transform the data") == "After the run"

        page.get_by_label("Page address").fill(server.url + "/demo/shop-offset")
        assert state(page, "Open the page") == "Ready"
        assert server.url in stage(page, "Open the page").inner_text()

        page.get_by_role("button", name="Add browser step").click()
        assert state(page, "Browser steps") == "Ready"
        assert "wait for an element" in stage(page, "Browser steps").inner_text()
        page.get_by_label("Step 1 action").select_option("fill")
        page.get_by_role("button", name="Add browser step").click()
        page.get_by_label("Step 2 action").select_option("search")
        assert "enter search text, then submit the search" in stage(page, "Browser steps").inner_text()
        page.get_by_role("button", name="Remove step").first.click()
        page.get_by_role("button", name="Remove step").first.click()
        assert state(page, "Browser steps") == "Off"

        assert state(page, "Extract listings") == "Missing"
        page.get_by_placeholder("article.product", exact=True).fill("article.product-card")
        page.get_by_label("Column 1: selector").fill("h3")
        assert state(page, "Extract listings") == "Ready"
        assert "article.product-card" in stage(page, "Extract listings").inner_text()

        assert "Follow a Next link" in stage(page, "Go to the next page").inner_text()
        page.get_by_placeholder("e.g. page", exact=True).fill("offset")
        assert "Count up “offset”" in stage(page, "Go to the next page").inner_text()
        page.get_by_label("Page parameter step").fill("6")
        assert "Add 6 to “offset” for each page" in stage(page, "Go to the next page").inner_text()
        page.get_by_label("Pages to visit, at most").fill("3")
        assert "At most 3 pages" in stage(page, "Go to the next page").inner_text()
    finally:
        page.close()
    assert errors == [], errors


def test_each_stage_has_a_button_that_goes_to_its_setting(server, browser):
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    try:
        page.set_default_timeout(15000)
        page.goto(server.url + "/#/workflow")
        page.get_by_role("heading", name="Workflow builder").wait_for()
        page.get_by_placeholder("article.product", exact=True).focus()
        page.get_by_role("button", name="Change address").click()
        expect(page.get_by_label("Page address")).to_be_focused()
        page.get_by_role("button", name="Set items and columns").click()
        expect(page.get_by_placeholder("article.product", exact=True)).to_be_focused()
        page.get_by_role("button", name="Set paging").click()
        expect(page.get_by_label("“Next page” selector")).to_be_focused()
        page.get_by_role("button", name="Edit steps").click()
        expect(page.get_by_role("button", name="Add browser step")).to_be_focused()
        page.get_by_role("button", name="Open Data imports").click()
        page.wait_for_function("location.hash === '#/imports'")
        page.get_by_role("heading", name="Data imports").wait_for()
    finally:
        page.close()


def test_the_map_is_only_on_the_workflow_builder_and_works_on_a_phone(server, browser):
    page = browser.new_page(viewport={"width": 390, "height": 800})
    try:
        page.set_default_timeout(15000)
        page.goto(server.url + "/#/new")
        page.get_by_role("heading", name="New scraper").wait_for()
        assert page.locator(".workflow-map").count() == 0
        page.goto(server.url + "/#/workflow")
        page.get_by_role("heading", name="Workflow builder").wait_for()
        assert page.locator(".workflow-map .map-stage").count() == 9
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "no sideways scrolling"
    finally:
        page.close()


def test_the_page_opens_on_the_map_while_the_address_box_has_the_keyboard(server, browser):
    """The address box takes the keyboard focus so typing can start at once, but focusing a box scrolls it into view, and
    on a short window that used to leave the page scrolled below the first steps of the map."""
    page = browser.new_page(viewport={"width": 1000, "height": 600})
    try:
        page.set_default_timeout(15000)
        page.goto(server.url + "/#/workflow")
        page.get_by_role("heading", name="Workflow builder").wait_for()
        expect(page.get_by_label("Page address")).to_be_focused()
        page.wait_for_timeout(300)
        assert page.evaluate("window.scrollY") == 0
        first = stage(page, "Open the page").bounding_box()
        assert first and 0 <= first["y"] < 600, first          # the first step is on screen without scrolling
    finally:
        page.close()
