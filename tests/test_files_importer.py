"""Running a file scraper (app/files/importer.py): which columns are kept, what filters remove, how duplicates and the row
limit are handled, and what is said when a file breaks half way."""

import tracemalloc

import pytest
from netsupport import Site, reply

from app import db
from app.demo import datafiles as practice
from app.files import importer, prepare, store
from app.files.errors import FileProblem
from app.files.limits import Limits
from app.models import ScraperConfig

CSV = (b"id,city,value,note\n1,Amman,10,a\n2,Irbid,20,b\n3,Zarqa,30,c\n4,Amman,40,d\n5,Aqaba,50,e\n")


@pytest.fixture
def database():
    db.init()
    scraper = db.create_scraper({"name": "t", "mode": "file"}, None)
    run = db.create_run(scraper, {"name": "t"}, "manual")
    assert db.mark_running(run)  # rows are saved only while a run is running, as in the app
    return run


def upload(content: bytes, name: str = "data.csv") -> str:
    sender = store.Upload(name, 10 ** 10)
    sender.write(content)
    return sender.finish()["id"]


def settings_for(file_id: str, **choices) -> ScraperConfig:
    return ScraperConfig(name="t", mode="file", file_id=file_id, **choices)


def run(run_id, content: bytes, name="data.csv", limits=None, options=None, **choices):
    file_id = upload(content, name)
    settings = settings_for(file_id, **choices)
    options = options or prepare.Options.from_settings(settings)
    return importer.run_import(run_id, settings, options, limits or Limits()), settings


def saved(run_id) -> list[dict]:
    return db.all_items(run_id)


# ---------------------------------------------------------------- the plain case

def test_every_row_is_saved_with_its_source_and_time(database):
    result, _ = run(database, CSV)
    assert (result.read, result.saved, result.filtered, result.duplicates) == (5, 5, 0, 0)
    assert result.error == "" and not result.at_limit and result.opened
    rows = saved(database)
    assert [row["city"] for row in rows] == ["Amman", "Irbid", "Zarqa", "Amman", "Aqaba"]
    assert {row["source_url"] for row in rows} == {"upload:data.csv"}
    assert len({row["scraped_at"] for row in rows}) == 1 and rows[0]["scraped_at"].startswith("20")
    assert list(rows[0]) == ["id", "city", "value", "note", "source_url", "scraped_at"]
    assert db.get_run(database)["items"] == 5 and db.get_run(database)["pages"] == 1


def test_the_summary_says_what_happened(database):
    result, _ = run(database, CSV)
    assert result.summary("data.csv") == "Read 5 rows from data.csv; saved 5."
    result.duplicates, result.filtered, result.at_limit = 2, 3, True
    assert result.summary() == ("Read 5 rows; saved 5. 2 duplicate(s) skipped. 3 removed by your filters. "
                                "Stopped at the row limit.")


def test_values_stay_exactly_as_they_are_in_the_file(database):
    run(database, b"zip,account,price,date\n00037,12345678901234567890,1.50,2026-01-04\n", "x.csv")
    assert saved(database) == [{"zip": "00037", "account": "12345678901234567890", "price": "1.50",
                                "date": "2026-01-04", "source_url": "upload:x.csv",
                                "scraped_at": saved(database)[0]["scraped_at"]}]


# ---------------------------------------------------------------- columns

def test_only_the_chosen_columns_are_kept_under_their_new_names(database):
    result, _ = run(database, CSV, file_columns=[{"source": "city", "name": "City"}, {"source": "value", "name": "Amount"},
                                                 {"source": "id", "name": "id", "include": False}])
    assert result.saved == 5
    assert list(saved(database)[0]) == ["City", "Amount", "source_url", "scraped_at"]
    assert saved(database)[1]["City"] == "Irbid" and saved(database)[1]["Amount"] == "20"


def test_the_order_of_the_chosen_columns_is_the_order_of_the_results(database):
    run(database, CSV, file_columns=[{"source": "value", "name": "value"}, {"source": "id", "name": "id"}])
    assert list(saved(database)[0])[:2] == ["value", "id"]


