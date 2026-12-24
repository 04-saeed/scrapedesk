"""Filtering and sorting results: the Python rules and the SQL rules must give the same answers (app/itemquery.py),
and the database functions that use them must work on odd column names and big runs."""

import json
import random

import pytest

from app import db, itemquery
from app.itemquery import BadCondition, Condition

VALUES = ["", " ", "Amman", "amman ", "  AMMAN", "Irbid", "Zarqa", "10", "9", "1,000", "$25.50", "45%", "-3", "0",
          "abc", "ABC", "a%c", "a_c", "Straße", "STRASSE", "İstanbul", "né", "NÉ", "x\ny", "tab\there", "١٢٣", "12abc",
          "1e5", ".5", "عمان", "=1+1", "'quote'", 'say "hi"']
COLUMNS = ["City", "Amount", "Note", 'He said "no"', "back\\slash", "dot.name", "unicodé", "new\nline", "[0]", "$"]


@pytest.fixture
def database(tmp_path):
    db.init()
    scraper = db.create_scraper({"name": "t", "mode": "file"}, None)
    run = db.create_run(scraper, {"name": "t"}, "manual")
    assert db.mark_running(run)  # rows are saved only while a run is running, as in the app
    return run


def random_rows(rng, count=120):
    rows = []
    for _ in range(count):
        row = {name: rng.choice(VALUES) for name in COLUMNS if rng.random() < 0.9}  # some cells are missing
        rows.append(row)
    return rows


def sql_ids(run_id, conditions):
    total, found = db.get_items(run_id, conditions=conditions, limit=500)
    assert total == len(found)
    return [json.dumps(row, sort_keys=True) for row in found]


@pytest.mark.parametrize("seed", range(6))
def test_sql_and_python_agree_on_every_test_and_every_odd_column_name(database, seed):
    rng = random.Random(seed)
    rows = random_rows(rng)
    db.add_items(database, rows, dedupe="none")
    for column in COLUMNS:
        for op in itemquery.OPS:
            for value in (rng.choice(VALUES), "amman", "1,000", "", "a", "25"):
                needs_value = op in itemquery.NEEDS_VALUE
                if needs_value and not value.strip():
                    continue
                if op in itemquery.NEEDS_NUMBER and itemquery.number(value) is None:
                    continue
                condition = Condition(column, op, value)
                expected = [json.dumps(row, sort_keys=True) for row in rows
                            if itemquery.holds(condition, row.get(column, ""))]
                assert sql_ids(database, [condition]) == expected, (column, op, value)


def test_several_conditions_must_all_hold(database):
    rows = [{"City": "Amman", "Amount": "10"}, {"City": "Amman", "Amount": "90"}, {"City": "Irbid", "Amount": "90"}]
    db.add_items(database, rows, dedupe="none")
    conditions = [Condition("City", "equals", "amman"), Condition("Amount", "gt", "50")]
    assert sql_ids(database, conditions) == [json.dumps(rows[1], sort_keys=True)]
    assert [r for r in rows if itemquery.matcher(conditions)(r)] == [rows[1]]


def test_text_is_compared_without_capitals_or_outer_spaces():
    assert itemquery.holds(Condition("a", "equals", "  AMMAN"), "amman ")
    assert itemquery.holds(Condition("a", "contains", "STRASSE"), "Straße 5")
    assert not itemquery.holds(Condition("a", "equals", "amman"), "ammann")
    assert itemquery.holds(Condition("a", "empty"), "   ")
    assert itemquery.holds(Condition("a", "not_empty"), "x")


def test_numbers_are_read_the_way_a_spreadsheet_shows_them():
    assert itemquery.holds(Condition("a", "gt", "999"), "1,000")
    assert itemquery.holds(Condition("a", "lt", "30"), "$25.50")
    assert itemquery.holds(Condition("a", "ge", "45"), "45%")
    assert itemquery.holds(Condition("a", "le", "-3"), "-3")
    assert not itemquery.holds(Condition("a", "gt", "0"), "abc")  # not a number: never greater, never smaller
    assert not itemquery.holds(Condition("a", "lt", "0"), "abc")
    assert not itemquery.holds(Condition("a", "gt", "0"), "")


