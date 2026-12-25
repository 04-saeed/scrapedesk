"""Fast tests of the pure functions: extraction, detection, comparison and export."""

import io

import pytest
from openpyxl import load_workbook

from app import config
from app import compare, export
from app.engine.ai import parse_reply, simplify_html
from app.engine.detect import detect, find_load_more
from app.engine.extract import extract_rows, extract_rows_with_links, find_next_url, looks_js_rendered, looks_like_challenge
from app.engine.smart import decide
from app.models import FieldRule, ScraperConfig

PAGE = """
<html><body>
  <nav><ul><li><a href="/a">Home</a></li><li><a href="/b">About</a></li><li><a href="/c">Help</a></li></ul></nav>
  <div class="result"><div class="name">Alpha</div><span class="cost">$5.00</span>
    <a href="/item/1">More</a><img data-src="/1.png" src="data:image/gif;base64,xx"></div>
  <div class="result"><div class="name">Beta</div><span class="cost">$7.50</span>
    <a href="/item/2">More</a><img src="/2.png"></div>
  <div class="result"><div class="name">Gamma</div><span class="cost">$9.00</span>
    <a href="javascript:alert(1)">More</a><img src="/3.png"></div>
  <ul><li class="next"><a href="?page=2">Next</a></li></ul>
</body></html>
"""


def rules(*specs):
    return [FieldRule(name=n, selector=s, type=t) for n, s, t in specs]


def test_extracts_text_links_and_images():
    rows = extract_rows(PAGE, "https://shop.test/list", "div.result",
                        rules(("name", ".name", "text"), ("link", "a", "link"), ("image", "img", "image")))
    assert rows[0] == {"name": "Alpha", "link": "https://shop.test/item/1", "image": "https://shop.test/1.png"}
    assert rows[2]["link"] == ""  # javascript: links are dropped


def test_xpath_stays_inside_each_item():
    rows = extract_rows(PAGE, "https://shop.test/", "//div[@class='result']", rules(("cost", "//span", "text")))
    assert [r["cost"] for r in rows] == ["$5.00", "$7.50", "$9.00"]


def test_text_of_neighbouring_blocks_is_separated():
    html = "<ul><li><div>Name</div><div>Price</div></li></ul>"
    assert extract_rows(html, "https://a.test", "li", rules(("all", "", "text"))) == [{"all": "Name Price"}]


def test_extracts_email_and_phone_from_links_and_text():
    html = ("<div class='biz'>"
            "<a href='mailto:info@example.test?subject=hi'>Email us</a>"
            "<a href='tel:+962790123456'>Call</a>"
            "<p>Or reach the front desk at +962 6 580 1234 any time.</p>"
            "</div>")
    rows = extract_rows(html, "https://a.test", "div.biz", rules(
        ("email", "a:nth-of-type(1)", "email"), ("phone", "a:nth-of-type(2)", "phone"),
        ("desk_phone", "p", "phone")))
    assert rows[0]["email"] == "info@example.test"
    assert rows[0]["phone"] == "+962 7 9012 3456"
    assert rows[0]["desk_phone"] == "+962 6 580 1234"


def test_extracts_email_from_plain_text_when_no_mailto_link():
    html = "<div class='biz'><p>Write to sales@shop.test for a quote.</p></div>"
    rows = extract_rows(html, "https://a.test", "div.biz", rules(("email", "p", "email")))
    assert rows[0]["email"] == "sales@shop.test"


def test_extract_rows_with_links_pairs_each_item_with_its_detail_link():
    html = ("<ul><li><a href='/biz/1'>Alpha</a></li>"
            "<li><a href='/biz/2'>Beta</a></li>"
            "<li><span>No link here</span></li></ul>")
    pairs = extract_rows_with_links(html, "https://a.test", "li", rules(("name", "", "text")), "a")
    assert [link for _, link in pairs] == ["https://a.test/biz/1", "https://a.test/biz/2", ""]
    assert [row["name"] for row, _ in pairs] == ["Alpha", "Beta", "No link here"]


