import asyncio

import pytest
from playwright.async_api import async_playwright
from playwright.sync_api import sync_playwright

from app.engine.workflow import Step, WorkflowError, apply
from app.models import PageSource


STEPS = [{"action": "fill", "selector": "#query", "value": "Mouse"},
         {"action": "select", "selector": "#limit", "value": "6"},
         {"action": "search", "selector": "#query"},
         {"action": "click", "selector": "#apply"},
         {"action": "wait", "selector": "article.shown"}]


def config(server):
    return dict(start_url=server.url + "/demo/search", mode="browser", name="Search demo",
                workflow=STEPS, workflow_authorized=True, item_selector="article.shown", max_pages=1,
                fields=[{"name": "product", "selector": "h3"}])


@pytest.mark.parametrize("step", [{"action": "evaluate", "value": "alert(1)"}, {"action": "pause", "seconds": 99},
                                  {"action": "fill", "selector": "#q"}, {"action": "click", "selector": "a >> b"},
                                  {"action": "wait", "selector": "a", "code": "script"}])
def test_invalid_steps(step):
    with pytest.raises(ValueError):
        Step(**step)


def test_consent_and_size():
    for args in ({"workflow": STEPS}, {"workflow": STEPS * 5, "workflow_authorized": True}):
        with pytest.raises(ValueError):
            PageSource(mode="browser", start_url="https://example.org", **args)


def test_refuse_password_and_mutating_form():
    async def check():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content('<input type=password><form method=post><button>Submit</button></form>')
                with pytest.raises(WorkflowError):
                    await apply(page, Step(action="fill", selector="input", value="public"))
                assert await page.locator("input").input_value() == ""
                with pytest.raises(WorkflowError):
                    await apply(page, Step(action="click", selector="button"))
            finally:
                await browser.close()
    asyncio.run(check())


def test_wait_clear_and_form_overrides():
    async def check():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content('<input id="choice" type="checkbox" checked>'
                                       '<form id="lookup"><input type="search"></form>'
                                       '<button form="lookup" formmethod="post">Submit</button>')
                await apply(page, Step(action="wait_page"))
                await apply(page, Step(action="uncheck", selector="#choice"))
                assert not await page.locator("#choice").is_checked()
                with pytest.raises(WorkflowError):
                    await apply(page, Step(action="search", selector="input[type=search]"))
            finally:
                await browser.close()
    asyncio.run(check())


def test_direct_workflow_and_picker(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url + "/#/workflow")
            page.get_by_text("Add browser step", exact=True).click()
            page.get_by_label("Step 1 action").select_option("wait_page")
            assert page.get_by_label("Step 1 CSS selector").count() == 0
            page.get_by_role("link", name="Visual selector", exact=True).click()
            # Both routes have a Page address. Wait for the new form before filling it.
            page.get_by_role("heading", name="Visual selector", exact=True).wait_for()
            page.get_by_label("Page address").fill(server.url + "/demo/shop")
            with page.expect_response(lambda r: r.url == server.url + "/api/pick") as sample:
                page.get_by_text("Open visual sample", exact=True).click()
            assert sample.value.request.post_data_json["start_url"] == server.url + "/demo/shop"
            assert sample.value.status == 200, sample.value.status
            assert sample.value.json()["item_selector"]
            page.get_by_role("dialog").wait_for()
        finally:
            browser.close()


def test_preview_matches_worker(server):
    settings = config(server)
    preview = server.client.post("/api/preview", json=settings)
    assert preview.status_code == 200, preview.text
    expected = preview.json()["rows"]
    assert expected and all("Mouse" in row["product"] for row in expected)
    scraper = server.client.post("/api/scrapers", json=settings).json()["id"]
    run = server.run_to_end(scraper)
    assert run["status"] == "completed" and run["items"] == len(expected), run


def test_copy_edit_and_test_prefix(server):
    scraper = server.client.post("/api/scrapers", json=config(server)).json()["id"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(30000)
            page.goto(server.url + f"/#/copy/{scraper}")
            permit = page.get_by_label("I have permission")
            assert not permit.is_checked()
            page.get_by_role("button", name="Move down").first.click()
            assert page.get_by_label("Step 1 action").input_value() == "select"
            page.get_by_role("button", name="Remove step").last.click()
            page.get_by_role("button", name="Add browser step").click()
            page.get_by_label("Step 5 CSS selector").fill("article")
            permit.check()
            with page.expect_response(lambda r: r.url.endswith("/api/workflow/test")) as result:
                page.get_by_role("button", name="Test through 2", exact=True).click()
            assert result.value.json()["completed"] == 2
            page.get_by_label("Step 2 Search text").fill("Keyboard")
            assert not permit.is_checked()
            assert server.client.get(f"/api/scrapers/{scraper}").json()["config"]["workflow"][0]["value"] == "Mouse"
        finally:
            browser.close()


def test_a_scroll_step_loads_the_next_part_of_an_endless_list(server):
    """The practice list adds six products each time the page is scrolled to the bottom: one scroll step is one more batch."""
    def run_with(steps):
        settings = {"name": f"scroll {len(steps)}", "start_url": server.url + "/demo/shop-scroll", "mode": "browser",
                    "item_selector": "article.product-card", "fields": [{"name": "title", "selector": "h3"}],
                    "workflow": steps, "workflow_authorized": bool(steps), "max_pages": 1, "delay": 0.1}
        created = server.client.post("/api/scrapers", json=settings)
        assert created.status_code == 201, created.text
        return server.run_to_end(created.json()["id"])

    none, one, two = run_with([]), run_with([{"action": "scroll"}]), run_with([{"action": "scroll"}, {"action": "scroll"}])
    assert none["status"] == one["status"] == two["status"] == "completed"
    assert none["items"] < one["items"] <= two["items"], (none["items"], one["items"], two["items"])
