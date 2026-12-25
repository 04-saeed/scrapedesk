"""The rules for what an API-mode scraper may send, and how its "next page" and login are built.

Pure logic (no network): app/engine/apirequest.py, the request fields of app/models.py, and the way a saved login
is hidden (app/redact.py). The requests that really go out are tested in test_api_spider.py and test_api_e2e.py."""

import base64
import json

import pytest

from app import redact
from app.engine import apirequest as request
from app.models import PageSource, ScraperConfig

QUERY = "query Businesses($first: Int) { businesses(first: $first) { totalCount } }"


def refused(**changes):
    """The message the person gets for a request that is not allowed."""
    settings = {"start_url": "https://api.example.com/search", "mode": "api", **changes}
    with pytest.raises(ValueError) as problem:
        PageSource(**settings)
    return str(problem.value)


# ---------------------------------------------------------------- GraphQL is read-only

def test_a_plain_query_is_accepted():
    request.check_graphql(QUERY, '{"first": 3}')


@pytest.mark.parametrize("text, kind", [
    ("mutation { clearBusinesses }", "mutation"),
    ("mutation Wipe { clearBusinesses }", "mutation"),
    ("subscription { updates }", "subscription"),
])
def test_anything_that_could_change_data_is_refused(text, kind):
    with pytest.raises(request.RequestProblem) as problem:
        request.check_graphql(text)
    assert kind in str(problem.value) and "read-only" in str(problem.value)


def test_a_mutation_hiding_next_to_a_query_is_refused_even_when_the_query_is_the_one_to_run():
    document = "query Read { businesses { totalCount } }  mutation Wipe { clearBusinesses }"
    with pytest.raises(request.RequestProblem, match="mutation"):
        request.check_graphql(document, "", "Read")


def test_a_syntax_error_says_where_it_is():
    with pytest.raises(request.RequestProblem, match=r"line 1, column"):
        request.check_graphql("query { businesses( }")


def test_several_queries_need_the_name_of_the_one_to_run():
    document = "query A { a } query B { b }"
    with pytest.raises(request.RequestProblem, match="several queries"):
        request.check_graphql(document)
    with pytest.raises(request.RequestProblem, match="no query named 'C'"):
        request.check_graphql(document, "", "C")
    request.check_graphql(document, "", "B")


@pytest.mark.parametrize("variables", ["[1, 2]", "not json", '"text"'])
def test_variables_must_be_a_json_object(variables):
    with pytest.raises(request.RequestProblem, match="JSON object"):
        request.check_graphql(QUERY, variables)


def test_fragments_alone_are_not_a_query():
    with pytest.raises(request.RequestProblem, match="no query"):
        request.check_graphql("fragment F on Business { name }")


# ---------------------------------------------------------------- what was typed in

def test_a_get_request_cannot_carry_a_body():
    assert "can't have a body" in refused(api_method="GET", api_body_type="json", api_body="{}")


def test_a_post_request_needs_the_persons_confirmation():
    message = refused(api_method="POST", api_body_type="json", api_body='{"q": 1}')
    assert "Tick the box" in message and "never changes" in message


def test_a_post_with_a_confirmation_and_a_valid_body_is_accepted():
    source = PageSource(start_url="https://api.example.com/search", mode="api", api_method="POST",
                        api_post_authorized=True, api_body_type="json", api_body='{"q": 1}')
    assert source.api_method == "POST"


@pytest.mark.parametrize("kind, body, fragment", [
    ("json", "{not json", "not valid JSON"),
    ("json", "", "Enter the request body"),
    ("form", "no equals sign here", "name=value"),
    ("graphql", "", "Enter the GraphQL query"),
    ("graphql", "mutation { clearBusinesses }", "read-only"),
])
def test_a_bad_body_is_refused_when_it_is_typed_in(kind, body, fragment):
    assert fragment in refused(api_method="POST", api_post_authorized=True, api_body_type=kind, api_body=body)


