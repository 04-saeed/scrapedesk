"""Property card checks use only synthetic files and the local practice site."""
import re

from playwright.sync_api import sync_playwright

HTML = b"""<script>throw Error('must never run')</script>
<article class="listing-card"><address>Sample Avenue</address>
<span class="price">$200,000</span><b class="listing-type">For sale by owner</b>
<span class="beds">3</span><a href="/property/1">Details</a></article>
<article class="listing-card"><address>Other Road</address><aside>FSBO</aside>
<span class="price">$350,000</span><b class="listing-type">Not FSBO</b></article>"""


def test_snapshot(server):
    c = server.client
    body = dict(authorized=True, mode="snapshot", url="https://example.org/search?filter=new",
                html=HTML.decode() * 2, owner_only=True)
    assert c.post("/api/property/cards", json={**body, "authorized": False}).status_code == 422
    answer = c.post("/api/property/cards", json=body)
    assert answer.status_code == 200, answer.text
    item, = answer.json()["rows"]
    assert item["address"] == "Sample Avenue"
    assert item["beds"] == "3"
    assert item["detail_url"] == "https://example.org/property/1"
    assert "script" not in str(item)
    assert c.post("/api/property/cards", json={**body, "selector": "["}).status_code == 422


def test_url_pagination(server):
    c = server.client
    url = server.url + "/demo/shop?page_number=1"
    reply = c.post("/api/property/cards", json=dict(authorized=True, mode="http", url=url,
                   selectors={"address": "h3", "home_type": ".category"}))
    assert reply.status_code == 200, reply.text
    data = reply.json()
    saved = c.post("/api/scrapers", json=dict(mode="http", start_url=url, fields=data["fields"],
                   item_selector=data["selector"], max_pages=2, delay=0.1, restrict_redirects_to_origin=True))
    assert saved.status_code == 201, saved.text
    run = server.run_to_end(saved.json()["id"])
    assert run["pages"] == 2 and run["items"] == data["count"] * 2


def test_offline_dashboard(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(15000)
            page.goto(server.url + "/#/property")
            page.get_by_text("Property card extractor", exact=True).click()
            page.get_by_label("Filtered listing URL").fill("https://example.org/search")
            page.get_by_label("Card source").select_option("snapshot")
            page.get_by_label("Saved page").set_input_files(dict(name="page.html", mimeType="text/html", buffer=HTML))
            page.get_by_label("Only cards with").check()
            page.get_by_label("I am authorized to extract").check()
            page.get_by_text("Preview cards", exact=True).click()
            page.get_by_text("Sample Avenue", exact=True).wait_for()
            page.get_by_text("Import extracted cards").click()
            page.wait_for_url(re.compile(r".*#/run/\d+"))
            run_id = int(page.url.split("/")[-1])
            page.get_by_text("Sample Avenue", exact=True).first.wait_for(timeout=45000)
            data = server.client.post("/api/property/listings", json={"authorized": True, "run_id": run_id})
            assert data.status_code == 200, data.text
            assert data.json()["rows"][0]["FSBO status"] == "Possible FSBO"
        finally:
            browser.close()


def test_empty_first_page_continues_to_explicit_label(monkeypatch):
    import scrapy
    from scrapy.http import HtmlResponse
    from app import db
    from app.models import FieldRule
    from test_spider import spider

    monkeypatch.setattr(db, "set_pages", lambda *args: None)
    job = spider(property_cards="owner", item_selector="article", max_pages=2,
                 fields=[FieldRule(name="address", selector="address"),
                         FieldRule(name="listing_label", selector=".badge")])

    def page(number, label):
        url = f"https://a.test/list?page={number}"
        html = f'<article><address>Street {number}</address><b class="badge">{label}</b></article>'
        html += '<a rel="next" href="?page=2">Next</a>'
        return HtmlResponse(url=url, body=html.encode(), encoding="utf8", request=scrapy.Request(url))

    first, = job.parse(page(1, "Not FSBO"))
    assert isinstance(first, scrapy.Request) and first.url.endswith("?page=2")
    second, = job.parse(page(2, "Owner posted"))
    assert second["address"] == "Street 2"
