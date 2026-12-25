"""The API spider, in-process: what request it builds and what it asks for next.

Same style as test_spider.py: the spider is built directly and fed made-up responses (no reactor, no network, no
database). The requests that really go over the wire are tested in test_api_e2e.py."""

import base64
import json

import scrapy
from scrapy.http import TextResponse

from app import db
from app.engine.api_spider import ApiSpider
from app.engine.spider import Outcome
from app.models import ScraperConfig

FIELDS = [{"name": "name", "path": "name"}]


def spider(**overrides):
    settings = dict(name="t", start_url="https://api.example.com/items", mode="api", api_item_path="results",
                    api_fields=FIELDS, max_pages=5, max_items=100)
    source = ScraperConfig(**{**settings, **overrides})
    return ApiSpider(source=source, outcome=Outcome(run_id=1))


def first_request(s: ApiSpider) -> scrapy.Request:
    import asyncio

    async def collect():
        return [request async for request in s.start()]

    found = asyncio.run(collect())
    assert len(found) == 1, s.outcome.error
    return found[0]


def answer(request, data, status=200, headers=None):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    return TextResponse(url=request.url, body=body, status=status, encoding="utf-8", request=request,
                        headers={"Content-Type": "application/json", **(headers or {})})


def results(s, response):
    return list(s.parse(response))


def rows(found):
    return [item for item in found if isinstance(item, dict)]


def requests_in(found):
    return [item for item in found if isinstance(item, scrapy.Request)]


def quiet(monkeypatch):
    monkeypatch.setattr(db, "set_pages", lambda *args, **kwargs: None)


def body_of(request):
    return json.loads(request.body)


# ---------------------------------------------------------------- the first request

def test_a_get_request_sends_no_body_and_asks_for_json():
    request = first_request(spider())
    assert request.method == "GET" and request.body == b""
    assert request.headers["Accept"].startswith(b"application/json")


def test_a_json_post_sends_the_body_and_its_content_type():
    s = spider(api_method="POST", api_post_authorized=True, api_body_type="json", api_body='{"q": "a", "page": 1}')
    request = first_request(s)
    assert request.method == "POST" and body_of(request) == {"q": "a", "page": 1}
    assert request.headers["Content-Type"] == b"application/json"


def test_a_form_post_is_sent_as_a_web_form():
    request = first_request(spider(api_method="POST", api_post_authorized=True, api_body_type="form", api_body="q=a b&page=1"))
    assert request.body == b"q=a+b&page=1" and request.headers["Content-Type"] == b"application/x-www-form-urlencoded"


def test_a_graphql_post_sends_the_query_and_the_variables_only():
    query = "query Q($first: Int) { items(first: $first) { name } }"
    request = first_request(spider(api_method="POST", api_post_authorized=True, api_body_type="graphql",
                                   api_body=query, api_variables='{"first": 2}'))
    assert body_of(request) == {"query": query, "variables": {"first": 2}}


def test_the_persons_own_content_type_is_not_overwritten():
    request = first_request(spider(api_method="POST", api_post_authorized=True, api_body_type="json", api_body="{}",
                                   api_headers={"Content-Type": "application/vnd.api+json"}))
    assert request.headers["Content-Type"] == b"application/vnd.api+json"


def test_a_saved_request_that_is_no_longer_allowed_is_not_sent():
    """Settings can be edited by hand in the database; the rules are applied again when the run starts."""
    s = spider(api_method="POST", api_post_authorized=True, api_body_type="graphql", api_body="query { a }")
    s.source.api_body = "mutation { clearAll }"  # as if changed behind the scenes
    import asyncio

    async def collect():
        return [request async for request in s.start()]

    assert asyncio.run(collect()) == []
    assert "request was not sent" in s.outcome.error and "mutation" in s.outcome.error


def test_a_post_without_the_confirmation_is_not_sent_either():
    s = spider(api_method="POST", api_post_authorized=True, api_body_type="json", api_body="{}")
    s.source.api_post_authorized = False
    import asyncio

    async def collect():
        return [request async for request in s.start()]

    assert asyncio.run(collect()) == [] and "Tick the box" in s.outcome.error


# ---------------------------------------------------------------- the login goes only to the site it was set up for

def test_headers_and_parameters_go_to_the_start_site_and_the_parameters_win_over_the_address():
    s = spider(start_url="https://api.example.com/items?key=old&x=1", api_headers={"X-Api-Key": "secret-key-1"},
               api_params={"key": "new-key-1"})
    request = first_request(s)
    assert request.headers["X-Api-Key"] == b"secret-key-1"
    assert "key=new-key-1" in request.url and "key=old" not in request.url and "x=1" in request.url


def test_a_next_link_to_another_site_gets_no_login_and_no_parameters(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_headers={"Authorization": "Bearer tok-123456"}, api_params={"key": "k-123456"},
               api_pagination="cursor_path", api_cursor_path="next")
    request = first_request(s)
    found = results(s, answer(request, {"results": [{"name": "a"}], "next": "https://elsewhere.example.org/page2"}))
    follow = requests_in(found)[0]
    assert follow.url == "https://elsewhere.example.org/page2"
    assert b"Authorization" not in follow.headers and "k-123456" not in follow.url


