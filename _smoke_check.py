"""One-off manual smoke check of the dashboard UI (not part of the test suite)."""
import sys
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8123"
errors = []

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "401" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    page.goto(f"{BASE}/#/new")
    page.wait_for_selector("h1")
    page.check("input[name=mode][value=api]")
    page.fill("input[aria-label='Page address']", f"{BASE}/demo/api/businesses")
    page.locator("summary", has_text="Headers, parameters and pagination").click()
    page.click("button:has-text('Add header')")
    page.fill("input[aria-label='Header 1 name']", "X-Demo-Key")
    page.fill("input[aria-label='Header 1 value']", "demo-secret-key")
    page.screenshot(path="data/logs/_smoke_api_headers.png", full_page=True)

    page.click("button.btn.primary >> text=Find data")
    page.wait_for_selector(".suggestion", timeout=20000)
    print("Suggestion text:", page.locator(".suggestion strong").first.inner_text())
    page.screenshot(path="data/logs/_smoke_api_suggestions.png", full_page=True)

    page.click("button:has-text('Test on first page')")
    page.wait_for_timeout(1500)
    print("Preview text:", page.locator("p").filter(has_text="found on the first page").inner_text())
    page.screenshot(path="data/logs/_smoke_api_preview.png", full_page=True)

    browser.close()

print("Console/page errors:", errors)
sys.exit(1 if errors else 0)
