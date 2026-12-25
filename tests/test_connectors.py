from playwright.sync_api import sync_playwright

from app.engine.api_extract import extract_rows
from app.models import ScraperConfig


def test_connector_drafts(server):
    cases = [
        ("OpenStreetMap", "overpass-api.de", {"elements": [{"tags": {"name": "Central"}}]}, "library", "Central"),
        ("Wikipedia", "en.wikipedia.org", {"query": {"search": [{"title": "Power"}]}}, "title", "Power"),
        ("GitHub", "api.github.com", [{"full_name": "org/sample"}], "repository", "org/sample"),
        ("USGS", "earthquake.usgs.gov", {"features": [{"properties": {"place": "West"}}]}, "place", "West"),
        ("Generic REST", "example.org", [{"title": "Example"}], "title", "Example"),
    ]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(8000)
            for name, host, sample, key, expected in cases:
                page.goto(server.url + "/#/connectors")
                card = page.locator("form").filter(has_text=name).first
                if name == "Generic REST":
                    card.locator("input").fill("https://example.org/data")
                if name == "OpenStreetMap":
                    card.get_by_label("Latitude").fill("91")
                    card.get_by_role("button").click()
                    card.get_by_role("alert").wait_for()
                    card.get_by_label("Latitude").fill("51")
                card.get_by_role("button").click()
                with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/scrapers")) as response:
                    page.get_by_role("button", name="Save", exact=True).click()
                assert response.value.ok, response.value.text()
                settings = ScraperConfig.model_validate(response.value.request.post_data_json)
                assert settings.start_url.startswith("https://" + host + "/")
                assert settings.max_pages == 1 and settings.obey_robots and not settings.api_headers
                assert extract_rows(sample, settings.api_item_path, settings.api_fields)[0][key] == expected
                page.wait_for_url("**/#/scrapers")
            assert not errors
        finally:
            browser.close()
