"""API-mode scrapers end to end: the real app, real worker processes, the practice site's API endpoints.

POST bodies, read-only GraphQL, every kind of login, every kind of "next page", the answer's status/time/size, the
"too many requests" wait, and the rule that a login or a POST body never follows a redirect to another website.
Everything runs on this computer against the practice site (app/demo/routes.py); nothing is a live website."""

import base64
import json
import uuid

import pytest
from netsupport import Site, probe, redirect, reply

from app.vault import MARKER

NAME_AND_CITY = [{"name": "name", "path": "name"}, {"name": "city", "path": "city"}]
TOKEN = "demo-bearer-token"
KEY = "demo-secret-key"


def make(server, path, expect=201, **settings):
    body = {"name": f"api {uuid.uuid4().hex[:6]}", "start_url": server.url + path, "mode": "api",
            "api_fields": NAME_AND_CITY, "delay": 0.1, **settings}
    response = server.client.post("/api/scrapers", json=body)
    assert response.status_code == expect, response.text
    return response.json()["id"] if expect == 201 else response


def names(server, run):
    return [row["name"] for row in server.client.get(f"/api/runs/{run['id']}/items", params={"limit": 50}).json()["rows"]]


def log_of(server, run):
    return server.client.get(f"/api/runs/{run['id']}/log").json()["log"]


SEARCH = {"api_method": "POST", "api_post_authorized": True, "api_body_type": "json",
          "api_body": '{"query": "", "page": 1, "page_size": 3}', "api_item_path": "hits",
          "api_auth_type": "bearer", "api_headers": {"Authorization": f"Bearer {TOKEN}"}}


# ---------------------------------------------------------------- POST with a body

def test_a_post_search_follows_its_pages_through_a_page_number_in_the_body(server):
    scraper = make(server, "/demo/api/search", **SEARCH, api_pagination="page_param", api_page_param="page",
                   api_page_in="body", api_continue_path="has_more", max_pages=10)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"], run["pages"]) == ("completed", 8, 3), run  # 3 + 3 + 2, and it stopped by itself
    assert names(server, run)[0] == "Cedar Labs Consulting"


def test_a_search_term_in_the_body_narrows_the_answer(server):
    scraper = make(server, "/demo/api/search", **{**SEARCH, "api_body": '{"query": "amman", "page": 1, "page_size": 10}'})
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 4), run


def test_the_post_log_shows_each_request_with_its_status_and_time(server):
    run = server.run_to_end(make(server, "/demo/api/search", **SEARCH))
    log = log_of(server, run)
    assert "POST" in log and "-> HTTP 200 in" in log and TOKEN not in log


def test_the_rows_of_an_api_run_export_as_csv_json_and_excel_without_the_login(server):
    import csv
    import io
    from openpyxl import load_workbook

    scraper = make(server, "/demo/api/search", **SEARCH, api_pagination="page_param", api_page_param="page",
                   api_page_in="body", api_continue_path="has_more", max_pages=10)
    run = server.run_to_end(scraper)
    assert run["items"] == 8
    csv_text = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "csv"}).content.decode("utf-8-sig")
    table = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(table) == 8 and table[0]["name"] == "Cedar Labs Consulting" and "city" in table[0]
    as_json = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "json"}).json()
    assert len(as_json) == 8 and as_json[0]["name"] == "Cedar Labs Consulting"
    book = server.client.get(f"/api/runs/{run['id']}/export", params={"format": "xlsx"}).content
    sheet = load_workbook(io.BytesIO(book)).active
    assert sheet.max_row == 9 and [cell.value for cell in sheet[1]][:2] == ["name", "city"]
    for text in (csv_text, json.dumps(as_json), book.decode("latin-1")):
        assert TOKEN not in text


def test_a_post_cannot_be_saved_without_the_confirmation_or_with_a_body_that_could_change_data(server):
    refused = make(server, "/demo/api/search", expect=422, **{**SEARCH, "api_post_authorized": False})
    assert "Tick the box" in json.dumps(refused.json())
    graphql = {"api_method": "POST", "api_post_authorized": True, "api_body_type": "graphql",
               "api_body": "mutation { clearBusinesses }", "api_item_path": "data.x"}
    mutation = make(server, "/demo/graphql", expect=422, **graphql)
    assert "read-only" in json.dumps(mutation.json())
    body_on_get = make(server, "/demo/api/search", expect=422, **{**SEARCH, "api_method": "GET"})
    assert "can't have a body" in json.dumps(body_on_get.json())


