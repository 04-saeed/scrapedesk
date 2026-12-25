"""Open components and adjacent table records, independent of any live website."""

import asyncio
from types import SimpleNamespace

import pytest
from parsel import Selector
from playwright.async_api import async_playwright

from app.engine import assistant, details, detect, picker, rendered, smart, workflow
from app.engine.extract import extract_rows_with_links, looks_like_challenge
from app.engine.spider import PAGE_SCRIPT
from app.models import FieldRule
from netsupport import Site, probe, reply

URL = "https://example.org/news/"
HTML = """<body><main-list></main-list><script>
const list = document.querySelector('main-list').attachShadow({mode:'open'});
list.innerHTML = '<button id="more">Load More</button>';
function add(i) {
  const card = document.createElement('entry-card');
  list.insertBefore(card, list.querySelector('button'));
  const root = card.attachShadow({mode:'open'});
  root.innerHTML = '<inner-box><h3><a href="article/'+i+'">Article '+i+'</a></h3></inner-box>';
  root.firstChild.attachShadow({mode:'open'}).innerHTML =
    '<slot></slot><span class="summary">Summary '+i+'</span>';
}
[1,2,3].forEach(add);
list.querySelector('button').onclick = () => add(4);
document.body.appendChild(document.createElement('private-box')).attachShadow({mode:'closed'})
  .innerHTML = '<strong>closed value</strong>';
</script>"""
STEPS = [dict(action="wait", selector=css, seconds=2) for css in ("entry-card", "a[href*=article]")]


def test_guarded_fetch():
    site = Site({"/robots.txt": lambda h: reply(h, 404), "/": lambda h: reply(h, body=HTML.encode())})
    try:
        result = probe(dict(start_url=site.url, mode="browser", workflow=STEPS,
                            workflow_authorized=True), allow=[site.allow])
        assert result["page"], result["error"]
        assert result["page"]["html"].count("<entry-card>") == 3
    finally:
        site.stop()


def test_component_records():
    assert smart.decide(200, "text/html", URL, HTML).mode == "browser"

    async def scenario():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content(HTML)
                assert "<entry-card>" not in await page.content()
                for step in STEPS:
                    await workflow.apply(page, workflow.Step(**step))
                html = await rendered.content(page)
                assert "<private-box></private-box>" in html
                assert html.count("<h3>") == 4  # three rendered headings and one script literal
                suggestion = detect.detect(html, URL)[0]
                assert suggestion["count"] == 3
                assert suggestion["rows"][1]["link"] == URL + "article/2"
                assert len(picker.snapshot(html, URL, "entry-card")["cards"]) >= 2
                more = detect.find_load_more(html)
                assert more
                await page.evaluate(PAGE_SCRIPT, dict(waitFor="entry-card h3", loadMore="main-list > " + more, clicks=1))
                html = await rendered.content(page)
                rules = [FieldRule(name="summary", selector="inner-box .summary")]
                pairs = extract_rows_with_links(html, URL, "entry-card", rules, "h3 a")
                assert len(pairs) == 4
                assert pairs[-1] == ({"summary": "Summary 4"}, URL + "article/4")
                settings = SimpleNamespace(detail_fields=rules, detail_depth=1)
                assert details.merge(html, URL, {}, settings, 1)[0]["summary"] == "Summary 1"
            finally:
                await browser.close()

    asyncio.run(scenario())


