from playwright.sync_api import sync_playwright


def test_copy_public_rules_without_secret_slots(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            for mode in ("http", "api"):
                config = dict(name="Duplicate " + mode, mode=mode, schedule_minutes=60,
                              start_url=server.url + "/demo/shop?category=sample")
                if mode == "api":
                    config.update(api_item_path="results", api_fields=[{"name": "company", "path": "name"}],
                                  api_headers={"Authorization": "Bearer fake-key-for-copy"},
                                  api_params={"region": "demo"}, api_auth_type="bearer")
                else:
                    config.update(item_selector="article", fields=[{"name": "product", "selector": "h3"}])
                original = server.client.post("/api/scrapers", json=config).json()["id"]
                # The API fixture was created outside this tab. Reopen the list even on the same hash.
                if page.url == server.url + "/#/scrapers":
                    page.reload()
                else:
                    page.goto(server.url + "/#/scrapers")
                page.locator("tr").filter(has_text=config["name"]).get_by_text("Duplicate", exact=True).click()
                page.get_by_text("Review this copy", exact=False).wait_for()
                with page.expect_response(lambda r: r.url.endswith("/api/scrapers") and r.request.method == "POST") as saved:
                    page.get_by_role("button", name="Save", exact=True).click()
                assert saved.value.ok
                copied = saved.value.json()
                assert copied["id"] != original and copied["next_run_at"] is None
                rules = copied["config"]
                assert rules["start_url"] == server.url + "/demo/shop"
                assert not rules["api_headers"] and not rules["api_params"]
                assert not rules["api_post_authorized"] and rules["api_auth_type"] == "none"
                if mode == "api":
                    assert rules["api_fields"][0]["path"] == "name"
                else:
                    assert rules["item_selector"] == "article"
                assert server.client.get(f"/api/scrapers/{original}").json()["config"]["schedule_minutes"] == 60
                page.wait_for_url("**/#/scrapers")
                server.client.delete(f"/api/scrapers/{original}")
                server.client.delete(f"/api/scrapers/{copied['id']}")
        finally:
            browser.close()