def test_a_next_link_on_the_same_site_keeps_the_login_and_gets_the_parameters(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_headers={"Authorization": "Bearer tok-123456"}, api_params={"key": "k-123456"},
               api_pagination="cursor_path", api_cursor_path="next")
    found = results(s, answer(first_request(s), {"results": [{"name": "a"}], "next": "https://api.example.com/items?cursor=2"}))
    follow = requests_in(found)[0]
    assert follow.headers["Authorization"] == b"Bearer tok-123456"
    assert "cursor=2" in follow.url and "key=k-123456" in follow.url


def test_saved_rows_never_record_the_key_they_were_fetched_with(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_params={"api_key": "k-123456"})
    found = results(s, answer(first_request(s), {"results": [{"name": "a"}]}))
    assert "k-123456" not in rows(found)[0]["source_url"] and "api_key" not in rows(found)[0]["source_url"]


# ---------------------------------------------------------------- following pages

def test_page_numbers_in_the_address_go_up_by_one(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="page_param", api_page_param="page")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"results": [{"name": "a"}]})))[0]
    assert follow.url == "https://api.example.com/items?page=2"
    again = requests_in(results(s, answer(follow, {"results": [{"name": "b"}]})))[0]
    assert again.url == "https://api.example.com/items?page=3"


def test_offsets_grow_by_the_page_size(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="offset_param", api_page_param="offset", api_page_size=25)
    follow = requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}]})))[0]
    assert follow.url.endswith("offset=25")


def test_a_cursor_that_is_a_token_goes_into_the_address(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="cursor_path", api_page_param="after", api_cursor_path="meta.next")
    follow = requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}], "meta": {"next": "tok 2"}})))[0]
    assert follow.url == "https://api.example.com/items?after=tok+2"


def test_an_empty_or_missing_cursor_ends_the_pages(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="cursor_path", api_page_param="after", api_cursor_path="meta.next")
    assert requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}], "meta": {"next": None}}))) == []


def test_the_page_value_can_go_into_a_json_body(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_method="POST", api_post_authorized=True, api_body_type="json", api_body='{"q": "a", "page": 1}',
               api_pagination="page_param", api_page_param="page", api_page_in="body")
    follow = requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}]})))[0]
    assert follow.method == "POST" and follow.url == "https://api.example.com/items"
    assert body_of(follow) == {"q": "a", "page": 2}


def test_a_graphql_cursor_goes_into_the_variables_and_the_query_does_not_change(monkeypatch):
    quiet(monkeypatch)
    query = "query Q($first: Int, $after: String) { items(first: $first, after: $after) { name } }"
    s = spider(api_method="POST", api_post_authorized=True, api_body_type="graphql", api_body=query,
               api_variables='{"first": 2}', api_item_path="data.items", api_pagination="cursor_path",
               api_page_param="after", api_cursor_path="data.page.end", api_page_in="body")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"data": {"items": [{"name": "a"}], "page": {"end": "c1"}}})))[0]
    assert body_of(follow) == {"query": query, "variables": {"first": 2, "after": "c1"}}
    nxt = requests_in(results(s, answer(follow, {"data": {"items": [{"name": "b"}], "page": {"end": "c2"}}})))[0]
    assert body_of(nxt)["variables"] == {"first": 2, "after": "c2"}  # built from the original, not stacked up


def test_the_link_header_is_followed_and_its_login_stays_on_the_site(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="link_header", api_headers={"X-Key": "key-123456"})
    link = '<https://api.example.com/items?page=2>; rel="next", <https://api.example.com/items?page=9>; rel="last"'
    follow = requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}]}, headers={"Link": link})))[0]
    assert follow.url == "https://api.example.com/items?page=2" and follow.headers["X-Key"] == b"key-123456"


def test_a_relative_link_is_resolved_and_no_link_means_the_end(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="link_header")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"results": [{"name": "a"}]}, headers={"Link": '</items?page=2>; rel="next"'})))[0]
    assert follow.url == "https://api.example.com/items?page=2"
    assert requests_in(results(s, answer(follow, {"results": [{"name": "b"}]}, headers={"Link": '</items?page=1>; rel="prev"'}))) == []


def test_the_continue_path_stops_paging_when_it_says_there_is_no_more(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="page_param", api_continue_path="has_more")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"results": [{"name": "a"}], "has_more": True})))[0]
    assert requests_in(results(s, answer(follow, {"results": [{"name": "b"}], "has_more": False}))) == []


def test_words_that_mean_no_also_stop_paging(monkeypatch):
    quiet(monkeypatch)
    for word in ("false", "FALSE", "0", "no", "", 0, None, []):
        s = spider(api_pagination="page_param", api_continue_path="more")
        assert requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}], "more": word}))) == [], word


def test_a_page_identical_to_the_last_one_ends_the_run(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="page_param")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"results": [{"name": "a"}]})))[0]
    again = results(s, answer(follow, {"results": [{"name": "a"}]}))  # a server that ignores the page number
    assert rows(again) == [] and requests_in(again) == []


