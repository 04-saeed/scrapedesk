"""Web components with open Shadow DOM, end to end, on the practice page /demo/components.

The page draws a catalogue of made-up datasets three open shadow roots deep (catalogue -> card -> slotted panel), puts the
"Load more" button inside the outermost root, can draw itself late (?delay=) and links to detail pages that are components
too. Every test reaches it the way a person does: through the dashboard's API, with a real browser and a real run."""

import asyncio

import pytest
from parsel import Selector
from playwright.async_api import async_playwright

from app.demo.routes import catalogue
from app.engine import rendered

PAGE = "/demo/components"
CARD_FIELDS = [{"name": "title", "selector": "h3 a"}, {"name": "snippet", "selector": ".snippet"},
               {"name": "records", "selector": "dd.records"}]


def scraper(server, **extra):
    settings = {"name": "components", "start_url": server.url + PAGE, "mode": "browser", "delay": 0.1,
                "item_selector": "dataset-card", "fields": CARD_FIELDS, **extra}
    response = server.client.post("/api/scrapers", json=settings)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def rows_of(server, run):
    return server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]


def test_the_page_source_cannot_see_the_cards_but_the_rendered_tree_can(server):
    """The root cause of the report: page.content() stops at the first shadow root, so a snapshot of it holds no cards."""
    async def scenario():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.goto(server.url + PAGE)
                await page.locator("css=dataset-card").first.wait_for(state="visible")
                return await page.content(), await rendered.content(page)
            finally:
                await browser.close()

    plain, composed = (Selector(text=html) for html in asyncio.run(scenario()))
    assert plain.css("data-catalogue") and not plain.css("h3") and not plain.css("dataset-card")
    assert len(composed.css("dataset-card h3.title a")) == 6
    assert composed.css("dataset-card .snippet::text").get().startswith("Made-up records about library branches")
    assert composed.css("p.count::text").get() == "6 of 18 datasets"
    assert "Closed component text" not in composed.get()  # a closed root is left alone, not forced open


def test_smart_mode_finds_the_cards_and_the_load_more_button(server):
    answer = server.client.post("/api/detect", json={"start_url": server.url + PAGE, "mode": "auto"}).json()
    assert answer["engine"]["mode"] == "browser", answer["engine"]
    first = answer["suggestions"][0]
    assert first["count"] == 6
    assert {"title", "link"} <= {field["name"] for field in first["fields"]}
    assert first["rows"][0]["title"] == "Library branches (practice data)"
    assert first["rows"][0]["link"] == server.url + "/demo/components/dataset/1"
    assert answer["load_more_selector"]


def test_a_catalogue_that_draws_itself_late_is_still_found(server):
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + PAGE + "?delay=2200", "mode": "auto"}).json()
    assert answer["suggestions"][0]["count"] == 6


def test_the_visual_sample_gives_selectors_that_a_run_can_use(server):
    sample = server.client.post("/api/pick", json={
        "start_url": server.url + PAGE, "mode": "browser", "item_selector": "dataset-card"}).json()
    assert len(sample["cards"]) == 6
    first = sample["cards"][0]
    picks = [node for node in first if node["label"] in ("a", "dd") and "text" in node["values"]]
    assert len(picks) == 3, [(node["label"], node["values"]) for node in first]
    columns = [{"name": f"column_{number}", "selector": node["css"]} for number, node in enumerate(picks)]
    run = server.run_to_end(scraper(server, fields=columns, max_items=6))
    assert (run["status"], run["items"]) == ("completed", 6), run
    row = rows_of(server, run)[0]
    for number, node in enumerate(picks):
        assert row[f"column_{number}"] == node["values"]["text"]


def test_a_run_clicks_load_more_inside_a_component_until_the_last_card(server):
    detected = server.client.post("/api/detect", json={"start_url": server.url + PAGE, "mode": "auto"}).json()
    run = server.run_to_end(scraper(server, item_selector=detected["suggestions"][0]["item_selector"],
                                    load_more_selector=detected["load_more_selector"], max_pages=6))
    assert (run["status"], run["items"]) == ("completed", 18), run
    rows = rows_of(server, run)
    assert len({row["title"] for row in rows}) == 18
    assert rows[17]["title"] == "Tree inventory (practice data)"