def test_the_body_must_be_chosen_before_it_is_typed():
    assert "Choose what kind of body" in refused(api_method="POST", api_post_authorized=True, api_body="{}")


def test_a_very_long_body_is_refused():
    with pytest.raises(ValueError):
        PageSource(start_url="https://api.example.com/search", mode="api", api_method="POST",
                   api_post_authorized=True, api_body_type="json", api_body='{"q": "' + "x" * 60_000 + '"}')


def test_saved_settings_always_load_even_if_their_request_would_be_refused_today():
    """A saved scraper must open (and be fixable); the request is checked again when it runs."""
    source = PageSource.model_validate({"start_url": "https://api.example.com/x", "mode": "api", "api_method": "POST",
                                        "api_body_type": "graphql", "api_body": "mutation { x }"},
                                       context={"stored": True})
    assert source.api_body_type == "graphql"


@pytest.mark.parametrize("kind, needs", [("bearer", "bearer token"), ("basic", "user name and password"),
                                         ("api_key_header", "name of the header"), ("api_key_query", "name of the parameter")])
def test_a_login_helper_needs_its_value(kind, needs):
    assert needs in refused(api_auth_type=kind, api_auth_name="").lower()


def test_a_login_that_was_filled_in_is_accepted():
    PageSource(start_url="https://api.example.com/x", mode="api", api_auth_type="bearer",
               api_headers={"Authorization": "Bearer abc"})
    PageSource(start_url="https://api.example.com/x", mode="api", api_auth_type="api_key_query",
               api_auth_name="key", api_params={"Key": "abc"})  # names are not case sensitive


def test_the_page_value_can_only_go_in_the_body_of_a_post_with_a_body():
    base = {"name": "t", "start_url": "https://api.example.com/x", "mode": "api",
            "api_fields": [{"name": "a", "path": "a"}], "api_pagination": "page_param", "api_page_in": "body"}
    with pytest.raises(ValueError, match="choose POST"):
        ScraperConfig(**base)
    with pytest.raises(ValueError, match="Only page-number, offset and cursor"):
        ScraperConfig(**{**base, "api_method": "POST", "api_post_authorized": True, "api_body_type": "json",
                         "api_body": "{}", "api_pagination": "link_header"})
    ScraperConfig(**{**base, "api_method": "POST", "api_post_authorized": True, "api_body_type": "json", "api_body": "{}"})


def test_an_embedded_script_selector_is_checked():
    assert "not a valid" in refused(api_source="embedded", api_embedded_selector="div[")


# ---------------------------------------------------------------- building the request

def test_a_json_body_is_sent_as_json():
    body, kind = request.build_body("json", '{ "q":  "plumber",\n "page": 1 }')
    assert kind == "application/json" and json.loads(body) == {"q": "plumber", "page": 1}


def test_a_form_body_is_sent_as_a_web_form():
    body, kind = request.build_body("form", "q=plumber shop&page=1")
    assert kind == "application/x-www-form-urlencoded" and body == b"q=plumber+shop&page=1"


def test_a_graphql_body_holds_the_query_variables_and_operation():
    body, kind = request.build_body("graphql", QUERY, '{"first": 3}', "Businesses")
    assert kind == "application/json"
    assert json.loads(body) == {"query": QUERY, "variables": {"first": 3}, "operationName": "Businesses"}
    assert json.loads(request.build_body("graphql", QUERY)[0]) == {"query": QUERY, "variables": {}}


def test_no_body_means_nothing_is_sent():
    assert request.build_body("none", "") == (None, "")


# ---------------------------------------------------------------- the next page, inside the body

def test_a_json_body_gets_the_page_value_at_a_named_or_nested_place():
    assert json.loads(request.body_with("json", '{"q": "a", "page": 1}', "", "", "page", 2)[0]) == {"q": "a", "page": 2}
    nested = request.body_with("json", '{"q": "a"}', "", "", "paging.cursor", "abc")[0]
    assert json.loads(nested) == {"q": "a", "paging": {"cursor": "abc"}}


