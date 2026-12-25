import pytest
from playwright.sync_api import sync_playwright, expect

from app import main
from app.engine.smart import decide
from app.models import DetectRequest


@pytest.mark.parametrize("html, expected", [
    ('<a href="a.csv">A</a><a href="b.tsv">B</a>', "directory"),
    ('<nav><a href="/a">One</a><a href="/b">Two</a></nav>', "navigation"),
    ('<a href="/a">One</a><a href="/b">Two</a><a href="/c">Three</a>', "homepage"),
    ('<link rel="service-doc" href="/docs">', "api_available"),
    ('<title>Just a moment...</title><div id="root"></div><script></script>', "blocked"),
    ('<script type="application/ld+json">[{"title":"A"},{"title":"B"}]</script>', "json_ld"),
])
def test_guidance(html, expected):
    assert decide(200, "text/html", "https://example.org/", html).classification == expected


def test_navigation_does_not_hide_embedded_records():
    html = ('<nav><a href="/">Home</a></nav>'
            '<script type="application/json">{"items":[{"name":"A"},{"name":"B"}]}</script>')
    assert decide(200, "text/html", "https://example.org/", html).classification == "embedded"


@pytest.mark.parametrize("status", [401, 403, 429, 503, 200, None])
@pytest.mark.parametrize("restricted_at", [2, 3])
def test_browser_restriction_never_returns_earlier_sample(monkeypatch, status, restricted_at):
    calls = []

    def load(source):
        calls.append(source.mode)
        html = '<div id="root"></div>' if len(calls) == 1 else "<article>Sample</article>"
        if len(calls) == restricted_at:
            if status is None:
                raise main.HTTPException(422, "Denied by site rules")
            if status == 200:
                html = "<title>Just a moment...</title>"
            return dict(url=source.start_url, status=status, html=html)
        return dict(url=source.start_url, status=200, html=html)

    monkeypatch.setattr(main, "load", load)
    with pytest.raises(main.HTTPException) as caught:
        main.detect_fields(DetectRequest(start_url="https://example.org/items"))
    assert caught.value.status_code == 422
    assert calls == ["http"] + ["browser"] * (restricted_at - 1)


def test_repeated_menu_is_not_a_listing():
    menu = "<nav><ul>" + "".join(f'<li><a href="/{i}">Page {i}</a></li>' for i in range(8)) + "</ul></nav>"
    assert decide(200, "text/html", "https://example.org/", menu).classification == "navigation"


def test_reuse_first_response(monkeypatch):
    calls = []

    def load(source):
        calls.append(source.mode)
        return dict(url=source.start_url, status=200, html='[{"id":1},{"id":2}]', content_type="application/json")

    monkeypatch.setattr(main, "load", load)
    result = main.detect_fields(DetectRequest(start_url="https://example.org/items"))
    assert calls == ["http"]
    assert result["engine"]["mode"] == "api" and result["suggestions"][0]["count"] == 2
    assert result["tree"]["type"] == "array"


def test_challenge_on_browser_probe_stops_before_scroll(monkeypatch):
    calls = []

    def load(source):
        calls.append(source.mode)
        html = '<div id="root"></div>' if source.mode == "http" else "<title>Just a moment...</title>"
        return dict(url=source.start_url, status=200, html=html)

    monkeypatch.setattr(main, "load", load)
    with pytest.raises(main.HTTPException) as caught:
        main.detect_fields(DetectRequest(start_url="https://example.org/items"))
    assert caught.value.status_code == 422 and calls == ["http", "browser"]


@pytest.mark.parametrize("path, source, count", [
    ("/demo/api/products", "response", 18), ("/demo/embedded", "embedded", 5),
])
def test_auto_json_wizard_can_preview(server, path, source, count):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.set_default_timeout(30000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(server.url + "/#/new")
            page.get_by_label("Page address").fill(server.url + path)
            page.get_by_role("button", name="Find data").click()
            expect(page.locator('input[type=radio][value=api]')).to_be_checked(timeout=30000)
            expect(page.get_by_label("Where the JSON is")).to_have_value(source)
            expect(page.get_by_role("heading", name="The answer")).to_be_visible()
            with page.expect_response(lambda r: r.url.endswith("/api/preview")) as answer:
                page.get_by_role("button", name="Test on first page").click()
            assert answer.value.json()["count"] == count
            assert not errors
        finally:
            browser.close()