def test_a_column_the_file_no_longer_has_is_explained_and_nothing_is_saved(database):
    result, _ = run(database, b"id,town\n1,Amman\n", file_columns=[{"source": "city", "name": "City"}])
    assert result.saved == 0 and "no longer has the column(s) 'city'" in result.error and "preview" in result.error
    assert saved(database) == []


# ---------------------------------------------------------------- filters

def test_filters_keep_only_matching_rows_and_say_how_many_were_removed(database):
    result, _ = run(database, CSV, file_filters=[{"column": "city", "op": "equals", "value": "amman"},
                                                 {"column": "value", "op": "gt", "value": "15"}])
    assert (result.read, result.saved, result.filtered) == (5, 1, 4)
    assert [(row["city"], row["value"]) for row in saved(database)] == [("Amman", "40")]


def test_filters_use_the_new_names_of_the_columns(database):
    result, _ = run(database, CSV, file_columns=[{"source": "city", "name": "Town"}, {"source": "value", "name": "Amount"}],
                    file_filters=[{"column": "Town", "op": "starts_with", "value": "A"}])
    assert result.saved == 3 and {row["Town"] for row in saved(database)} == {"Amman", "Aqaba"}


def test_a_filter_that_removes_everything_says_so(database):
    result, _ = run(database, CSV, file_filters=[{"column": "city", "op": "equals", "value": "Paris"}])
    assert result.saved == 0 and result.filtered == 5 and result.error == "The file was read, but your filters removed every row."


def test_a_filter_on_a_column_that_is_not_kept_is_refused_by_the_settings_before_any_run():
    with pytest.raises(Exception):
        settings_for("0123456789abcdef0123456789abcdef", file_columns=[{"source": "city", "name": "City"}],
                     file_filters=[{"column": "value", "op": "gt", "value": "1"}])


# ---------------------------------------------------------------- duplicates

DUPLICATES = b"id,city\n1,Amman\n2,Irbid\n1,Amman\n3,Zarqa\n2,Irbid\n1,AMMAN\n"


def test_exact_duplicates_are_skipped_by_default(database):
    result, _ = run(database, DUPLICATES)
    assert (result.read, result.saved, result.duplicates) == (6, 4, 2)
    assert [row["city"] for row in saved(database)] == ["Amman", "Irbid", "Zarqa", "AMMAN"]


def test_duplicates_can_be_kept(database):
    result, _ = run(database, DUPLICATES, file_dedupe="none")
    assert result.saved == 6 and result.duplicates == 0


def test_duplicates_can_be_judged_by_chosen_columns_only(database):
    result, _ = run(database, DUPLICATES, file_dedupe="key", file_dedupe_keys=["id"])
    assert result.saved == 3 and result.duplicates == 3
    assert [row["id"] for row in saved(database)] == ["1", "2", "3"], "the first of each key is the one kept"


def test_a_file_made_only_of_duplicates_of_earlier_rows_is_not_an_error_but_a_file_of_only_duplicates_is_reported(database):
    result, _ = run(database, b"id\n1\n1\n1\n", file_dedupe="exact")
    assert result.saved == 1 and result.duplicates == 2 and result.error == ""


# ---------------------------------------------------------------- the row limit

def test_the_row_limit_stops_the_import_exactly_and_says_so(database):
    body = "id\n" + "".join(f"{n}\n" for n in range(50))
    result, _ = run(database, body.encode(), file_row_limit=10)
    assert (result.read, result.saved, result.at_limit) == (10, 10, True)
    assert [row["id"] for row in saved(database)] == [str(n) for n in range(10)]
    assert "Stopped at the row limit" in result.summary()


def test_a_file_with_exactly_as_many_rows_as_the_limit_is_not_cut(database):
    body = "id\n" + "".join(f"{n}\n" for n in range(10))
    result, _ = run(database, body.encode(), file_row_limit=10)
    assert (result.saved, result.at_limit) == (10, False)


