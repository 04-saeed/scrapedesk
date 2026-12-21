from playwright.sync_api import expect, sync_playwright


def test_guided_preview_then_launch(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(server.url + "/#/guided")

            def click(label):
                page.get_by_role("button", name=label, exact=True).click()

            page.get_by_label("Describe the data you want").fill("product name and price")
            with page.expect_response("**/api/detect") as result:
                click("Shop")
            assert result.value.request.post_data_json["wanted"] == "product name and price"
            expect(page.locator(".suggestion").first).to_be_visible()
            click("Choose fields")
            click("Review limits")
            expect(page.get_by_text("Use Test on first page", exact=False)).to_be_visible()
            with page.expect_response("**/api/preview") as preview:
                click("Test on first page")
            assert preview.value.json()["count"] > 0
            expect(page.get_by_role("button", name="Test on first page")).to_be_enabled()
            click("Review limits")
            click("Back to fields")
            page.get_by_label("Column 1: name", exact=True).fill("product")
            click("Review limits")
            expect(page.get_by_text("Use Test on first page", exact=False)).to_be_visible()
            with page.expect_response("**/api/preview"):
                click("Test on first page")
            expect(page.get_by_role("button", name="Test on first page")).to_be_enabled()
            click("Review limits")
            page.get_by_label("Pages to visit, at most").fill("1")
            click("Save and run")
            page.wait_for_url("**/#/run/*")
            expect(page.get_by_role("link", name="Download Excel")).to_be_visible(timeout=30000)
            expect(page.get_by_role("tab", name="Clean")).to_be_visible()
            assert not errors
        finally:
            browser.close()
