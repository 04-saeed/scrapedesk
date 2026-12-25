"""JSON and JSON Lines files become rows (app/files/jsonfile.py)."""

import io
import json
import random

import pytest

from app.files import jsonfile
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE, Limits


def table(tmp_path, content, name="a.json", kind="json", item_path="", limits=None, encoding=""):
    path = tmp_path / name
    path.write_bytes(content if isinstance(content, bytes) else (content if isinstance(content, str) else json.dumps(content)).encode("utf-8"))
    layout = jsonfile.analyze(path, kind, item_path, encoding, limits)
    opened = jsonfile.open_table(path, layout, limits)
    return opened, list(opened.rows())


PERMITS = [{"id": 1, "address": {"street": "12 Main St", "city": "Amman"}, "tags": ["new", "urgent"], "value": 1500.5,
            "open": True, "note": None},
           {"id": 2, "address": {"street": "5 Elm St", "city": "Irbid"}, "tags": [], "value": 20, "open": False,
            "note": "ok"}]


def test_a_list_of_records_becomes_rows(tmp_path):
    opened, rows = table(tmp_path, PERMITS)
    assert opened.info["shape"] == "array"
    assert opened.columns == ["id", "address.street", "address.city", "tags", "value", "open", "note"]
    assert rows[0] == ["1", "12 Main St", "Amman", "new; urgent", "1500.5", "true", ""]
    assert rows[1] == ["2", "5 Elm St", "Irbid", "", "20", "false", "ok"]


def test_the_list_is_found_inside_a_larger_document(tmp_path):
    document = {"meta": {"total": 2}, "results": PERMITS, "links": {"self": "x"}}
    opened, rows = table(tmp_path, document)
    assert opened.info["shape"] == "document" and opened.info["item_path"] == "results"
    assert opened.info["candidates"][0] == {"path": "results", "count": 2} and len(rows) == 2


def test_the_person_can_say_where_the_list_is(tmp_path):
    document = {"data": {"permits": PERMITS, "other": [{"x": 1}, {"x": 2}, {"x": 3}]}}
    opened, rows = table(tmp_path, document, item_path="data.other")
    assert opened.columns == ["x"] and len(rows) == 3
    with pytest.raises(FileProblem):
        table(tmp_path, document, item_path="data.nothing")  # nothing there: said plainly


def test_a_bad_item_path_is_refused(tmp_path):
    with pytest.raises(ValueError):
        table(tmp_path, {"a": [1]}, item_path="data[")


def test_a_single_record_is_a_one_row_table(tmp_path):
    opened, rows = table(tmp_path, {"id": 7, "name": "solo"})
    assert opened.columns == ["id", "name"] and rows == [["7", "solo"]]


def test_a_list_of_lists_has_numbered_columns(tmp_path):
    opened, rows = table(tmp_path, [[1, "a"], [2, "b"], [3, "c"]])
    assert opened.columns == ["column_1", "column_2"] and rows[2] == ["3", "c"]


def test_a_list_of_plain_values_is_one_column(tmp_path):
    opened, rows = table(tmp_path, ["a", "b", "c"])
    assert opened.columns == ["value"] and [r[0] for r in rows] == ["a", "b", "c"]


def test_geojson_features_become_rows_with_their_properties(tmp_path):
    collection = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"parcel": "A1", "owner": "Ali"}, "geometry": {"type": "Point", "coordinates": [35.9, 31.9]}},
        {"type": "Feature", "properties": {"parcel": "B2", "owner": "Sara"}, "geometry": None}]}
    opened, rows = table(tmp_path, collection)
    assert opened.columns == ["parcel", "owner", "geometry_type", "geometry"]
    assert rows[0][:3] == ["A1", "Ali", "Point"] and json.loads(rows[0][3])["coordinates"] == [35.9, 31.9]
    assert rows[1] == ["B2", "Sara", "", ""]


def test_json_lines_are_read_line_by_line(tmp_path):
    lines = "\n".join(json.dumps(record) for record in PERMITS) + "\n\nnot json at all\n" + json.dumps({"id": 3}) + "\n"
    opened, rows = table(tmp_path, lines, name="a.jsonl", kind="jsonl")
    assert opened.info["shape"] == "lines" and [r[0] for r in rows] == ["1", "2", "3"]
    assert opened.counts["bad_lines"] == 1


def test_keys_that_first_appear_after_the_sample_are_counted_not_lost_silently(tmp_path):
    records = [{"a": n} for n in range(jsonfile.SAMPLE_RECORDS)] + [{"a": 1, "late": "x"}]
    opened, rows = table(tmp_path, records)
    assert opened.columns == ["a"] and len(rows) == jsonfile.SAMPLE_RECORDS + 1 and opened.counts["unseen_columns"] == 1


def test_reserved_and_repeated_names_are_made_safe(tmp_path):
    opened, rows = table(tmp_path, [{"source_url": "x", "n": 1}, {"source_url": "y", "n": 2}])
    assert opened.columns == ["source_url_value", "n"] and rows[1] == ["y", "2"]