def test_the_limit_counts_saved_rows_not_rows_read(database):
    body = "id,keep\n" + "".join(f"{n},{'y' if n % 2 == 0 else 'n'}\n" for n in range(40))
    result, _ = run(database, body.encode(), file_row_limit=5, file_filters=[{"column": "keep", "op": "equals", "value": "y"}])
    assert (result.saved, result.at_limit, result.read, result.filtered) == (5, True, 9, 4)
    assert [row["id"] for row in saved(database)] == ["0", "2", "4", "6", "8"]


def test_the_limit_counts_rows_that_were_really_saved_after_duplicates_are_skipped(database):
    body = "id\n" + "".join(f"{n // 2}\n" for n in range(40))  # every value twice
    result, _ = run(database, body.encode(), file_row_limit=6)
    assert result.saved == 6 and result.at_limit and result.duplicates >= 5
    assert [row["id"] for row in saved(database)] == ["0", "1", "2", "3", "4", "5"]


def test_the_settings_of_the_app_cap_the_limit_a_scraper_can_ask_for(database):
    body = "id\n" + "".join(f"{n}\n" for n in range(30))
    result, _ = run(database, body.encode(), limits=Limits(rows=7), file_row_limit=1000)
    assert result.saved == 7 and result.at_limit


def test_rows_are_saved_in_batches_of_a_thousand_and_all_arrive(database):
    body = "id,n\n" + "".join(f"{n},{n % 7}\n" for n in range(2500))
    result, _ = run(database, body.encode(), file_dedupe="none")
    assert result.saved == 2500 and db.count_items(database) == 2500
    assert [row["id"] for row in saved(database)][::500] == ["0", "500", "1000", "1500", "2000"]


# ---------------------------------------------------------------- when the file is not what it was

def test_a_file_that_breaks_half_way_keeps_what_was_read_and_says_what_happened(database):
    body = b'[{"id": 1, "city": "Amman"}, {"id": 2, "city": "Irbid"}, {"id": 3, "city": "Zar'
    result, _ = run(database, body, "cut.json")
    assert result.saved == 2 and "can't be read" in result.error and result.opened
    assert [row["city"] for row in saved(database)] == ["Amman", "Irbid"]


def test_a_broken_xml_file_keeps_the_records_before_the_damage(database):
    body = (b"<items><item><id>1</id><name>a</name></item><item><id>2</id><name>b</name></item>"
            b"<item><id>3</id><name>c</name></item><item><id>4</id><na")
    result, _ = run(database, body, "cut.xml")
    assert result.saved >= 2 and result.error and "well-formed" in result.error
    assert [row["id"] for row in saved(database)][:2] == ["1", "2"]


def test_a_big_file_that_breaks_late_keeps_everything_before_the_damage(database):
    records = ", ".join(f'{{"id": {n}, "city": "City {n}"}}' for n in range(3000))
    result, _ = run(database, f"[{records}, {{\"id\": 3000, \"cit".encode(), "cut.json")
    assert result.saved == 3000 and "can't be read" in result.error
    assert saved(database)[-1]["id"] == "2999"


def test_an_empty_table_is_reported_as_empty(database):
    result, _ = run(database, b"id,city\n", "header-only.csv")
    assert result.saved == 0 and result.error == "The file has no data rows."


def test_a_file_that_cannot_be_read_is_a_message_not_an_exception(database):
    result, _ = run(database, b"\x89PNG\r\n\x1a\n" + b"0" * 64, "x.png")
    assert result.saved == 0 and not result.opened and "picture" in result.error
    assert saved(database) == []


def test_a_missing_upload_is_a_message(database):
    options = prepare.Options(file_id="0123456789abcdef0123456789abcdef")
    result = importer.run_import(database, settings_for("0123456789abcdef0123456789abcdef"), options)
    assert result.error == "The uploaded file is no longer there. Upload it again." and result.saved == 0