def test_a_request_that_was_already_made_is_never_made_again(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="cursor_path", api_page_param="after", api_cursor_path="next")
    first = first_request(s)
    follow = requests_in(results(s, answer(first, {"results": [{"name": "a"}], "next": "c1"})))[0]
    stuck = results(s, answer(follow, {"results": [{"name": "b"}], "next": "c1"}))  # the same cursor again
    assert requests_in(stuck) == []


def test_the_limits_for_pages_and_items_stop_the_paging(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_pagination="page_param", max_pages=1)
    assert requests_in(results(s, answer(first_request(s), {"results": [{"name": "a"}]}))) == []
    s = spider(api_pagination="page_param", max_items=1)
    found = results(s, answer(first_request(s), {"results": [{"name": "a"}, {"name": "b"}]}))
    assert len(rows(found)) == 1 and requests_in(found) == []


# ---------------------------------------------------------------- reading answers

def test_each_row_carries_the_address_and_time_of_the_answer(monkeypatch):
    quiet(monkeypatch)
    s = spider()
    found = rows(results(s, answer(first_request(s), {"results": [{"name": "a"}, {"name": "b"}]})))
    assert [row["name"] for row in found] == ["a", "b"] and found[0]["source_url"] == "https://api.example.com/items"
    assert found[0]["scraped_at"]


def test_json_inside_a_page_can_be_the_source(monkeypatch):
    quiet(monkeypatch)
    page = ('<html><script id="__NEXT_DATA__" type="application/json">{"props": {"items": [{"name": "x"}, {"name": "y"}]}}'
            "</script></html>")
    s = spider(api_source="embedded", api_item_path="props.items")
    found = rows(results(s, answer(first_request(s), page.encode())))
    assert [row["name"] for row in found] == ["x", "y"]


def test_an_answer_that_is_not_json_says_so(monkeypatch):
    quiet(monkeypatch)
    s = spider()
    assert results(s, answer(first_request(s), b"<!doctype html><html>hi</html>")) == []
    assert "web page, not JSON" in s.outcome.error


# ---------------------------------------------------------------- errors

def test_a_401_names_the_login_to_check(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_auth_type="bearer", api_headers={"Authorization": "Bearer tok-123456"})
    results(s, answer(first_request(s), {"error": "no"}, status=401, headers={"WWW-Authenticate": 'Bearer realm="api"'}))
    status, message = s.outcome.verdict()
    assert status == "blocked" and "bearer token" in message and "HTTP 401" in message
    assert "CAPTCHA" not in message  # it is about the login, not about a bot check


def test_a_403_explains_permissions(monkeypatch):
    quiet(monkeypatch)
    s = spider(api_auth_type="api_key_header", api_auth_name="X-Key", api_headers={"X-Key": "key-123456"})
    results(s, answer(first_request(s), {"error": "no"}, status=403))
    status, message = s.outcome.verdict()
    assert status == "blocked" and "HTTP 403" in message and "permission" in message


def test_a_429_that_got_through_the_waiting_is_a_clear_message_and_not_a_block(monkeypatch):
    quiet(monkeypatch)
    s = spider()
    s.outcome.rate_limited = "The server kept asking ScrapeDesk to slow down."
    results(s, answer(first_request(s), {"error": "slow"}, status=429))
    assert s.outcome.error == "The server kept asking ScrapeDesk to slow down." and not s.outcome.blocked


def test_the_log_line_for_each_request_has_no_secrets(monkeypatch, caplog):
    quiet(monkeypatch)
    import logging

    s = spider(api_params={"api_key": "k-123456"}, api_headers={"Authorization": "Bearer tok-123456"})
    with caplog.at_level(logging.INFO):
        results(s, answer(first_request(s), {"results": [{"name": "a"}]}))
    text = "\n".join(record.getMessage() for record in caplog.records) + caplog.text
    assert "HTTP 200" in text and "k-123456" not in text and "tok-123456" not in text


def test_a_fetch_for_the_test_button_reports_status_time_size_and_useful_headers():
    s = spider()
    s.fetch_only = True
    request = first_request(s)
    request.meta["download_latency"] = 0.25
    response = answer(request, {"results": [{"name": "a"}]},
                      headers={"Retry-After": "3", "X-RateLimit-Remaining": "7", "Set-Cookie": "sid=abc123", "Link": '<https://x>; rel="next"'})
    list(s.parse(response))
    page = s.outcome.page
    assert page["status"] == 200 and page["elapsed_ms"] == 250 and page["size"] == len(response.body)
    assert page["headers"]["x-ratelimit-remaining"] == "7" and page["headers"]["retry-after"] == "3"
    assert "set-cookie" not in page["headers"]  # only headers that explain limits and paging are shown


def test_basic_login_helper_values_are_ordinary_headers_to_the_spider():
    token = base64.b64encode(b"demo:demo-password").decode()
    request = first_request(spider(api_auth_type="basic", api_headers={"Authorization": f"Basic {token}"}))
    assert request.headers["Authorization"] == f"Basic {token}".encode()