def test_objects_nested_deeper_than_the_limit_stay_as_json_text(tmp_path):
    deep = {"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}
    opened, rows = table(tmp_path, [deep, deep])
    assert opened.columns == ["a.b.c.d.e"] and json.loads(rows[0][0]) == {"f": 1}


def test_invalid_json_is_reported_with_a_position(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, '{"a": [1, 2,, 3]}')
    assert caught.value.code == "damaged" and "valid JSON" in caught.value.message


def test_a_list_that_never_closes_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        opened, rows = table(tmp_path, '[{"a": 1}, {"a": 2}, {"a": 3')
    assert caught.value.code == "damaged"


def test_a_syntax_error_in_the_middle_of_a_big_list_is_reported(tmp_path):
    body = "[" + ",".join('{"a": %d}' % n for n in range(50)) + ',{"a": oops},{"a": 9}]'
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, body)
    assert "character" in caught.value.message


def test_a_document_that_is_too_big_to_read_whole_is_refused_with_advice(tmp_path):
    big = {"meta": "x" * (3 * MEGABYTE), "items": [{"a": 1}, {"a": 2}]}
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, big, limits=Limits(json_bytes=MEGABYTE))
    assert caught.value.code == "too_large" and "MAX_JSON_MB" in caught.value.message


def test_a_big_list_of_records_is_not_limited_by_the_document_limit(tmp_path):
    records = [{"id": n, "text": "y" * 100} for n in range(30_000)]  # about 4 MB
    opened, rows = table(tmp_path, records, limits=Limits(json_bytes=MEGABYTE))
    assert len(rows) == 30_000 and opened.info["shape"] == "array"


def test_nesting_that_would_overflow_the_parser_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, "[" * 100_000 + "]" * 100_000)
    assert caught.value.code == "damaged"


def test_a_byte_order_mark_and_utf16_are_fine(tmp_path):
    opened, rows = table(tmp_path, b"\xef\xbb\xbf" + json.dumps(PERMITS, ensure_ascii=False).encode())
    assert len(rows) == 2
    opened, rows = table(tmp_path, json.dumps([{"city": "عمان"}, {"city": "إربد"}], ensure_ascii=False).encode("utf-16"),
                         name="u16.json")
    assert [r[0] for r in rows] == ["عمان", "إربد"]


def test_a_very_long_value_is_cut(tmp_path):
    opened, rows = table(tmp_path, [{"a": "x" * 500}, {"a": "y"}], limits=Limits(cell_chars=40))
    assert len(rows[0][0]) == 40 and opened.counts["cut_cells"] == 1


def test_no_records_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, [])
    assert caught.value.code == "missing"


# ---------------------------------------------------------------- the piece-by-piece reader

def random_json(rng, depth=0):
    kind = rng.choice(["int", "float", "str", "bool", "null", "obj", "list"] if depth < 3 else ["int", "str", "float"])
    if kind == "int":
        return rng.choice([0, -1, 7, 123456789, rng.randint(-10**12, 10**12)])
    if kind == "float":
        return rng.choice([0.5, -2.25, 1e22, 3.14159, 12345.678])
    if kind == "str":
        return rng.choice(["", "plain", "with \"quotes\" and \\ slashes", "unicode \u0639\u0645\u0627\u0646 \u2603", "line\nbreak",
                           "emoji \U0001F600", "x" * rng.randint(0, 40)])
    if kind == "bool":
        return rng.random() < 0.5
    if kind == "null":
        return None
    if kind == "obj":
        return {f"k{n}": random_json(rng, depth + 1) for n in range(rng.randint(0, 4))}
    return [random_json(rng, depth + 1) for _ in range(rng.randint(0, 4))]


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("piece", [1, 2, 5, 17, 100, 4096])
def test_reading_a_list_in_small_pieces_gives_the_same_items_as_reading_it_whole(seed, piece):
    rng = random.Random(seed)
    items = [random_json(rng) for _ in range(30)]
    for style in (dict(), dict(indent=2), dict(separators=(",", ":")), dict(ensure_ascii=False)):
        text = json.dumps(items, **style)
        assert list(jsonfile.stream_array(io.StringIO(text), read_size=piece)) == items


def test_numbers_that_end_exactly_at_the_end_of_a_piece_are_not_cut():
    text = "[12345, 678, 9.5e3, -0.25, 31]"
    for piece in range(1, len(text)):
        assert list(jsonfile.stream_array(io.StringIO(text), read_size=piece)) == [12345, 678, 9500.0, -0.25, 31]


def test_an_empty_list_has_no_items():
    assert list(jsonfile.stream_array(io.StringIO("  [ ]  "))) == []


def test_a_document_whose_list_of_records_is_empty_has_no_records_rather_than_one(tmp_path):
    path = tmp_path / "answer.json"
    path.write_text('{"items": [], "total": 0}')
    with pytest.raises(FileProblem) as caught:
        jsonfile.analyze(path)
    assert caught.value.code == "missing" and "'items'" in caught.value.message
    path.write_text('{"data": {"results": []}}')
    with pytest.raises(FileProblem) as caught:
        jsonfile.analyze(path)
    assert "'data.results'" in caught.value.message
    path.write_text('{"count": 0, "next": null, "Results": []}')
    with pytest.raises(FileProblem):
        jsonfile.analyze(path)


def test_one_object_with_an_empty_list_among_its_fields_is_still_one_record(tmp_path):
    path = tmp_path / "one.json"
    path.write_text('{"name": "one object", "tags": [], "notes": []}')
    layout = jsonfile.analyze(path)
    rows = list(jsonfile.open_table(path, layout).rows())
    assert rows == [["one object", "", ""]]
    path.write_text('{"items": [], "total": 0}')
    layout = jsonfile.analyze(path, item_path="total")  # the person's own choice is respected
    assert layout.chosen