def test_the_work_folder_is_cleaned_up_after_every_import(database, tmp_path):
    from app import config

    run(database, CSV)
    run(database, b"\x89PNG\r\n\x1a\n" + b"0" * 64, "x.png")
    run(database, b'[{"a": 1}, {"a":', "cut.json")
    leftovers = [path for path in config.TEMP_DIR.rglob("*")] if config.TEMP_DIR.exists() else []
    assert leftovers == []


def test_the_file_is_let_go_even_when_the_choices_do_not_fit_it(database, monkeypatch):
    """A file that is open cannot be deleted on Windows: it must be closed when the import stops before reading a row."""
    closed = []
    real = prepare.open_file

    def spy(options, work, limits=None):
        opened, got = real(options, work, limits)
        original = opened.table.close
        opened.table.close = lambda: (closed.append("closed"), original() if original else None)
        return opened, got

    monkeypatch.setattr(prepare, "open_file", spy)
    result, _ = run(database, CSV, file_columns=[{"source": "no_such_column", "name": "x"}])
    assert "no longer has the column(s) 'no_such_column'" in result.error and result.saved == 0
    assert closed == ["closed"]


def test_a_saved_scraper_that_keeps_no_column_is_refused_by_the_importer_too(database):
    """The dashboard and the settings check refuse this, but a scraper saved some other way must not save empty rows."""
    from app.models import FileColumn

    file_id = upload(CSV)
    settings = settings_for(file_id)
    settings.file_columns = [FileColumn(source="city", name="city", include=False)]  # assignment skips the settings check
    result = importer.run_import(database, settings, prepare.Options.from_settings(settings), Limits())
    assert result.error == "No columns are chosen. Tick at least one column to keep." and result.saved == 0
    assert saved(database) == []


def test_the_file_is_not_changed_or_removed_by_an_import(database):
    file_id = upload(CSV)
    path = store.path_for(file_id)
    before = path.read_bytes()
    settings = settings_for(file_id)
    importer.run_import(database, settings, prepare.Options.from_settings(settings))
    assert path.read_bytes() == before and db.get_file(file_id)


# ---------------------------------------------------------------- the practice files, imported for real

@pytest.mark.parametrize("content, name, zip_column", [
    (practice.csv_bytes(), "permits.csv", "zip"), (practice.tsv_bytes(), "permits.tsv", "zip"),
    (practice.xlsx_bytes(), "permits.xlsx", "zip"), (practice.json_bytes(), "permits.json", "address.zip"),
    (practice.jsonl_bytes(), "permits.jsonl", "address.zip"),
], ids=["csv", "tsv", "xlsx", "json", "jsonl"])
def test_every_format_gives_the_same_forty_permits(database, content, name, zip_column):
    result, _ = run(database, content, name)
    assert (result.read, result.saved, result.error) == (40, 40, "")
    rows = saved(database)
    assert rows[0]["permit_id"] == "P-0001" and rows[-1]["permit_id"] == "P-0040"
    assert rows[0]["owner"] == "أحمد علي" and rows[0][zip_column] == "00037"


def test_the_pdf_report_gives_all_of_its_hundred_rows_without_the_repeated_headers(database):
    result, _ = run(database, practice.pdf_bytes(), "permits.pdf")
    assert (result.saved, result.error) == (100, "")
    assert [row["Permit"] for row in saved(database)][:3] == ["P-0001", "P-0002", "P-0003"]
    assert any("repeated header" in note for note in result.notes)


def test_an_import_whose_run_was_recovered_stops_reading_and_changes_nothing(database, monkeypatch):
    # The app started again while this worker was still reading: the run is "interrupted" now. The worker must not add
    # rows to it, must not mistake its own stop for the end of the file, and must not raise.
    rows = "".join(f"{n},City {n}\n" for n in range(2500))
    real = db.add_items
    calls = []

    def add_then_recover(*arguments, **keywords):
        calls.append(arguments[1])
        added = real(*arguments, **keywords)
        if len(calls) == 1:
            db.recover_interrupted()  # the next batch finds the run already decided
        return added

    monkeypatch.setattr(db, "add_items", add_then_recover)
    result, _ = run(database, ("id,city\n" + rows).encode())
    assert result.stopped and result.error == ""
    assert len(calls) == 2 and result.saved == importer.BATCH
    record = db.get_run(database)
    assert record["status"] == "interrupted" and record["items"] == importer.BATCH == db.count_items(database)