def test_disabled_pagination_controls():
    url = "https://shop.test/list"
    for marker in ('disabled', 'inert', 'aria-disabled="TRUE"', 'class="next disabled"', 'class="is-disabled"'):
        html = f'<li {marker}><a rel="next" href="?page=2">Next</a></li>'
        for selector in ("", "li", "a", "a::attr(href)", "//a/@href"):
            assert find_next_url(html, url, selector) == ""
        assert find_next_url(f'<a {marker} href="?page=2">2</a>', url) == ""
    html += '<a aria-disabled="false" href="?page=2">Next</a>'
    assert find_next_url(html, url) == url + "?page=2"


def test_finds_the_next_page():
    assert find_next_url(PAGE, "https://shop.test/list") == "https://shop.test/list?page=2"
    assert find_next_url(PAGE, "https://shop.test/list", "li.next") == "https://shop.test/list?page=2"
    assert find_next_url("<p>end</p>", "https://shop.test/list") == ""


NUMBERED_PAGES = ('<ul><li class="result">Item</li></ul>'
                  '<nav class="pagination"><a href="?page=1">1</a><a href="?page=2">2</a>'
                  '<a href="?page=3">3</a><a href="?page=4">4</a></nav>')


def test_finds_numbered_pages_with_no_next_link():
    assert find_next_url(NUMBERED_PAGES, "https://shop.test/list?page=1") == "https://shop.test/list?page=2"
    assert find_next_url(NUMBERED_PAGES, "https://shop.test/list?page=3") == "https://shop.test/list?page=4"
    assert find_next_url(NUMBERED_PAGES, "https://shop.test/list?page=4") == ""  # no "5" link exists


def test_finds_numbered_pages_from_a_url_path_segment():
    html = '<ul><li>Item</li></ul><a href="/list/page/3">3</a>'
    assert find_next_url(html, "https://shop.test/list/page/2") == "https://shop.test/list/page/3"


def test_detects_repeating_items_and_ignores_menus():
    best = detect(PAGE, "https://shop.test/list")[0]
    assert best["item_selector"] == "div.result"
    assert best["count"] == 3
    assert {f["name"] for f in best["fields"]} == {"name", "price", "link", "image"}


def test_finds_a_load_more_button():
    html = '<div class="grid"></div><p><button id="more">Load more</button></p>'
    assert find_load_more(html) == "button#more"
    assert find_load_more("<p>No such button here</p>") == ""
    assert find_load_more('<nav><button>Load more</button></nav>') == ""  # inside an ignored region


def test_detects_tables():
    html = ("<table><tr><th>City</th><th>Population</th></tr>"
            + "".join(f"<tr><td>City {i}</td><td>{i}000</td></tr>" for i in range(1, 6)) + "</table>")
    best = detect(html, "https://a.test")[0]
    assert best["kind"] == "table"
    assert best["count"] == 5
    assert [f["name"] for f in best["fields"]] == ["city", "population"]


def test_challenge_pages_are_recognised():
    assert looks_like_challenge("<title>Just a moment...</title>")
    assert looks_like_challenge('<body><div class="g-recaptcha"></div></body>')
    assert not looks_like_challenge("<p>Welcome to our shop</p>")
    assert not looks_like_challenge("<body><p>" + "Real content. " * 60 + '</p><div class="g-recaptcha"></div></body>')


MENU = "<nav><ul>" + "".join(f'<li><a href="/m{i}">Menu {i}</a></li>' for i in range(9)) + "</ul></nav>"


def test_suggested_selector_never_matches_menu_entries():
    jobs = "".join(f'<li class="p-4"><a href="/job/{i}"><h2>Role {i}</h2><p>Company {i}</p></a></li>' for i in range(5))
    html = f'{MENU}<ul class="grid">{jobs}</ul>'
    for suggestion in detect(html, "https://a.test"):
        assert suggestion["count"] == 5, suggestion


def test_full_title_is_used_when_link_text_is_cut_off():
    books = "".join(f'<div class="book"><h3><a href="/{i}" title="A long book title {i}">A long ...</a></h3>'
                    f"<p>£{i}.00</p></div>" for i in range(1, 6))
    best = detect(books, "https://a.test")[0]
    assert "A long book title 1" in best["rows"][0].values()
    assert "A long ..." not in best["rows"][0].values()


SPA_SHELL = '<html><body><div id="root"></div><script src="bundle.js"></script></body></html>'


