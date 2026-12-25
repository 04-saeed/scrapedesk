"""The side menu: every page in it opens, says where the person is, works on a phone and reports no errors.

The pages are read from the menu itself (app/static/index.html), so a page added to the menu is checked too. These tests
open each page in Chromium against the local app with its own data - no website is contacted.
"""

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

INDEX = (Path(__file__).resolve().parent.parent / "app" / "static" / "index.html").read_text(encoding="utf-8")
NAV = INDEX[INDEX.index('<nav aria-label="Main">'):INDEX.index("</nav>")]
LINKS = re.findall(r'<a href="(#/[^"]*)" data-nav="([^"]+)">([^<]+)</a>', NAV)
GROUPS = re.findall(r'<span class="nav-group">([^<]+)</span>', NAV)

SECTIONS = ["Overview", "Guided setup", "Scrapers", "New scraper", "Workflow builder", "Visual selector", "API connectors",
            "Data imports", "Schedules", "Runs", "Datasets", "Logs", "Businesses", "Properties", "General settings",
            "Browser sessions", "AI settings", "Proxy settings", "Documentation"]

# Runs in the page: every visible control must have a name a screen reader can say.
UNNAMED = """() => {
  const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const text = id => id.split(/\\s+/).map(i => document.getElementById(i)?.textContent ?? '').join(' ').trim();
  const named = el => (el.getAttribute('aria-label') || '').trim() || text(el.getAttribute('aria-labelledby') || '') ||
    (el.labels && [...el.labels].some(l => l.textContent.trim())) || el.textContent.trim() || (el.title || '').trim() ||
    (el.getAttribute('placeholder') || '').trim() || [...el.querySelectorAll('img[alt]')].some(i => i.alt.trim());
  return [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button]')]
    .filter(visible).filter(el => !named(el)).map(el => el.outerHTML.slice(0, 120));
}"""


def listen(page, problems):
    page.on("pageerror", lambda error: problems.append(f"script error: {error}"))
    page.on("console", lambda m: m.type == "error" and problems.append(f"console error: {m.text}"))
    page.on("response", lambda r: r.status >= 400 and problems.append(f"{r.status} {r.url}"))


def test_the_checks_notice_a_broken_page(server):
    """The page check above is only worth something if it fails when a page is broken."""
    problems = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            listen(page, problems)
            page.goto(server.url + "/#/")
            expect(page.locator("#view h1").first).to_be_visible()
            assert page.evaluate(UNNAMED) == []
            page.evaluate("""() => {
              document.body.append(Object.assign(document.createElement('button'), {className: 'x'}));
              document.body.append(document.createElement('input'));
              fetch('/api/there-is-no-such-thing');
              setTimeout(() => { throw new Error('broken page'); });
            }""")
            expect(page.locator("button.x")).to_be_attached()
            assert len(page.evaluate(UNNAMED)) == 2
            page.wait_for_timeout(500)
        finally:
            browser.close()
    assert any(entry.startswith("404 ") for entry in problems), problems
    assert any("broken page" in entry for entry in problems), problems


def test_the_menu_lists_every_section_of_the_plan_in_three_groups():
    assert [label for _, _, label in LINKS] == SECTIONS
    assert GROUPS == ["Collection", "Data", "Settings"]  # related pages sit together instead of one long list
    assert len({href for href, _, _ in LINKS}) == len(LINKS)


@pytest.mark.parametrize("size", [(1280, 800), (390, 820)], ids=["desktop", "phone"])
def test_every_page_in_the_menu_opens_and_is_usable(server, size):
    problems = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": size[0], "height": size[1]})
            page.set_default_timeout(8000)
            listen(page, problems)
            for href, key, label in LINKS:
                page.goto(server.url + "/" + href)
                page.wait_for_selector(f'a[data-nav="{key}"][aria-current="page"]', state="attached")
                expect(page.locator("#view")).not_to_contain_text("Loading…")
                heading = page.locator("#view h1").first
                heading.wait_for()
                if "Couldn’t open this page" in heading.inner_text():
                    problems.append(f"{label}: the page did not open")
                if not heading.inner_text().strip():
                    problems.append(f"{label}: no heading")
                for unnamed in page.evaluate(UNNAMED):
                    problems.append(f"{label}: a control without a name: {unnamed}")
                if not page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
                    problems.append(f"{label}: scrolls sideways at {size[0]} px")
        finally:
            browser.close()
    assert not problems, "\n".join(problems)


def test_deleting_a_scraper_asks_first_and_cancelling_keeps_it(server):
    """A confirmation is only worth having if saying no changes nothing and saying yes does the work."""
    name = "confirm before delete"
    created = server.client.post("/api/scrapers", json={
        "name": name, "start_url": server.url + "/demo/shop", "item_selector": "article.product-card",
        "fields": [{"name": "title", "selector": "h3"}], "max_pages": 1})
    assert created.status_code == 201, created.text
    scraper = created.json()["id"]
    asked = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.goto(server.url + "/#/scrapers")
            row = page.locator("tr").filter(has_text=name)
            expect(row).to_have_count(1)

            def answer(dialog, accept):
                asked.append((dialog.type, dialog.message))
                dialog.accept() if accept else dialog.dismiss()

            page.once("dialog", lambda d: answer(d, False))
            row.get_by_role("button", name="Delete").click()
            page.wait_for_timeout(300)
            assert server.client.get(f"/api/scrapers/{scraper}").status_code == 200  # nothing was deleted
            expect(row).to_have_count(1)
            page.once("dialog", lambda d: answer(d, True))
            row.get_by_role("button", name="Delete").click()
            expect(page.locator("tr").filter(has_text=name)).to_have_count(0)
        finally:
            browser.close()
    assert server.client.get(f"/api/scrapers/{scraper}").status_code == 404
    assert [kind for kind, _ in asked] == ["confirm", "confirm"]
    assert name in asked[0][1] and "can’t be undone" in asked[0][1]