def test_a_zip_and_a_gzip_import_what_is_inside(database):
    assert run(database, practice.zip_bytes(), "permits.zip")[0].saved == 40
    other = db.create_run(db.create_scraper({"name": "u", "mode": "file"}, None), {"name": "u"}, "manual")
    assert db.mark_running(other)
    assert run(other, practice.gzip_bytes(), "permits.csv.gz")[0].saved == 40


def test_the_formula_looking_cells_are_noted_but_kept_as_text(database):
    result, _ = run(database, practice.csv_bytes(), "permits.csv")
    assert any("formula" in note for note in result.notes)
    assert any(row["note"] == "=SUM(A1:A9)" for row in saved(database))


# ---------------------------------------------------------------- files from the web

def test_a_file_from_a_web_address_is_imported_and_the_address_is_the_source(database, allow):
    site = Site({"/permits.csv": lambda h: reply(h, 200, CSV, "text/csv")})
    allow(site)
    settings = ScraperConfig(name="t", mode="file", start_url=site.url + "/permits.csv", obey_robots=False)
    result = importer.run_import(database, settings, prepare.Options.from_settings(settings))
    assert result.saved == 5 and {row["source_url"] for row in saved(database)} == {site.url + "/permits.csv"}


def test_a_web_address_that_fails_is_a_message(database, allow):
    site = Site({"/permits.csv": lambda h: reply(h, 500, b"oops", "text/plain")})
    allow(site)
    settings = ScraperConfig(name="t", mode="file", start_url=site.url + "/permits.csv", obey_robots=False)
    result = importer.run_import(database, settings, prepare.Options.from_settings(settings))
    assert result.saved == 0 and "500" in result.error


# ---------------------------------------------------------------- big files

def test_a_large_file_is_imported_in_a_small_amount_of_memory(database):
    """200,000 rows of 10 columns (about 20 MB) must not need that much memory: rows are read and saved in batches."""
    header = "id,a,b,c,d,e,f,g,h,note\n"
    body = "".join(f"{n},alpha{n},beta{n % 97},gamma,delta,{n * 3},zeta,eta,theta,{'x' * 40}\n" for n in range(200_000))
    file_id = upload((header + body).encode(), "big.csv")
    settings = settings_for(file_id, file_dedupe="none", file_row_limit=1_000_000)
    options = prepare.Options.from_settings(settings)
    tracemalloc.start()
    result = importer.run_import(database, settings, options, Limits(rows=1_000_000))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert result.saved == 200_000 and result.error == ""
    assert db.count_items(database) == 200_000
    assert peak < 30 * 1024 * 1024, f"peak memory was {peak / 1024 / 1024:.0f} MB"


# ---------------------------------------------------------------- the plan

def test_a_plan_is_made_from_the_columns_the_file_has_and_the_choices_made():
    settings = settings_for("0123456789abcdef0123456789abcdef", file_columns=[{"source": "b", "name": "B"},
                                                                              {"source": "a", "name": "A"}],
                            file_filters=[{"column": "A", "op": "equals", "value": "1"}], file_row_limit=50)
    plan = importer.make_plan(["a", "b", "c"], settings, "upload:x.csv", Limits(rows=10))
    assert plan.pairs == [(1, "B"), (0, "A")] and plan.limit == 10 and plan.label == "upload:x.csv"
    assert plan.matches({"A": "1", "B": "x"}) and not plan.matches({"A": "2", "B": "x"})
    with pytest.raises(FileProblem):
        importer.make_plan(["a", "c"], settings, "x", Limits())
    everything = importer.make_plan(["a", "b"], settings_for("0123456789abcdef0123456789abcdef"), "x", Limits())
    assert everything.pairs == [(0, "a"), (1, "b")] and everything.dedupe == "exact"
