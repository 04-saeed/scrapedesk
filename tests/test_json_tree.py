"""Reading JSON: the tree shown in the dashboard, JSON hidden inside web pages, and finding items automatically.

Pure logic in app/engine/api_extract.py."""

import json

import jmespath
import pytest

from app.engine import api_extract as extract

AWKWARD = {"data": {"company-list": [
    {"id": 1, "business-name": "Cedar Labs", "contact": {"phone": "+962 7 9012", "e-mail": "a@x.test"}, "tags": ["it", "amman"],
     "a b": "spaced", "quote\"d": "quoted", "ключ": "unicode"},
    {"id": 2, "business-name": "Petra", "contact": {"phone": "+962 6 5801", "e-mail": "b@x.test"}, "tags": ["data"],
     "a b": "spaced 2", "quote\"d": "quoted 2", "ключ": "unicode 2"},
]}, "meta": {"total": 2}}


def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)


# ---------------------------------------------------------------- paths

@pytest.mark.parametrize("parent, key, expected", [
    ("", "name", "name"), ("data", "items", "data.items"), ("", "first-name", '"first-name"'),
    ("a", "two words", 'a."two words"'), ("", "9lives", '"9lives"'), ("a", 'quo"te', 'a."quo\\"te"'),
])
def test_names_that_are_not_plain_identifiers_are_quoted(parent, key, expected):
    assert extract.key_path(parent, key) == expected


def test_every_path_in_the_tree_finds_the_value_it_belongs_to():
    tree = extract.json_tree(AWKWARD)
    checked = 0
    for node in walk(tree):
        if node["type"] in ("string", "number", "boolean", "null") and node["path"]:
            found = jmespath.search(node["path"], AWKWARD)
            assert (str(found) if found is not None else "") == (node["preview"] if node["type"] != "null" else ""), node["path"]
            checked += 1
    assert checked >= 12  # the awkward names were all reached


def test_the_tree_describes_objects_arrays_and_plain_values():
    tree = extract.json_tree({"list": [{"a": 1}, {"a": 2}], "n": None, "ok": True, "x": 1.5, "t": "hi"})
    kinds = {child["key"]: child["type"] for child in tree["children"]}
    assert kinds == {"list": "array", "n": "null", "ok": "boolean", "x": "number", "t": "string"}
    items = next(child for child in tree["children"] if child["key"] == "list")
    assert items["item_list"] is True and items["count"] == 2
    assert [c["key"] for c in items["children"]] == ["[0]", "[1]"]


def test_only_a_list_of_objects_is_offered_as_the_items():
    tree = extract.json_tree({"names": ["a", "b"], "mixed": [{"a": 1}, 5], "empty": [], "rows": [{"a": 1}]})
    flags = {child["key"]: child["item_list"] for child in tree["children"]}
    assert flags == {"names": False, "mixed": False, "empty": False, "rows": True}


# ---------------------------------------------------------------- the tree stays small

def test_a_long_array_shows_its_first_items_and_says_how_many_there_are():
    tree = extract.json_tree({"rows": [{"n": i} for i in range(50_000)]})
    rows = tree["children"][0]
    assert rows["count"] == 50_000 and len(rows["children"]) == extract.TREE_ARRAY_PEEK


def test_long_text_is_shortened():
    tree = extract.json_tree({"text": "x" * 5000})
    preview = tree["children"][0]["preview"]
    assert len(preview) == extract.TREE_TEXT_LIMIT + 3 and preview.endswith("...")


def test_very_deep_data_is_cut_and_says_so():
    deep: dict = {}
    node = deep
    for _ in range(40):
        node["next"] = {}
        node = node["next"]
    tree = extract.json_tree(deep)
    depth = sum(1 for _ in walk(tree))
    assert depth <= extract.TREE_MAX_DEPTH + 2 and tree["cut"] is True