@pytest.mark.parametrize("raw, message", [
    ("nope", "must be a list"), ([1], "needs a column"), ([{"op": "contains", "value": "x"}], "Choose the column"),
    ([{"column": "a", "op": "like", "value": "x"}], "isn't a filter test"),
    ([{"column": "a", "op": "contains", "value": "  "}], "Enter a value"),
    ([{"column": "a", "op": "gt", "value": "abc"}], "isn't a number"),
    ([{"column": "a", "op": "contains", "value": "x" * 501}], "500 characters"),
    ([{"column": "a", "op": "empty"}] * 11, "at most 10"),
])
def test_bad_filters_are_explained(raw, message):
    with pytest.raises(BadCondition) as caught:
        itemquery.parse(raw)
    assert message in str(caught.value)


def test_parse_accepts_good_filters_and_checks_the_column_names():
    found = itemquery.parse([{"column": "City", "op": "contains", "value": "am"}, {"column": "City", "op": "empty"}],
                            ["City", "Amount"])
    assert found == [Condition("City", "contains", "am"), Condition("City", "empty", "")]
    with pytest.raises(BadCondition) as caught:
        itemquery.parse([{"column": "Nope", "op": "empty"}], ["City"])
    assert "no column called 'Nope'" in str(caught.value)
    assert itemquery.parse(None) == [] and itemquery.parse([]) == []


# ---------------------------------------------------------------- sorting

def test_text_sorting_ignores_case_and_keeps_ties_in_saved_order(database):
    rows = [{"n": "b", "i": "1"}, {"n": "A", "i": "2"}, {"n": "a", "i": "3"}, {"n": "C", "i": "4"}, {"n": "B", "i": "5"}]
    db.add_items(database, rows, dedupe="none")
    _, up = db.get_items(database, sort="n")
    assert [r["i"] for r in up] == ["2", "3", "1", "5", "4"]
    _, down = db.get_items(database, sort="n", direction="desc")
    assert [r["i"] for r in down] == ["4", "1", "5", "2", "3"]


def test_number_sorting_puts_what_is_not_a_number_last_in_both_directions(database):
    values = ["10", "9", "1,000", "$25.50", "abc", "", "-3", "45%", "0"]
    db.add_items(database, [{"v": value} for value in values], dedupe="none")
    _, up = db.get_items(database, sort="v", numeric=True)
    assert [r["v"] for r in up] == ["-3", "0", "9", "10", "$25.50", "45%", "1,000", "abc", ""] or \
        [r["v"] for r in up] == ["-3", "0", "9", "10", "$25.50", "45%", "1,000", "", "abc"]
    assert {up[-1]["v"], up[-2]["v"]} == {"abc", ""}
    _, down = db.get_items(database, sort="v", direction="desc", numeric=True)
    assert [r["v"] for r in down][:7] == ["1,000", "45%", "$25.50", "10", "9", "0", "-3"]
    assert {down[-1]["v"], down[-2]["v"]} == {"abc", ""}


def test_text_sort_of_numbers_is_not_numeric(database):
    db.add_items(database, [{"v": "10"}, {"v": "9"}, {"v": "100"}], dedupe="none")
    assert [r["v"] for r in db.get_items(database, sort="v")[1]] == ["10", "100", "9"]
    assert [r["v"] for r in db.get_items(database, sort="v", numeric=True)[1]] == ["9", "10", "100"]


@pytest.mark.parametrize("column", COLUMNS)
def test_sorting_works_on_any_column_name(database, column):
    db.add_items(database, [{column: "b"}, {column: "a"}, {column: "c"}], dedupe="none")
    assert [r[column] for r in db.get_items(database, sort=column)[1]] == ["a", "b", "c"]
    assert [r[column] for r in db.get_items(database, sort=column, direction="desc")[1]] == ["c", "b", "a"]


def test_a_sort_column_can_not_be_used_to_inject_sql(database):
    db.add_items(database, [{"a": "1"}, {"a": "2"}], dedupe="none")
    evil = 'a") ; DROP TABLE items; --'
    total, rows = db.get_items(database, sort=evil)
    assert total == 2 and db.count_items(database) == 2
    total, rows = db.get_items(database, conditions=[Condition(evil, "contains", "x")])
    assert total == 0 and db.count_items(database) == 2