def test_a_graphql_page_value_goes_into_the_variables_and_the_query_stays_as_it_is():
    body, variables = request.body_with("graphql", QUERY, '{"first": 3}', "", "after", "Y3Vyc29yOjI=")
    assert body == QUERY and json.loads(variables) == {"first": 3, "after": "Y3Vyc29yOjI="}


def test_a_form_page_value_replaces_the_old_one():
    body, _ = request.body_with("form", "q=a&page=1", "", "", "page", 2)
    assert body == "q=a&page=2"


def test_a_json_body_that_is_not_an_object_cannot_take_a_page_value():
    with pytest.raises(request.RequestProblem, match="must be an object"):
        request.body_with("json", "[1, 2]", "", "", "page", 2)
    with pytest.raises(request.RequestProblem, match="no body"):
        request.body_with("none", "", "", "", "page", 2)


# ---------------------------------------------------------------- the Link header

def test_the_next_link_is_found_in_a_link_header():
    header = ('<https://api.example.com/items?page=2>; rel="next", '
              '<https://api.example.com/items?page=9>; rel="last"')
    assert request.parse_link_header([header]) == {"next": "https://api.example.com/items?page=2",
                                                   "last": "https://api.example.com/items?page=9"}


def test_link_headers_in_several_lines_and_odd_spacing_are_read():
    found = request.parse_link_header(['<https://a.test/1>;rel=next', ' <https://a.test/0> ; title="x" ; rel="prev first"'])
    assert found == {"next": "https://a.test/1", "prev": "https://a.test/0", "first": "https://a.test/0"}


def test_no_link_header_means_no_next_page():
    assert request.parse_link_header([]) == {} and request.parse_link_header(["garbage"]) == {}


# ---------------------------------------------------------------- what the person is told

def test_a_401_tells_which_login_to_check_and_never_repeats_secrets():
    text = request.credentials_message(401, "bearer", 'Bearer realm="api", token="abcdefgh12345678"')
    assert "bearer token" in text and "HTTP 401" in text and "does not try other ways in" in text
    assert "abcdefgh12345678" not in text  # whatever the server echoed is hidden like any other secret


def test_a_401_without_a_login_says_to_choose_one_and_a_403_explains_permissions():
    assert "choose an authentication method" in request.credentials_message(401, "none")
    forbidden = request.credentials_message(403, "api_key_header")
    assert "HTTP 403" in forbidden and "permission" in forbidden


def test_sizes_are_written_for_people():
    assert [request.human_size(n) for n in (12, 2048, 3 * 1024 * 1024)] == ["12 B", "2.0 KB", "3.0 MB"]


# ---------------------------------------------------------------- hiding the parts of a saved login

def test_a_bearer_value_is_hidden_as_a_whole_and_by_its_token():
    assert redact.secret_parts("Bearer tok-1234567") == ["Bearer tok-1234567", "tok-1234567"]
    redact.register(*redact.secret_parts("Bearer tok-1234567"))
    try:
        assert "tok-1234567" not in redact.redact("server said: invalid token tok-1234567")
    finally:
        redact.forget_registered()


def test_a_basic_login_is_hidden_as_text_as_user_and_password_and_as_the_password_alone():
    encoded = base64.b64encode(b"alice:s3cretPass!").decode()
    parts = redact.secret_parts(f"Basic {encoded}")
    assert {"s3cretPass!", "alice:s3cretPass!", encoded} <= set(parts)
    redact.register(*parts)
    try:
        assert "s3cretPass!" not in redact.redact("login failed for alice with s3cretPass!")
    finally:
        redact.forget_registered()


def test_a_plain_value_has_no_other_parts_and_garbage_does_not_break_it():
    assert redact.secret_parts("abcd1234") == ["abcd1234"]
    assert redact.secret_parts("Basic !!!notbase64!!!") == ["Basic !!!notbase64!!!", "!!!notbase64!!!"]
    assert redact.secret_parts("") == []
