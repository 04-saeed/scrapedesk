"""Opt-in verification on two real sites (run it with pytest -s, authorized internet access, and no other work going on).

    python -m pytest -q -s tests/live_shadow.py            (on Windows: .venv\\Scripts\\python.exe -m pytest ...)
    set SCRAPEDESK_LIVE_REPORT=LIVE_RESULTS.md              to add one row per case to the shared results file

Each case reads the site's robots.txt first and is skipped, never forced, when it is not permitted. The Wake County
catalogue asks for 60 seconds between requests, so its case waits 61 seconds before the page and loads that one page and
nothing else: no dataset page is opened. Hacker News gets one plain request after a pause of 31 seconds."""

import time
from urllib.parse import urljoin, urlsplit

from live_sources import permitted, record
from parsel import Selector

from app.engine import detect, picker, worker
from app.engine.spider import Outcome
from app.models import PageSource

URL = "https://data.wake.gov/search?collection=dataset&source=Wake%2520County"
HN = "https://news.ycombinator.com/"


def test_open_cards(monkeypatch):
    fields = ["title", "link"]
    expected = "Dataset cards inside open web components are read: at least 3 on the first page, each with a title and a link"
    limits = ("One page load only, 61 seconds after the robots.txt check. The catalogue changes, so the card count and the "
              "paths of its links do too; no dataset page is opened.")
    permitted(URL, "browser", fields, expected, limits, delay=61)
    steps = [dict(action="wait", selector=css, seconds=30) for css in ("arcgis-hub-card", "arcgis-hub-card h3 a")]
    source = PageSource(start_url=URL, mode="browser", workflow=steps, workflow_authorized=True)
    settings = worker.crawl_settings

    def paced(*args):
        return dict(settings(*args), DOWNLOAD_DELAY=61, RANDOMIZE_DOWNLOAD_DELAY=False,
                    AUTOTHROTTLE_ENABLED=False, RETRY_ENABLED=False)

    monkeypatch.setattr(worker, "crawl_settings", paced)
    started, verdict, actual = time.perf_counter(), "fail", ""
    try:
        result = Outcome()
        worker.crawl(source, result, fetch_only=True, wait_for="")
        actual = result.error or "no page"
        assert result.page and not result.blocked, result.error
        html = result.page["html"]
        cards = Selector(text=html).css("arcgis-hub-card")
        paths = [urlsplit(a.attrib["href"]).path.split("/")[:2] for a in cards.css("h3 a[href]")]
        print("Card count and path samples", len(cards), paths[:3])
        items = detect.detect(html, URL)
        print([(item["item_selector"], item["count"]) for item in items])
        actual = f"{len(cards)} cards on the page, {items[0]['count'] if items else 0} found by automatic detection"
        assert picker.snapshot(html, URL, "arcgis-hub-card")["cards"]
        assert len(cards) >= 3 and items[0]["count"] == len(cards)
        expected_links = [urljoin(URL, a.attrib["href"]) for a in cards.css("h3 a[href]")]
        print("Detected fields", [(f["name"], f["selector"]) for f in items[0]["fields"]])
        assert [row.get("link") for row in items[0]["rows"]] == expected_links[:5]
        assert all(row.get("title") for row in items[0]["rows"])
        assert len(expected_links) == len(cards)
        verdict = "pass"
    finally:
        record(URL, "browser", fields, expected, limits, seconds=time.perf_counter() - started, result=verdict, actual=actual)


def test_article_links():
    from app import netguard
    from app.engine import assistant

    fields = ["title", "link", "author", "score", "age", "comments"]
    expected = "Every story has its headline address (not a vote link) and the author, points, age and comments of its own row"
    limits = "One plain request for the front page; what it holds changes by the minute, and job posts have no author or points."
    permitted(HN, "http", fields, expected, limits, delay=31)
    started, verdict, actual = time.perf_counter(), "fail", ""
    try:
        response = netguard.guarded_get(HN, max_bytes=2000000, timeout=15, policy=netguard.Policy())
        assert response.status == 200
        html = response.body.decode("utf8", "replace")
        answer = assistant.advise({"suggestions": detect.detect(html, HN)},
                                  "title, URL, author, points, age and comments", dict(url=HN, html=html), "http")
        item = answer["suggestions"][0]
        print(item["count"], [f["name"] for f in item["fields"]])
        actual = f"{item['count']} stories, columns {', '.join(f['name'] for f in item['fields'])}"
        anchors = Selector(text=html).css(".titleline > a[href]")
        assert len(anchors) == item["count"] >= 3
        assert [row["link"] for row in item["rows"]] == [urljoin(HN, a.attrib["href"]) for a in anchors[:5]]
        assert all(any(token in name for name in item["rows"][0]) for token in ("score", "author", "age", "comments"))
        for row, anchor in zip(item["rows"], anchors):
            author = anchor.xpath("ancestor::tr[1]/following-sibling::tr[1]//a[starts-with(@href,'user?')]/text()").get()
            assert row["author"] == (author or "")
        verdict = "pass"
    finally:
        record(HN, "http", fields, expected, limits, seconds=time.perf_counter() - started, result=verdict, actual=actual)