# ---------------------------------------------------------------- GraphQL

QUERY = ("query Businesses($first: Int, $after: String) { businesses(first: $first, after: $after) "
         "{ totalCount edges { node { name city } } pageInfo { hasNextPage endCursor } } }")
GRAPHQL = {"api_method": "POST", "api_post_authorized": True, "api_body_type": "graphql", "api_body": QUERY,
           "api_variables": '{"first": 3}', "api_item_path": "data.businesses.edges[*].node",
           "api_headers": {"X-Demo-Key": KEY}, "api_auth_type": "api_key_header", "api_auth_name": "X-Demo-Key"}


def mutations_asked_for(server) -> int:
    return server.client.get("/demo/graphql/mutations").json()["count"]


def test_a_graphql_query_follows_its_cursor_inside_the_variables(server):
    before = mutations_asked_for(server)
    scraper = make(server, "/demo/graphql", **GRAPHQL, api_pagination="cursor_path", api_page_param="after",
                   api_page_in="body", api_cursor_path="data.businesses.pageInfo.endCursor",
                   api_continue_path="data.businesses.pageInfo.hasNextPage", max_pages=10)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"], run["pages"]) == ("completed", 8, 3), run
    assert names(server, run)[-1] == "Highland Hardware"
    assert mutations_asked_for(server) == before  # a read-only query never changes anything


def test_graphql_without_the_key_is_refused_with_a_message_about_the_key(server):
    run = server.run_to_end(make(server, "/demo/graphql", **{**GRAPHQL, "api_headers": {"X-Demo-Key": "wrong-key-123"}}))
    assert run["status"] == "blocked" and "API key (sent in a header)" in run["message"], run


def test_the_graphql_answer_is_shown_as_a_tree_for_picking_fields(server):
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/graphql", "mode": "api", **GRAPHQL}).json()
    assert answer["response"]["status"] == 200
    assert answer["suggestions"][0]["item_path"] == "data.businesses.edges"
    assert [child["key"] for child in answer["tree"]["children"]] == ["data"]


# ---------------------------------------------------------------- logins

def test_a_wrong_bearer_token_is_blocked_and_the_message_names_the_token(server):
    scraper = make(server, "/demo/api/search", **{**SEARCH, "api_headers": {"Authorization": "Bearer not-the-token-1"}})
    run = server.run_to_end(scraper)
    assert run["status"] == "blocked" and "bearer token" in run["message"] and "HTTP 401" in run["message"], run
    assert "not-the-token-1" not in json.dumps(run) and "not-the-token-1" not in log_of(server, run)


def test_a_basic_login_works_and_its_password_is_never_stored_readable_or_logged(server):
    login = "Basic " + base64.b64encode(b"demo:demo-password").decode()
    scraper = make(server, "/demo/api/basic", api_item_path="results", api_auth_type="basic",
                   api_headers={"Authorization": login})
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 4), run
    saved = server.client.get(f"/api/scrapers/{scraper}").json()["config"]
    assert saved["api_headers"] == {"Authorization": MARKER}
    assert "demo-password" not in log_of(server, run) and login.split()[1] not in log_of(server, run)
    assert b"demo-password" not in server.database.read_bytes()


def test_a_wrong_basic_password_names_the_user_name_and_password(server):
    wrong = "Basic " + base64.b64encode(b"demo:wrong-password").decode()
    run = server.run_to_end(make(server, "/demo/api/basic", api_item_path="results", api_auth_type="basic",
                                 api_headers={"Authorization": wrong}))
    assert run["status"] == "blocked" and "user name and password" in run["message"], run


def test_an_api_key_in_the_address_works_and_is_left_out_of_the_saved_rows(server):
    scraper = make(server, "/demo/api/businesses", api_item_path="results", api_auth_type="api_key_query",
                   api_auth_name="api_key", api_params={"api_key": KEY})
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 3), run
    rows = server.client.get(f"/api/runs/{run['id']}/items").json()["rows"]
    assert all(KEY not in row["source_url"] for row in rows)