def test_js_shell_pages_are_recognised():
    assert looks_js_rendered(SPA_SHELL)
    assert not looks_js_rendered(PAGE)  # the fixture page already has real content


def test_smart_mode_stays_on_http_when_a_list_is_found():
    decision = decide(200, "text/html", "https://a.test/list", PAGE)
    assert decision.mode == "http" and decision.classification == "list"


def test_smart_mode_switches_to_browser_for_a_js_shell():
    decision = decide(200, "text/html", "https://a.test/app", SPA_SHELL)
    assert decision.mode == "browser" and decision.classification == "js_rendered"
    assert "javascript" in decision.reason.lower()


def test_smart_mode_recognises_json_and_downloadable_files():
    json_decision = decide(200, "application/json", "https://a.test/api/items", '{"items": []}')
    assert json_decision.mode == "api" and json_decision.classification == "json"

    file_decision = decide(200, "application/pdf", "https://a.test/report.pdf", "")
    assert file_decision.mode == "file" and file_decision.classification == "file"

    csv_decision = decide(200, "text/plain", "https://a.test/export.csv", "a,b\n1,2\n")
    assert csv_decision.mode == "file" and csv_decision.classification == "file"


def test_smart_mode_never_escalates_a_block_to_try_another_engine():
    challenge = "<title>Just a moment...</title>"
    decision = decide(503, "text/html", "https://a.test/", challenge)
    assert decision.mode == "http" and decision.classification == "blocked"
    assert "does not switch engines" in decision.reason

    forbidden = decide(403, "text/html", "https://a.test/", "<p>Forbidden</p>")
    assert forbidden.classification == "blocked"


def test_comparison_reports_added_removed_and_changed():
    before = [{"link": "/1", "price": "5"}, {"link": "/2", "price": "7"}]
    after = [{"link": "/2", "price": "8"}, {"link": "/3", "price": "9"}]
    result = compare.compare(before, after, "link")
    assert result["added"] == [{"link": "/3", "price": "9"}]
    assert result["removed"] == [{"link": "/1", "price": "5"}]
    assert result["changed"][0]["changes"] == {"price": {"old": "7", "new": "8"}}


def test_exports_cannot_inject_spreadsheet_formulas():
    rows = [{"a": '=HYPERLINK("http://evil.test")', "b": "-5.50"}]
    text = export.to_csv(rows, ["a", "b"]).decode("utf-8-sig")
    assert "'=HYPERLINK" in text and ",-5.50" in text
    sheet = load_workbook(io.BytesIO(export.to_xlsx(rows, ["a", "b"]))).active
    assert sheet["A2"].data_type == "s"


@pytest.mark.parametrize("change", [
    {"start_url": "file:///etc/passwd"},
    {"item_selector": "div[["},
    {"schedule_minutes": 1},
    {"key_field": "missing"},
])
def test_bad_settings_are_rejected(change):
    settings = {"start_url": "https://a.test", "item_selector": "li", "fields": [{"name": "t"}], **change}
    with pytest.raises(ValueError):
        ScraperConfig.model_validate(settings)


def test_ai_reply_is_parsed_and_validated():
    reply = '```json\n{"item_selector": "li", "fields": [{"name": "title", "selector": "a"}]}\n```'
    assert parse_reply(reply).item_selector == "li"
    with pytest.raises(ValueError):
        parse_reply("I cannot help with that.")


def test_page_is_simplified_before_sending_to_ai():
    text = simplify_html("<html><head><style>x{}</style></head><body><script>bad()</script>"
                         "<div class='a' onclick='x()'>Hi</div></body></html>")
    assert "bad()" not in text and "onclick" not in text and 'class="a"' in text


def test_secrets_are_hidden_from_logs(monkeypatch):
    monkeypatch.setattr(config, "PROXY_URL", "http://login:p%40ss-word@gw.example.test:823")
    monkeypatch.setattr(config, "AI_API_KEY", "key-123456")
    log = "proxy http://login:p%40ss-word@gw.example.test:823 auth p@ss-word key key-123456 ok"
    assert config.hide_secrets(log) == "proxy [hidden] auth [hidden] key [hidden] ok"
