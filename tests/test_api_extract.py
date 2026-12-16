"""Fast, pure-function tests for JSON/API field extraction (JMESPath-based)."""

import pytest

from app.engine.api_extract import (
    _JsonRule, check_json_path, detect_json, extract_items, extract_rows, find_json_ld,
)

DATA = {
    "meta": {"total": 2},
    "results": [
        {"id": 1, "title": "Alpha", "price": {"amount": 10, "currency": "USD"}, "tags": ["a", "b"]},
        {"id": 2, "title": "Beta", "price": {"amount": 20, "currency": "USD"}, "tags": ["c"]},
    ],
}


def rules(*specs):
    return [_JsonRule(n, p) for n, p in specs]


def test_extracts_top_level_and_nested_fields():
    rows = extract_rows(DATA, "results", rules(("title", "title"), ("currency", "price.currency")))
    assert rows == [{"title": "Alpha", "currency": "USD"}, {"title": "Beta", "currency": "USD"}]


def test_extracts_nested_arrays_as_json_text():
    rows = extract_rows(DATA, "results", rules(("tags", "tags")))
    assert rows[0]["tags"] == '["a", "b"]'


def test_extract_items_wraps_a_single_object_as_one_item():
    assert extract_items({"a": 1}, "") == [{"a": 1}]
    assert extract_items(DATA, "results") == DATA["results"]
    assert extract_items(DATA, "missing.path") == []


def test_empty_rows_are_skipped():
    data = {"items": [{"a": "", "b": ""}, {"a": "x", "b": ""}]}
    rows = extract_rows(data, "items", rules(("a", "a"), ("b", "b")))
    assert rows == [{"a": "x", "b": ""}]


def test_bad_json_path_is_rejected():
    with pytest.raises(ValueError):
        check_json_path("not[[a path")
    check_json_path("")  # empty is fine - means "the whole item"
    check_json_path("results[*].title")


def test_finds_json_ld_blocks():
    html = ('<html><head>'
            '<script type="application/ld+json">{"@type": "Product", "name": "Widget"}</script>'
            '<script type="application/ld+json">[{"@type": "Offer", "price": 5}]</script>'
            '</head><body></body></html>')
    blocks = find_json_ld(html)
    assert {"@type": "Product", "name": "Widget"} in blocks
    assert {"@type": "Offer", "price": 5} in blocks
    assert find_json_ld("<p>no json-ld here</p>") == []


def test_detect_json_finds_the_results_list_and_sensible_fields():
    suggestions = detect_json(DATA)
    assert suggestions[0]["item_path"] == "results"
    assert suggestions[0]["count"] == 2
    names = {f["name"] for f in suggestions[0]["fields"]}
    assert {"id", "title", "price_amount", "price_currency"} <= names


def test_detect_json_ignores_lists_too_short_to_be_a_real_listing():
    assert detect_json({"results": [{"a": 1}]}) == []  # only one item - not MIN_ITEMS