def test_the_login_helper_values_are_checked_when_saving(server):
    answer = make(server, "/demo/api/search", expect=422, **{**SEARCH, "api_headers": {}})
    assert "bearer token" in json.dumps(answer.json()).lower()


# ---------------------------------------------------------------- the next page by Link header

def test_pagination_can_follow_the_link_header(server):
    scraper = make(server, "/demo/api/linked", api_item_path="results", api_pagination="link_header", max_pages=10)
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"], run["pages"]) == ("completed", 8, 3), run


# ---------------------------------------------------------------- what the test button shows

def test_a_test_request_reports_status_time_size_headers_and_the_tree(server):
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/api/linked", "mode": "api"}).json()
    response = answer["response"]
    assert response["status"] == 200 and response["content_type"].startswith("application/json")
    assert isinstance(response["elapsed_ms"], int) and response["elapsed_ms"] >= 0 and response["size"] > 100
    assert 'rel="next"' in response["headers"]["link"]
    assert answer["tree"]["type"] == "object" and answer["tree"]["children"][0]["key"] == "results"
    assert answer["tree"]["children"][0]["item_list"] is True
    assert answer["suggestions"][0]["item_path"] == "results"


def test_the_preview_reports_the_answer_too(server):
    answer = server.client.post("/api/preview", json={
        "start_url": server.url + "/demo/api/linked", "mode": "api", "api_item_path": "results",
        "api_fields": NAME_AND_CITY}).json()
    assert answer["count"] == 3 and answer["response"]["status"] == 200


def test_a_test_request_that_is_refused_says_what_to_check(server):
    answer = server.client.post("/api/detect", json={"start_url": server.url + "/demo/api/businesses", "mode": "api"})
    assert answer.status_code == 422 and "needs a login" in answer.json()["detail"]
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/api/search", "mode": "api", **{**SEARCH, "api_headers": {"Authorization": "Bearer nope-12345"}}})
    assert answer.status_code == 422 and "bearer token" in answer.json()["detail"]
    assert "nope-12345" not in answer.text


def test_a_login_that_the_server_echoes_back_is_hidden_in_the_answers_tree(server):
    """Some servers answer with the headers they were sent. The person's own login is never shown back to them."""
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/api/echo", "mode": "api", "api_auth_type": "bearer",
        "api_headers": {"Authorization": f"Bearer {TOKEN}"}, "api_params": {"unused": "param-value-98765"}}).json()
    shown = json.dumps(answer["tree"])
    assert "authorization" in shown and "hello" in shown  # the tree has the echoed text...
    assert TOKEN not in shown and f"Bearer {TOKEN}" not in shown  # ...without the login in it


def test_a_login_the_server_echoes_back_is_hidden_in_the_sample_rows_too(server):
    settings = {"start_url": server.url + "/demo/api/echo", "mode": "api", "api_auth_type": "bearer",
                "api_headers": {"Authorization": f"Bearer {TOKEN}"}}
    suggestions = server.client.post("/api/detect", json=settings).json()["suggestions"]
    assert suggestions and TOKEN not in json.dumps(suggestions) and "hello [hidden]" in json.dumps(suggestions)
    preview = server.client.post("/api/preview", json={
        **settings, "api_item_path": "items", "api_fields": [{"name": "note", "path": "note"}]}).json()
    assert preview["rows"][0] == {"note": "hello [hidden]"} and TOKEN not in json.dumps(preview)


def test_json_hidden_in_a_web_page_is_found_listed_and_read(server):
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/embedded", "mode": "api", "api_source": "embedded"}).json()
    labels = [block["label"] for block in answer["embedded_blocks"]]
    assert len(labels) == 2 and labels[0].startswith("script#__NEXT_DATA__")
    picked = [block["selector"] for block in answer["embedded_blocks"] if "__NEXT_DATA__" in block["label"]][0]
    scraper = make(server, "/demo/embedded", api_source="embedded", api_embedded_selector=picked,
                   api_item_path="props.pageProps.businesses")
    run = server.run_to_end(scraper)
    assert (run["status"], run["items"]) == ("completed", 5), run