def test_a_next_button_inside_a_component_pages_through_the_catalogue(server):
    url = server.url + PAGE + "?paging=next"
    detected = server.client.post("/api/detect", json={"start_url": url, "mode": "auto"}).json()
    assert detected["next_button_selector"] == "button.more" and not detected["load_more_selector"]
    run = server.run_to_end(scraper(server, start_url=url, next_button_selector=detected["next_button_selector"],
                                    max_pages=3))
    assert (run["status"], run["pages"], run["items"]) == ("completed", 3, 18), run
    assert len({row["title"] for row in rows_of(server, run)}) == 18


def test_the_first_page_preview_and_a_run_follow_a_detail_link_into_components(server):
    detail = [{"name": "publisher", "selector": "dd.publisher"}, {"name": "description", "selector": ".description"}]
    settings = {"name": "deep", "start_url": server.url + PAGE, "mode": "browser", "delay": 0.1,
                "item_selector": "dataset-card", "fields": CARD_FIELDS[:1], "detail_link_selector": "h3 a",
                "detail_depth": 1, "detail_fields": detail, "max_items": 3, "max_detail_pages": 3}
    expected = catalogue()
    preview = server.client.post("/api/preview", json=settings).json()
    assert preview["count"] == 6 and preview["detail_preview_limit"] == 3
    assert preview["rows"][0]["publisher"] == expected[0]["publisher"]
    assert preview["rows"][2]["description"] == expected[2]["description"]
    assert "publisher" not in preview["rows"][3]  # only the first few details are fetched for a preview

    created = server.client.post("/api/scrapers", json=settings)
    assert created.status_code == 201, created.text
    run = server.run_to_end(created.json()["id"])
    assert (run["status"], run["items"]) == ("completed", 3), run
    rows = {row["source_url"].rsplit("/", 1)[-1]: row for row in rows_of(server, run)}  # detail pages finish in any order
    assert sorted(rows) == ["1", "2", "3"]
    for entry in expected[:3]:
        row = rows[str(entry["id"])]
        assert (row["title"], row["publisher"], row["description"]) == (entry["title"], entry["publisher"],
                                                                         entry["description"])


def test_workflow_waits_on_many_components_and_says_why_a_selector_fails(server):
    source = {"start_url": server.url + PAGE, "mode": "browser", "workflow_authorized": True}
    waits = [{"action": "wait", "selector": "dataset-card"},
             {"action": "wait", "selector": 'a[href*="/components/dataset/"]'}]
    worked = server.client.post("/api/workflow/test", json={**source, "workflow": waits})
    assert worked.status_code == 200, worked.text
    assert worked.json()["completed"] == 2 and worked.json()["matches"] == 6

    nothing = server.client.post("/api/workflow/test", json={**source, "workflow": [
        {"action": "wait", "selector": 'a[href*="/datasets/"]', "seconds": 2}]})
    assert nothing.status_code == 422
    assert nothing.json()["detail"].startswith("Step 1 (wait): No element matched this selector within 2 seconds")

    many = server.client.post("/api/workflow/test", json={**source, "workflow": [
        {"action": "click", "selector": "dataset-card"}]})
    assert many.status_code == 422
    assert "6 elements match this selector, but this step needs exactly one" in many.json()["detail"]


@pytest.mark.parametrize("selector", ["button.more", "data-catalogue button"])
def test_a_click_step_reaches_the_load_more_button_inside_the_component(server, selector):
    answer = server.client.post("/api/workflow/test", json={
        "start_url": server.url + PAGE, "mode": "browser", "workflow_authorized": True, "item_selector": "dataset-card",
        "workflow": [{"action": "wait", "selector": "dataset-card"}, {"action": "click", "selector": selector},
                     {"action": "wait", "selector": "dataset-card:nth-of-type(7)"}]})
    assert answer.status_code == 200, answer.text
    assert answer.json()["matches"] == 12