def test_search_and_filters_and_paging_work_together(database):
    db.add_items(database, [{"City": "Amman", "n": str(n)} for n in range(30)] + [{"City": "Irbid", "n": "99"}],
                 dedupe="none")
    total, page = db.get_items(database, search="amm", conditions=[Condition("n", "ge", "10")], sort="n", numeric=True,
                               offset=5, limit=5)
    assert total == 20 and [r["n"] for r in page] == ["15", "16", "17", "18", "19"]


def test_streaming_gives_the_same_rows_as_paging(database):
    rows = [{"v": str(n % 7), "i": str(n)} for n in range(250)]
    db.add_items(database, rows, dedupe="none")
    streamed = list(db.iter_items(database, sort="v", numeric=True, chunk=17))
    paged = db.get_items(database, sort="v", numeric=True, limit=500)[1]
    assert streamed == paged and len(streamed) == 250


# ---------------------------------------------------------------- saving rows in batches

def test_exact_duplicates_are_dropped_and_counted(database):
    rows = [{"a": "1", "source_url": "x", "scraped_at": "t1"}, {"a": "1", "source_url": "y", "scraped_at": "t2"},
            {"a": "2", "source_url": "x", "scraped_at": "t1"}]
    assert db.add_items(database, rows) == 2
    assert db.get_run(database)["items"] == 2 and db.count_items(database) == 2


def test_key_duplicates_keep_the_first_row(database):
    rows = [{"id": "1", "v": "first"}, {"id": "1", "v": "second"}, {"id": "2", "v": "third"}]
    assert db.add_items(database, rows, dedupe="key", key_fields=("id",)) == 2
    assert [r["v"] for r in db.all_items(database)] == ["first", "third"]


def test_no_duplicate_removal_keeps_every_row_even_across_batches(database):
    rows = [{"a": "1"}] * 3
    assert db.add_items(database, rows, dedupe="none", first_ordinal=0) == 3
    assert db.add_items(database, rows, dedupe="none", first_ordinal=3) == 3
    assert db.count_items(database) == 6 and db.get_run(database)["items"] == 6


def test_duplicates_are_found_across_batches(database):
    db.add_items(database, [{"a": "1"}, {"a": "2"}])
    assert db.add_items(database, [{"a": "2"}, {"a": "3"}]) == 1


def test_a_run_that_is_no_longer_running_takes_no_more_rows(database):
    # What the app does when it starts again: runs that were running become "interrupted", and a worker of the earlier
    # session that is still writing must not add to them (or change what became of them).
    assert db.add_items(database, [{"a": "1"}]) == 1
    db.recover_interrupted()
    assert db.get_run(database)["status"] == "interrupted"
    with pytest.raises(db.RunNotRunning):
        db.add_items(database, [{"a": "2"}, {"a": "3"}])
    assert db.count_items(database) == 1 and db.get_run(database)["items"] == 1


def test_the_old_one_row_save_still_works_beside_the_batch_save(database):
    assert db.add_item(database, {"a": "1"}) is True
    assert db.add_item(database, {"a": "1"}) is False
    assert db.add_items(database, [{"a": "1"}, {"a": "2"}]) == 1


def test_first_item_and_counts(database):
    assert db.first_item(database) is None and db.count_items(database) == 0
    db.add_items(database, [{"a": "1"}, {"a": "2"}], dedupe="none")
    assert db.first_item(database) == {"a": "1"}


# ---------------------------------------------------------------- uploaded files in the database

def test_uploaded_file_records(database):
    record = db.add_file("a" * 32, "permits.csv", 123, "f" * 64)
    assert record["name"] == "permits.csv" and db.get_file("a" * 32)["size"] == 123
    assert [f["id"] for f in db.list_files()] == ["a" * 32]
    scraper = db.create_scraper({"name": "Permits", "mode": "file", "file_id": "a" * 32}, None)
    assert db.scrapers_using_file("a" * 32) == [{"id": scraper, "name": "Permits"}]
    assert db.scrapers_using_file("b" * 32) == []
    db.delete_file_row("a" * 32)
    assert db.get_file("a" * 32) is None