def test_a_page_without_data_scripts_says_so(server):
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + "/demo/shop", "mode": "api", "api_source": "embedded"})
    assert answer.status_code == 422 and "No JSON was found inside this page" in answer.json()["detail"]


# ---------------------------------------------------------------- too many requests

def limited(server, who, wait=1, times=1):
    return make(server, f"/demo/api/limited?who={who}&wait={wait}&times={times}", api_item_path="results")


def calls(server, who) -> int:
    return server.client.get("/demo/api/limited-hits", params={"who": who}).json()["calls"]


def test_a_429_with_retry_after_is_waited_out_and_the_run_still_completes(server):
    who = uuid.uuid4().hex
    run = server.run_to_end(limited(server, who))
    assert (run["status"], run["items"]) == ("completed", 2), run
    log = log_of(server, run)
    assert "answered HTTP 429" in log and "Waiting 1 second" in log
    assert calls(server, who) == 2
    assert run["meter"]["api_attempts"] == 2
    assert "api_estimated_usd" not in run["meter"]


def test_a_site_that_keeps_saying_slow_down_ends_the_run_with_a_clear_reason(server):
    who = uuid.uuid4().hex
    run = server.run_to_end(limited(server, who, times=99), timeout=120)
    assert run["status"] == "failed" and "kept asking ScrapeDesk to slow down" in run["message"], run
    assert "3 waits" in run["message"] and calls(server, who) == 4  # the first try and the three that were allowed


def test_a_site_that_asks_for_an_hour_is_not_waited_for(server):
    who = uuid.uuid4().hex
    run = server.run_to_end(limited(server, who, wait=3600, times=99))
    assert run["status"] == "failed" and "1 hour" in run["message"] and "RATE_LIMIT_MAX_WAIT_SECONDS" in run["message"], run
    assert calls(server, who) == 1


def test_the_test_button_explains_a_429_too(server):
    who = uuid.uuid4().hex
    answer = server.client.post("/api/detect", json={
        "start_url": server.url + f"/demo/api/limited?who={who}&wait=3600&times=99", "mode": "api"})
    assert answer.status_code == 422 and "1 hour" in answer.json()["detail"]


# ---------------------------------------------------------------- a login or a body never follows a redirect elsewhere

def post_to(site, path, **extra):
    return {"start_url": site.url + path, "mode": "api", "api_method": "POST", "api_post_authorized": True,
            "api_body_type": "json", "api_body": '{"secret-search": "private words"}',
            "api_headers": {"X-Api-Key": "key-for-site-one"}, **extra}


@pytest.fixture
def two_sites():
    seen = []

    def record(handler):
        seen.append((handler.path, handler.body))
        reply(handler, 200, b'{"results": []}', "application/json")

    elsewhere = Site({"/": record})
    start = Site({"/moved": redirect(elsewhere.url + "/landing", 307), "/here": redirect("/landing", 307),
                  "/landing": record})
    yield start, elsewhere, seen
    start.stop()
    elsewhere.stop()


def test_a_post_redirected_to_another_site_is_not_sent_there(two_sites):
    start, elsewhere, seen = two_sites
    result = probe(post_to(start, "/moved"), allow=[start.allow, elsewhere.allow])
    assert "redirected a POST request to a different website" in result["error"]
    assert elsewhere.requests == [] and seen == []  # nothing, not even a request, reached the other site


def test_a_post_redirected_within_the_same_site_keeps_its_body(two_sites):
    start, elsewhere, seen = two_sites
    result = probe(post_to(start, "/here"), allow=[start.allow, elsewhere.allow])
    assert not result["error"] and result["page"]["status"] == 200
    assert seen == [("/landing", b'{"secret-search": "private words"}')]
    assert start.requests[-1]["headers"]["x-api-key"] == "key-for-site-one"


def test_a_get_redirected_to_another_site_loses_the_login_header(two_sites):
    start, elsewhere, _ = two_sites
    result = probe({"start_url": start.url + "/moved", "mode": "api", "api_headers": {"X-Api-Key": "key-for-site-one"}},
                   allow=[start.allow, elsewhere.allow])
    assert not result["error"]
    assert elsewhere.requests and "x-api-key" not in elsewhere.requests[0]["headers"]