def test_very_wide_data_stops_at_the_node_limit():
    tree = extract.json_tree({f"k{i}": {"a": 1, "b": 2} for i in range(5000)})
    assert sum(1 for _ in walk(tree)) <= extract.TREE_MAX_NODES + 5 and tree["cut"] is True


def test_a_small_answer_is_not_marked_as_cut():
    assert extract.json_tree({"a": [1, 2]})["cut"] is False


def test_the_tree_survives_being_sent_as_json():
    json.dumps(extract.json_tree(AWKWARD))


# ---------------------------------------------------------------- finding the items by itself

def test_auto_detect_finds_a_list_whose_name_needs_quotes_and_its_fields():
    found = extract.detect_json(AWKWARD)[0]
    assert found["item_path"] == 'data."company-list"' and found["count"] == 2
    paths = {field["name"]: field["path"] for field in found["fields"]}
    assert paths["business_name"] == '"business-name"' and paths["contact_e_mail"] == 'contact."e-mail"'
    assert found["rows"][0]["business_name"] == "Cedar Labs" and found["rows"][1]["contact_phone"] == "+962 6 5801"


# ---------------------------------------------------------------- JSON inside web pages

PAGE = """<html><head>
<script id="__NEXT_DATA__" type="application/json">{"props": {"pageProps": {"items": [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]}}}</script>
<script type="application/ld+json">{"@type": "LocalBusiness", "name": "Not this one"}</script>
<script>window.__STATE__ = {"cart": [1, 2, 3], "theme": "dark"}; console.log("hi");</script>
<script>var tracking = 5; function f() { return {a: 1}; }</script>
</head><body><script type="application/json" id="second">[{"x": 1}]</script></body></html>"""


def test_pages_that_hand_their_data_to_a_script_are_read_without_running_anything():
    blocks = extract.embedded_blocks(PAGE)
    labels = [block["label"] for block in blocks]
    assert len(blocks) == 3 and labels[0].startswith("script#__NEXT_DATA__") and any("second" in label for label in labels)
    assert all("Not this one" not in json.dumps(block["data"]) for block in blocks)  # JSON-LD has its own source


def test_with_several_blocks_the_data_is_a_list_and_with_a_selector_it_is_one_block():
    everything = extract.find_embedded_json(PAGE)
    assert isinstance(everything, list) and len(everything) == 3
    one = extract.find_embedded_json(PAGE, "script#__NEXT_DATA__")
    assert [item["name"] for item in jmespath.search("props.pageProps.items", one)] == ["A", "B"]


def test_a_found_block_can_be_selected_again_with_the_selector_it_was_given():
    for block in extract.embedded_blocks(PAGE):
        assert extract.find_embedded_json(PAGE, block["selector"]) == block["data"]


def test_a_selector_can_be_xpath_and_a_selector_that_matches_nothing_finds_nothing():
    assert extract.find_embedded_json(PAGE, "//script[@id='second']") == [{"x": 1}]
    assert extract.find_embedded_json(PAGE, "script#nope") is None
    assert extract.find_embedded_json("<html><body>no scripts</body></html>") is None


def test_a_script_with_broken_json_is_skipped_not_an_error():
    broken = '<script type="application/json">{"a": </script><script type="application/json">{"b": 1}</script>'
    assert extract.find_embedded_json(broken) == {"b": 1}


def test_load_data_explains_each_failure_in_plain_words():
    with pytest.raises(extract.NoJson, match="returned a web page, not JSON"):
        extract.load_data("<!doctype html><html></html>")
    with pytest.raises(extract.NoJson, match="wasn't valid JSON"):
        extract.load_data("{broken")
    with pytest.raises(extract.NoJson, match="No JSON was found inside this page at 'script#x'"):
        extract.load_data("<html></html>", "embedded", "script#x")
    assert extract.load_data('{"a": 1}') == {"a": 1}
    assert extract.load_data(PAGE, "json_ld") == [{"@type": "LocalBusiness", "name": "Not this one"}]