def test_article_and_companion():
    html = '<base href="/posts/"><table>'
    for i in range(4):
        html += f"""<tr class="story"><td><a href="vote?id={i}">+</a></td>
        <td><span class="headline"><a href="read?id={i}">Story {i}</a></span></td></tr>"""
        if i != 1:
            html += f"""<tr><td><span class="score">{i} points</span>
            <a href="user?id={i}">Author {i}</a><span class="age">{i} hours ago</span>
            <a href="talk?id={i}">{i} comments</a></td></tr>"""
    html += "</table>"
    answer = assistant.advise({"suggestions": detect.detect(html, URL)},
                              "title, article URL, points, author, age, comments and price",
                              dict(html=html, url=URL), "http")
    item = answer["suggestions"][0]
    rows = item["rows"]
    assert rows[2]["link"] == "https://example.org/posts/read?id=2"
    assert rows[2]["title"] == "Story 2"
    assert rows[2]["author"] == "Author 2"
    assert rows[2]["comments"] == "2 comments"
    assert rows[1]["score"] == ""
    assert rows[3]["age"] == "3 hours ago"
    assert any("price" in line for line in answer["advice"])


def test_first_page_and_detail(allow):
    from app.main import preview
    from app.models import ScraperConfig

    detail = b"""<item-info></item-info><script>
      document.querySelector('item-info').attachShadow({mode:'open'}).innerHTML =
        '<section><p class="description">From detail page</p></section>';
      </script>"""
    site = Site({"/robots.txt": lambda h: reply(h, 404), "/": lambda h: reply(h, body=HTML.encode()),
                 "/article/": lambda h: reply(h, body=detail)})
    allow(site)
    settings = ScraperConfig(name="Open records", start_url=site.url, mode="browser",
                             item_selector="entry-card", fields=[FieldRule(name="title", selector="h3")],
                             detail_depth=1, max_detail_pages=1, detail_link_selector="h3 a",
                             detail_fields=[FieldRule(name="description", selector=".description")])
    sample = preview(settings)
    assert sample["count"] == 3
    assert sample["rows"][0] == {"title": "Article 1", "description": "From detail page"}


def test_smart_detection_with_delayed_components(allow):
    from app.main import detect_fields
    from app.models import DetectRequest

    delayed = HTML.replace("[1,2,3].forEach(add);", "setTimeout(() => [1,2,3].forEach(add), 1600);")
    site = Site({"/robots.txt": lambda h: reply(h, 404), "/": lambda h: reply(h, body=delayed.encode())})
    allow(site)
    answer = detect_fields(DetectRequest(start_url=site.url, mode="auto", scroll_times=3))
    assert answer["engine"]["mode"] == "browser"
    assert answer["suggestions"][0]["count"] == 3
    assert answer["load_more_selector"]


def test_href_and_primary_anchor_in_same_container():
    html = "<base href='/posts/'>" + "".join(
        f'<article><a href="/vote?id={i}">+</a><a href="read/{i}">Article {i}</a>'
        f'<p>Summary {i}</p></article>' for i in range(3))
    suggestion = detect.detect(html, URL)[0]
    assert suggestion["rows"][0]["link"] == "https://example.org/posts/read/0"
    rules = [FieldRule(name="url", selector="a:nth-of-type(2)", type="attribute", attribute="href")]
    assert extract_rows_with_links(html, URL, "article", rules)[1][0]["url"] == "https://example.org/posts/read/1"


def test_a_page_that_cannot_be_read_this_moment_falls_back_to_its_plain_content():
    from playwright.async_api import Error

    class Navigating:
        async def evaluate(self, *args):
            raise Error("Execution context was destroyed, most likely because of a navigation")

        async def content(self):
            return "<html><body>plain</body></html>"

    assert asyncio.run(rendered.snapshot(Navigating())) is None
    assert asyncio.run(rendered.content(Navigating())) == "<html><body>plain</body></html>"


