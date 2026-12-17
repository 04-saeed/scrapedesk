"""The JSON/API screen of the dashboard, in a real browser: the request settings, the login helper, the answer bar and
the clickable tree. What the screen sends is read from the requests the page makes, so a box that is not wired to
anything would fail here. Everything talks to the practice site on this computer; nothing is a live website."""

import base64
import json

import pytest
from playwright.sync_api import sync_playwright

from app.vault import MARKER

TOKEN = "demo-bearer-token"
KEY = "demo-secret-key"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        yield chromium
        chromium.close()


@pytest.fixture
def screen(browser, server):
    page = browser.new_page(viewport={"width": 1200, "height": 1400})
    page.set_default_timeout(15_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{server.url}/#/new")
    page.get_by_label("Page address").wait_for()
    yield page, errors
    page.close()
    assert errors == [], errors  # no script error on any screen of any test


def start(page, server, path):
    page.get_by_label("Page address").fill(server.url + path)
    page.locator("input[type=radio][value=api]").check(force=True)


def send(page):
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/detect")) as response:
        page.get_by_role("button", name="Send request").click()
    return response.value


def sent_by(response):
    return json.loads(response.request.post_data)


def columns(page):
    """The (name, JSON path) pairs of the column rows now on screen."""
    names = page.locator('input[aria-label^="API column"][aria-label$=": name"]')
    paths = page.locator('input[aria-label^="API column"][aria-label$=": JSON path"]')
    return [(names.nth(i).input_value(), paths.nth(i).input_value()) for i in range(names.count())]


def test_the_post_boxes_appear_only_for_a_post(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/search")
    assert page.get_by_label("Request body").is_hidden()
    page.get_by_label("Request method").select_option("POST")
    assert page.get_by_role("checkbox", name="I am allowed to send this request").is_visible()
    assert page.get_by_label("Kind of body").is_visible() and page.get_by_label("GraphQL variables").is_hidden()
    page.get_by_label("Kind of body").select_option("graphql")
    assert page.get_by_label("GraphQL variables").is_visible() and "Only read-only queries are sent" in page.content()
    page.get_by_label("Request method").select_option("GET")
    assert page.get_by_label("Kind of body").is_hidden()


def test_a_post_is_not_sent_until_the_box_is_ticked(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/search")
    page.get_by_label("Request method").select_option("POST")
    page.get_by_label("Kind of body").select_option("json")
    page.get_by_label("Request body").fill('{"query": "", "page": 1}')
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill(TOKEN)
    page.get_by_role("button", name="Send request").click()
    notice = page.locator(".problem")
    notice.wait_for()
    assert "Tick the box" in notice.inner_text()


def test_a_search_is_sent_with_its_body_and_login_and_the_answer_is_shown(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/search")
    page.get_by_label("Request method").select_option("POST")
    page.get_by_role("checkbox", name="I am allowed to send this request").check()
    page.get_by_label("Kind of body").select_option("json")
    page.get_by_label("Request body").fill('{"query": "amman", "page": 1, "page_size": 10}')
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill(TOKEN)

    reply = send(page)
    payload = sent_by(reply)
    assert reply.ok, reply.text()
    assert payload["api_method"] == "POST" and payload["api_post_authorized"] is True
    assert payload["api_body_type"] == "json" and json.loads(payload["api_body"])["query"] == "amman"
    assert payload["api_headers"] == {"Authorization": f"Bearer {TOKEN}"} and payload["api_auth_type"] == "bearer"

    page.locator(".response-bar").wait_for()
    bar = page.locator(".response-bar").inner_text()
    assert "HTTP 200 OK" in bar and "Time" in bar and "Size" in bar
    assert page.locator("[data-chip=type]").inner_text() == "application/json"

    # Auto-detect picked the list; the tree says which one is in use
    assert page.get_by_label("Item path").input_value() == "hits"
    assert page.get_by_role("button", name="Use hits as the list of items").get_attribute("aria-pressed") == "true"
    assert [name for name, _ in columns(page)] == ["id", "name", "category", "city"]


def test_a_value_can_be_added_to_the_columns_from_the_tree(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/nested")
    send(page)
    page.locator(".json-tree").wait_for()
    assert page.get_by_label("Item path").input_value() == 'data."company-list"'  # quoted, the way JMESPath wants it
    paths = [path for _, path in columns(page)]
    assert '"business-name"' in paths
    assert "tags" not in paths
    page.get_by_role("button", name="Add tags as a column").click()
    assert columns(page)[-1] == ("tags", "tags")
    assert page.get_by_role("button", name="tags is the column tags").is_disabled()  # it can't be added twice
    with page.expect_response(lambda r: "/api/preview" in r.url) as tested:
        page.get_by_role("button", name="Test on first page").click()
    first = tested.value.json()["rows"][0]
    assert first["business_name"] == "Cedar Labs Consulting"
    assert json.loads(first["tags"])[0] == "Software"
    assert page.locator("mark.hl").inner_text() == "8 items"


def test_the_whole_answer_can_be_used_as_one_item(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/search")
    page.get_by_label("Request method").select_option("POST")
    page.get_by_role("checkbox", name="I am allowed to send this request").check()
    page.get_by_label("Kind of body").select_option("json")
    page.get_by_label("Request body").fill('{"query": "amman", "page": 1, "page_size": 10}')
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill(TOKEN)
    send(page)
    page.get_by_role("button", name="Use hits as the list of items").wait_for()
    for name, _ in columns(page):
        page.get_by_role("button", name=f"Remove {name}").first.click()
    assert columns(page) == []
    page.get_by_role("button", name="Use the whole answer as one item").click()
    assert page.get_by_label("Item path").input_value() == ""
    assert [name for name, _ in columns(page)] == ["query", "page", "total", "has_more"]
    with page.expect_response(lambda r: "/api/preview" in r.url) as tested:
        page.get_by_role("button", name="Test on first page").click()
    row = tested.value.json()["rows"][0]
    assert row["query"] == "amman" and row["total"] == "4"


def test_the_tree_opens_and_closes_with_the_keyboard_and_says_so(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/nested")
    send(page)
    tree = page.locator(".json-tree")
    tree.wait_for()
    assert tree.get_attribute("role") == "tree"
    meta = tree.locator("button.tree-toggle[data-path=meta]")
    assert meta.get_attribute("aria-expanded") == "false" and meta.get_attribute("aria-label") == "Show meta"
    meta.focus()
    page.keyboard.press("Enter")
    meta = tree.locator("button.tree-toggle[data-path=meta]")
    assert meta.get_attribute("aria-expanded") == "true" and meta.get_attribute("aria-label") == "Hide meta"
    assert meta.evaluate("element => element === document.activeElement")  # focus stays on the button that was used
    assert "source" in tree.inner_text()
    page.keyboard.press("Space")
    assert tree.locator("button.tree-toggle[data-path=meta]").get_attribute("aria-expanded") == "false"


def test_a_long_list_shows_how_many_more_there_are(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/nested")
    send(page)
    assert "and 5 more with the same shape" in page.locator(".json-tree").inner_text()


def test_a_refused_request_shows_what_to_check_under_the_address(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/businesses")  # needs a key
    page.get_by_role("button", name="Send request").click()
    notice = page.locator(".problem")
    notice.wait_for()
    assert "HTTP 401" in notice.inner_text() and "needs a login" in notice.inner_text()


# ---------------------------------------------------------------- the login helper

def test_the_basic_login_is_written_as_a_header_from_two_plain_boxes(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/basic")
    page.get_by_label("How to log in").select_option("basic")
    page.get_by_label("User name").fill("demo")
    page.get_by_label("Password", exact=True).fill("demo-password")
    reply = send(page)
    expected = "Basic " + base64.b64encode(b"demo:demo-password").decode()
    assert sent_by(reply)["api_headers"] == {"Authorization": expected} and reply.ok


def test_an_api_key_can_go_in_a_header_or_in_the_address(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/businesses")
    page.get_by_label("How to log in").select_option("api_key_header")
    page.get_by_label("Name of the key").fill("X-Demo-Key")
    page.get_by_label("API key", exact=True).fill(KEY)
    assert sent_by(send(page))["api_headers"] == {"X-Demo-Key": KEY}

    page.get_by_label("How to log in").select_option("api_key_query")  # the header is taken away, not left behind
    page.get_by_label("Name of the key").fill("api_key")
    page.get_by_label("API key", exact=True).fill(KEY)
    reply = send(page)
    payload = sent_by(reply)
    assert payload["api_headers"] == {} and payload["api_params"] == {"api_key": KEY} and reply.ok


def test_changing_the_name_of_a_key_moves_its_value(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/businesses")
    page.get_by_label("How to log in").select_option("api_key_header")
    page.get_by_label("Name of the key").fill("X-One")
    page.get_by_label("API key", exact=True).fill("value-123456")
    page.get_by_label("Name of the key").fill("X-Two")
    page.get_by_text("Headers, parameters and pagination").click()
    assert page.get_by_label("Header 1 name").input_value() == "X-Two" and page.get_by_label("Header 2 name").count() == 0
    assert page.get_by_label("Header 1 value").input_value() == "value-123456"


def test_taking_the_login_away_takes_its_value_away_and_something_else_keeps_it(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/echo")
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill("some-token-123")
    page.get_by_label("How to log in").select_option("custom")  # "something else" leaves the header for the person to edit
    assert sent_by(send(page))["api_headers"] == {"Authorization": "Bearer some-token-123"}
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("How to log in").select_option("none")
    assert sent_by(send(page))["api_headers"] == {}


def test_typing_a_new_token_replaces_what_was_there_and_emptying_the_box_removes_it(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/echo")
    page.get_by_label("How to log in").select_option("bearer")
    token = page.get_by_label("Bearer token")
    token.fill("first-token-123")
    token.fill("second-token-456")
    assert sent_by(send(page))["api_headers"] == {"Authorization": "Bearer second-token-456"}
    token.fill("")
    assert sent_by(send(page))["api_headers"] == {}


def test_the_echoed_login_is_hidden_in_the_answer_shown_on_screen(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/echo")
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill("echoed-token-98765")
    send(page)
    page.locator(".json-tree").wait_for()
    page.get_by_role("button", name="Show you_sent").click()
    shown = page.locator(".json-tree").inner_text()
    assert "authorization" in shown and "echoed-token-98765" not in page.content()


# ---------------------------------------------------------------- JSON inside a page

def test_json_hidden_in_a_page_can_be_chosen_from_the_scripts_found(screen, server):
    page, _ = screen
    start(page, server, "/demo/embedded")
    page.get_by_label("Where the JSON is").select_option("embedded")
    assert page.get_by_label("Selector of the script").is_visible()
    send(page)
    picker = page.get_by_label("Scripts that hold data")
    picker.wait_for()
    assert "script#__NEXT_DATA__" in picker.inner_text()
    with page.expect_response(lambda r: r.url.endswith("/api/detect")):
        picker.select_option(index=1)
    assert page.get_by_label("Selector of the script").input_value() == "script#__NEXT_DATA__"
    page.locator(".json-tree").wait_for()
    page.get_by_role("button", name="Use businesses as the list of items").click()
    assert page.get_by_label("Item path").input_value() == "props.pageProps.businesses"


# ---------------------------------------------------------------- GraphQL

def graphql(page, query, variables=""):
    page.get_by_label("Request method").select_option("POST")
    page.get_by_role("checkbox", name="I am allowed to send this request").check()
    page.get_by_label("Kind of body").select_option("graphql")
    page.get_by_label("Request body").fill(query)
    if variables:
        page.get_by_label("GraphQL variables").fill(variables)


def test_a_graphql_mutation_is_refused_with_a_clear_reason(screen, server):
    page, _ = screen
    start(page, server, "/demo/graphql")
    graphql(page, "mutation { clearBusinesses }")
    page.get_by_role("button", name="Send request").click()
    notice = page.locator(".problem")
    notice.wait_for()
    assert "read-only" in notice.inner_text() and "mutation" in notice.inner_text()


def test_a_graphql_query_can_be_sent_and_its_edges_listed(screen, server):
    page, _ = screen
    start(page, server, "/demo/graphql")
    graphql(page, "query B($first: Int) { businesses(first: $first) { edges { node { name city } } } }", '{"first": 4}')
    page.get_by_label("How to log in").select_option("api_key_header")
    page.get_by_label("Name of the key").fill("X-Demo-Key")
    page.get_by_label("API key", exact=True).fill(KEY)
    reply = send(page)
    assert reply.ok, reply.text()
    suggestion = reply.json()["suggestions"][0]
    assert suggestion["item_path"] == "data.businesses.edges" and suggestion["count"] == 4


# ---------------------------------------------------------------- saved logins stay hidden

def test_a_saved_login_comes_back_as_a_marker_and_the_saved_scraper_still_sends(screen, server):
    page, _ = screen
    start(page, server, "/demo/api/search")
    page.get_by_label("Request method").select_option("POST")
    page.get_by_role("checkbox", name="I am allowed to send this request").check()
    page.get_by_label("Kind of body").select_option("json")
    page.get_by_label("Request body").fill('{"query": "", "page": 1, "page_size": 3}')
    page.get_by_label("How to log in").select_option("bearer")
    page.get_by_label("Bearer token").fill(TOKEN)
    send(page)
    page.get_by_label("Name", exact=True).fill("ui search scraper")
    page.get_by_role("button", name="Save", exact=True).click()
    page.wait_for_url("**/#/scrapers")

    saved = next(s for s in server.client.get("/api/scrapers").json() if s["config"]["name"] == "ui search scraper")
    config = server.client.get(f"/api/scrapers/{saved['id']}").json()["config"]
    assert config["api_headers"] == {"Authorization": MARKER} and config["api_auth_type"] == "bearer"
    assert config["api_method"] == "POST" and config["api_post_authorized"] is True and config["api_item_path"] == "hits"
    assert TOKEN.encode() not in server.database.read_bytes()

    page.goto(f"{server.url}/#/edit/{saved['id']}")
    token = page.get_by_label("Bearer token")
    token.wait_for()
    assert token.get_attribute("type") == "password" and token.input_value() == MARKER
    assert page.get_by_label("How to log in").input_value() == "bearer"
    assert TOKEN not in page.content()
    with page.expect_response(lambda r: r.url.endswith(f"/api/detect?scraper_id={saved['id']}")) as again:
        page.get_by_role("button", name="Send request").click()
    assert again.value.ok and sent_by(again.value)["api_headers"] == {"Authorization": MARKER}  # the browser never held it
