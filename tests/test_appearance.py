from playwright.sync_api import expect, sync_playwright


def test_keyboard_theme_and_mobile_navigation(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(color_scheme="dark")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(server.url + "/#/")
            root = page.locator("html")
            menu = page.get_by_role("button", name="Menu", exact=True)
            theme = page.get_by_label("Theme", exact=True)
            expect(root).to_have_attribute("data-theme", "dark")
            page.emulate_media(color_scheme="light")
            expect(root).to_have_attribute("data-theme", "light")
            theme.select_option("dark")
            menu.press("Enter")
            expect(page.locator("nav")).to_be_hidden()
            page.reload()
            expect(root).to_have_attribute("data-theme", "dark")
            expect(menu).to_have_attribute("aria-expanded", "false")
            menu.press("Space")
            expect(page.locator("nav")).to_be_visible()
            page.keyboard.press("Escape")
            expect(menu).to_be_focused()
            page.set_viewport_size({"width": 390, "height": 820})
            menu.click()
            page.get_by_role("link", name="API connectors").click()
            expect(page.get_by_role("heading", name="API connectors")).to_be_visible()
            expect(menu).to_have_attribute("aria-expanded", "false")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            theme.select_option("light")
            expect(root).to_have_attribute("data-theme", "light")
            assert not errors
        finally:
            browser.close()