def test_an_unavailable_component_stops_load_more():
    """A button is as unavailable as the component that holds it: the host's disabled state counts."""
    async def scenario():
        html = """<body><load-box></load-box><script>
          const root = document.querySelector('load-box').attachShadow({mode:'open'});
          root.innerHTML = '<button id="more">Load More</button><p class="count">0</p>';
          window.clicks = 0;
          root.querySelector('button').onclick = () => { window.clicks++; };
          window.host = document.querySelector('load-box');
        </script>"""
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content(html)
                settings = dict(waitFor="", scrolls=0, loadMore="load-box button", clicks=3)
                await page.evaluate(PAGE_SCRIPT, settings)
                assert await page.evaluate("window.clicks") == 3
                await page.evaluate("window.host.setAttribute('aria-disabled', 'true')")
                await page.evaluate(PAGE_SCRIPT, settings)
                assert await page.evaluate("window.clicks") == 3  # the disabled component was left alone
            finally:
                await browser.close()

    asyncio.run(scenario())


def run_page(html, check):
    async def scenario():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content(html)
                return await check(page)
            finally:
                await browser.close()

    return asyncio.run(scenario())


def test_a_component_tree_over_the_limits_is_refused_not_cut_short(monkeypatch):
    from app import config
    from app.engine.guard import BlockedRequest

    big = "<big-box></big-box><script>document.querySelector('big-box').attachShadow({mode:'open'}).innerHTML = " \
          "'<p>' + 'x'.repeat(5000) + '</p>';</script>"
    deep = "<deep-box></deep-box><script>let html = 'end'; for (let i = 0; i < 300; i++) html = '<div>' + html + '</div>';" \
           "document.querySelector('deep-box').attachShadow({mode:'open'}).innerHTML = html;</script>"
    ok = "<small-box></small-box><script>document.querySelector('small-box').attachShadow({mode:'open'})" \
         ".innerHTML = '<p>fits</p>';</script>"
    monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", 3000)
    for html in (big, deep):
        with pytest.raises(BlockedRequest, match="exceeds the extraction limit"):
            run_page(html, rendered.snapshot)
    assert "<p>fits</p>" in run_page(ok, rendered.snapshot)


def test_a_challenge_marker_that_a_component_does_not_show_is_still_seen():
    html = """<guard-box><div class="cf-challenge">Verify you are human</div></guard-box><script>
      document.querySelector('guard-box').attachShadow({mode:'open'}).innerHTML = '<p>No slot here</p>';</script>"""
    shown = run_page(html, rendered.snapshot)
    assert "cf-challenge" in shown and looks_like_challenge(shown)
    assert "cf-challenge" not in run_page(html.replace("cf-challenge", "plain"), rendered.snapshot)


def test_the_copy_runs_no_script_calls_no_constructor_and_fetches_nothing():
    page_html = """<x-box id="a"></x-box><x-box id="b"></x-box>
    <script>window.ran = (window.ran || 0) + 1;</script>
    <script>
      window.built = 0;
      customElements.define('x-box', class extends HTMLElement { constructor() { super(); window.built++; } });
      for (const box of document.querySelectorAll('x-box')) {
        box.attachShadow({mode: 'open'}).innerHTML = '<img src="http://pixel.invalid/' + box.id + '.gif"><p>text</p>';
      }
    </script>"""

    async def scenario():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                requested = []
                page.on("request", lambda request: requested.append(request.url))
                await page.set_content(page_html)
                await page.wait_for_timeout(500)  # the live page has done everything it does by itself
                before = (await page.evaluate("[window.built, window.ran]"), len(requested))
                html = await rendered.snapshot(page)
                await page.wait_for_timeout(500)
                after = (await page.evaluate("[window.built, window.ran]"), len(requested))
                return before, after, html, requested
            finally:
                await browser.close()

    before, after, html, requested = asyncio.run(scenario())
    assert before[0] == [2, 1], before  # two components built and the script run once, by the page itself
    assert after == before, (before, after)  # taking the copy built nothing, ran nothing and requested nothing
    tree = Selector(text=html)  # the copy holds the markup of both roots, as elements
    assert len(tree.css("x-box > p")) == 2 and len(tree.css('x-box > img[src*="pixel.invalid"]')) == 2
    assert sum("pixel.invalid" in url for url in requested) == 2  # only the page's own two images were ever requested
