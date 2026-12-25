"""Finding, unwrapping and reading a data file for the preview (app/files/prepare.py): what a person is shown after
choosing a file, and what each of their choices changes."""

import gzip
import io
import json
import zipfile

import pytest
from filesupport import make_zero_bomb, xlsx_bytes
from netsupport import Site, redirect, reply

from app import db
from app.demo import datafiles as practice
from app.files import prepare, store
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE, Limits


@pytest.fixture
def database():
    db.init()


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def put(content: bytes, name: str = "data.bin") -> str:
    sender = store.Upload(name, 10 ** 10)
    sender.write(content)
    return sender.finish()["id"]


def look(work, content: bytes, name: str = "data.bin", limits: Limits | None = None, **options) -> dict:
    answer = prepare.inspect(prepare.Options(file_id=put(content, name), **options), work, limits or Limits())
    return answer


def columns(answer) -> list[str]:
    return [column["name"] for column in answer["columns"]]


def zipped(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


CSV = b"id,city,value\n1,Amman,10\n2,Irbid,20\n3,Zarqa,30\n"


# ---------------------------------------------------------------- what the person is shown

def test_a_csv_is_described_with_its_columns_rows_and_layout(database, work):
    answer = look(work, CSV, "permits.csv")
    assert answer["ok"] and answer["kind"] == "csv" and answer["chain"] == []
    assert columns(answer) == ["id", "city", "value"]
    assert answer["rows"] == [["1", "Amman", "10"], ["2", "Irbid", "20"], ["3", "Zarqa", "30"]]
    assert answer["source"]["name"] == "permits.csv" and answer["source"]["kind"] == "upload"
    assert answer["source"]["size"] == len(CSV) and answer["source"]["url"] == ""
    assert answer["layout"]["delimiter"] == "," and answer["layout"]["header"] is True and answer["layout"]["skip_rows"] == 0


def test_at_most_three_different_examples_are_shown_and_long_ones_are_cut(database, work):
    long = "x" * 200
    answer = look(work, ("city,note\n" + "Amman,a\nAmman,b\nIrbid,c\nZarqa,d\nAqaba,e\nSalt," + long + "\n").encode(), "e.csv")
    by_name = {column["name"]: column for column in answer["columns"]}
    assert by_name["city"]["examples"] == ["Amman", "Irbid", "Zarqa"]  # repeats once, the first three different ones
    assert by_name["note"]["examples"] == ["a", "b", "c"]
    assert all(len(example) <= 80 for column in answer["columns"] for example in column["examples"])
    only_long = look(work, ("note\n" + long + "\n").encode(), "long.csv")
    assert only_long["columns"][0]["examples"] == ["x" * 80]


def test_cells_that_a_spreadsheet_would_run_are_pointed_out_and_explained(database, work):
    # numbers with a sign (+1, -5) are numbers, not formulas; text that starts with a sign or = or @ is pointed out
    answer = look(work, b"id,note\n1,=SUM(A1:A9)\n2,+1\n3,-5\n4,@now\n5,fine\n6,-1 refund\n", "formulas.csv")
    note = [text for text in answer["notes"] if "treat as a formula" in text]
    assert note == ["3 cell(s) start with = + - or @, which spreadsheets treat as a formula. They are kept as plain text: "
                    "a CSV export marks them with a leading ' and an Excel export stores them as text, so no "
                    "spreadsheet runs them."]
    assert not [text for text in look(work, CSV, "plain.csv")["notes"] if "formula" in text]


def test_every_column_comes_with_its_kind_and_examples(database, work):
    answer = look(work, CSV, "permits.csv")
    by_name = {column["name"]: column for column in answer["columns"]}
    assert by_name["id"]["kind"] == "number" and by_name["value"]["kind"] == "number" and by_name["city"]["kind"] == "text"
    assert by_name["city"]["examples"][:2] == ["Amman", "Irbid"]


def test_only_a_preview_of_the_rows_is_returned(database, work):
    body = "id,n\n" + "".join(f"{n},{n * 2}\n" for n in range(500))
    answer = look(work, body.encode(), "big.csv")
    assert len(answer["rows"]) == Limits().preview_rows == 50 and answer["rows"][-1] == ["49", "98"]
    assert answer["estimated_rows"] == 500


def test_codes_that_hide_the_real_cell_value_are_not_invented(database, work):
    """Leading zeros, long digits and dates stay exactly as the file has them: values are text, never converted."""
    answer = look(work, b"zip,account,date\n00037,12345678901234567890,2026-01-04\n", "x.csv")
    assert answer["rows"] == [["00037", "12345678901234567890", "2026-01-04"]]


# ---------------------------------------------------------------- the practice files, one by one

@pytest.mark.parametrize("content, name, owner, encoding, delimiter", [
    (practice.csv_bytes(), "permits.csv", "أحمد علي", "utf-8-sig", ","),
    (practice.tsv_bytes(), "permits.tsv", "أحمد علي", "utf-8", "\t"),
    (practice.latin1_bytes(), "permits-latin1.csv", "Zoë Ångström", "cp1252", ";"),
    (practice.arabic_bytes(), "permits-arabic.csv", "سارة محمد", "cp1256", ","),
])
def test_text_files_in_the_encodings_people_really_have_are_read_correctly(database, work, content, name, owner, encoding,
                                                                          delimiter):
    answer = look(work, content, name)
    assert answer["ok"], answer["error"]
    assert columns(answer) == practice.COLUMNS
    assert answer["layout"]["encoding"] == encoding and answer["layout"]["delimiter"] == delimiter
    assert answer["rows"][0][4] == owner and len(answer["rows"]) == 40
    assert answer["rows"][0][3] == "00037", "a zip code keeps its leading zeros"


def test_a_workbook_offers_its_sheets_and_skips_the_title_lines_above_the_table(database, work):
    answer = look(work, practice.xlsx_bytes(), "permits.xlsx")
    assert answer["ok"] and answer["kind"] == "xlsx" and answer["sheet"] == "Permits"
    assert [(s["name"], s["state"]) for s in answer["sheets"]] == [("Permits", "visible"), ("Notes", "visible"),
                                                                    ("Hidden", "hidden")]
    assert columns(answer) == practice.COLUMNS and answer["rows"][0][0] == "P-0001"
    assert answer["layout"]["skip_rows"] == 2, "the two title lines are skipped"


def test_another_sheet_can_be_chosen_and_a_wrong_name_is_explained(database, work):
    answer = look(work, practice.xlsx_bytes(), "permits.xlsx", sheet="Notes")
    assert answer["sheet"] == "Notes" and columns(answer) == ["topic", "text"]
    assert answer["rows"] == [["source", "made-up practice data"]]
    wrong = look(work, practice.xlsx_bytes(), "permits.xlsx", sheet="Nope")
    assert not wrong["ok"] and wrong["error"]["code"] == "option"
    assert "Permits, Notes, Hidden" in wrong["error"]["message"]


def test_json_with_nested_values_becomes_flat_columns(database, work):
    answer = look(work, practice.json_bytes(), "permits.json")
    assert answer["kind"] == "json" and answer["layout"]["item_path"] == "results"
    assert columns(answer) == ["permit_id", "address.street", "address.city", "address.zip", "owner", "value", "issued",
                               "status", "tags", "approved"]
    first = dict(zip(columns(answer), answer["rows"][0]))
    assert first["tags"] == "inspected; closed" and first["approved"] == "true" and first["value"] == "137.5"


def test_json_lines_and_json_documents_give_the_same_table(database, work):
    document = look(work, practice.json_bytes(), "a.json")
    lines = look(work, practice.jsonl_bytes(), "a.jsonl")
    assert lines["kind"] == "jsonl" and columns(lines) == columns(document) and lines["rows"] == document["rows"]


def test_a_json_path_chosen_by_the_person_is_used_and_a_wrong_one_is_explained(database, work):
    content = json.dumps({"a": {"items": [{"x": 1}, {"x": 2}]}, "b": {"items": [{"y": 9}]}}).encode()
    answer = look(work, content, "x.json", item_path="a.items")
    assert columns(answer) == ["x"] and answer["rows"] == [["1"], ["2"]]
    wrong = look(work, content, "x.json", item_path="nothing.here")
    assert not wrong["ok"] and wrong["error"]["code"] == "option"
    assert "'nothing.here'" in wrong["error"]["message"] and "a.items" in wrong["error"]["message"]
    single = look(work, b'{"just": "one object", "n": 5}', "y.json")
    assert single["ok"] and columns(single) == ["just", "n"] and single["rows"] == [["one object", "5"]]
    nothing = look(work, b'{"items": []}', "z.json")
    assert not nothing["ok"] and nothing["error"]["code"] == "missing" and "'items'" in nothing["error"]["message"]
    assert "is empty" in nothing["error"]["message"]


def test_xml_records_are_found_and_their_attributes_become_columns(database, work):
    answer = look(work, practice.xml_bytes(), "permits.xml")
    assert answer["kind"] == "xml" and answer["layout"]["record_path"] == "permits/permit"
    assert columns(answer) == ["@id", "address.street", "address.city", "zip", "owner", "value", "value@currency", "status"]
    assert answer["rows"][0][:2] == ["P-0001", "1 Main Street, Unit 1"] and answer["rows"][0][6] == "JOD"


def test_a_pdf_table_is_read_across_pages_without_its_repeated_headers(database, work):
    answer = look(work, practice.pdf_bytes(), "permits.pdf")
    assert answer["ok"] and answer["kind"] == "pdf" and columns(answer) == ["Permit", "Address", "City", "Value", "Status"]
    assert answer["layout"]["mode"] == "tables" and answer["layout"]["pages"] == 3
    assert answer["rows"][0] == ["P-0001", "1 Main Street, Unit 1", "Irbid", "137.50", "Closed"]
    assert any("repeated header" in note for note in answer["notes"])
    assert answer["ocr"]["available"] in (True, False) and "languages" in answer["ocr"]


def test_pdf_pages_and_modes_can_be_chosen(database, work):
    second = look(work, practice.pdf_bytes(), "permits.pdf", pages="2")
    assert second["rows"][0][0] == "P-0039" and second["layout"]["selected_pages"] == 1
    lines = look(work, practice.pdf_bytes(), "permits.pdf", pdf_mode="text")
    assert columns(lines) == ["page", "line", "text"] and lines["rows"][0] == ["1", "1", "City permits report"]


def test_a_scanned_pdf_says_that_it_needs_ocr_instead_of_pretending_to_have_no_data(database, work):
    answer = look(work, practice.scan_pdf_bytes(), "scan.pdf")
    assert not answer["ok"] and answer["error"]["code"] == "ocr" and answer["needs_ocr"] is True
    assert "Tesseract" in answer["error"]["message"]
    assert "available" in answer["ocr"]


# ---------------------------------------------------------------- what each choice changes

def test_the_first_row_can_be_declared_data_or_names(database, work):
    no_header = look(work, b"a,b\n1,2\n3,4\n", "x.csv", header="no")
    assert columns(no_header) == ["column_1", "column_2"] and no_header["rows"][0] == ["a", "b"]
    header = look(work, b"1,2\n3,4\n", "x.csv", header="yes")
    assert columns(header) == ["1", "2"] and header["rows"] == [["3", "4"]]


def test_lines_above_the_table_can_be_skipped(database, work):
    answer = look(work, b"Report for 2026\nprinted today\na,b\n1,2\n", "x.csv", skip_rows=2)
    assert columns(answer) == ["a", "b"] and answer["rows"] == [["1", "2"]] and answer["layout"]["skip_rows"] == 2


def test_the_separator_and_the_encoding_can_be_chosen(database, work):
    assert look(work, b"a|b\n1|2\n", "x.csv", delimiter="|")["rows"] == [["1", "2"]]
    assert look(work, b"a b\n1 2\n", "x.csv", delimiter=" ")["rows"] == [["1", "2"]]
    answer = look(work, "a,b\n1,é\n".encode("cp1252"), "x.csv", encoding="windows-1252")
    assert answer["rows"] == [["1", "é"]] and "your choice" in answer["layout"]["encoding_label"]


# ---------------------------------------------------------------- compressed files

def test_the_inner_name_of_a_gzip_file_is_used_to_tell_what_it_holds(database, work):
    """A CSV whose first letters are "MZ" looks like a Windows program to a byte check; its .csv name says it is not.
    Inside a .csv.gz the name that counts is the inner one."""
    answer = look(work, gzip.compress(b"MZ_code,city\nA1,Amman\nB2,Irbid\n"), "codes.csv.gz")
    assert answer["ok"] and answer["kind"] == "csv" and columns(answer) == ["MZ_code", "city"], answer
    assert look(work, b"MZ_code,city\nA1,Amman\n", "codes.csv")["kind"] == "csv"
    program = look(work, gzip.compress(b"MZ\x90\x00" + bytes(100)), "setup.exe.gz")
    assert not program["ok"] and "Only ZIP archives can be opened" in program["error"]["message"]


def test_a_gzip_file_is_unpacked_and_the_preview_says_so(database, work):
    answer = look(work, gzip.compress(CSV), "permits.csv.gz")
    assert answer["ok"] and answer["chain"] == ["gzip"] and columns(answer) == ["id", "city", "value"]


def test_a_zip_with_one_data_file_uses_it_without_asking(database, work):
    answer = look(work, zipped({"permits.csv": CSV}), "permits.zip")
    assert answer["ok"] and answer["chain"] == ["zip:permits.csv"] and answer["member"] == "permits.csv"
    assert answer["rows"][0] == ["1", "Amman", "10"]


def test_a_zip_with_several_data_files_asks_which_one_and_lists_them(database, work):
    answer = look(work, practice.multi_zip_bytes(), "multi.zip")
    assert not answer["ok"] and answer["needs_member"] is True and answer["error"]["code"] == "option"
    names = [member["name"] for member in answer["members"]]
    assert names == ["permits-2025.csv", "permits-2026.csv", "__MACOSX/._permits-2026.csv", "notes.txt"]
    noise = {member["name"]: member["noise"] for member in answer["members"]}
    assert noise["__MACOSX/._permits-2026.csv"] is True and noise["permits-2026.csv"] is False


def test_the_chosen_member_of_a_zip_is_read(database, work):
    answer = look(work, practice.multi_zip_bytes(), "multi.zip", member="permits-2025.csv")
    assert answer["ok"] and answer["member"] == "permits-2025.csv" and len(answer["rows"]) == 10
    assert [m["selected"] for m in answer["members"]] == [True, False, False, False]
    wrong = look(work, practice.multi_zip_bytes(), "multi.zip", member="../../etc/passwd")
    assert not wrong["ok"] and wrong["error"]["code"] == "option"


def test_the_computers_own_junk_in_a_zip_is_not_mistaken_for_data(database, work):
    content = zipped({"__MACOSX/._data.csv": b"\x00\x05\x16\x07", "data.csv": CSV, "Thumbs.db": b"x", ".DS_Store": b"x",
                      "~$data.xlsx": b"x", "sub/._other.csv": b"x"})
    answer = look(work, content, "x.zip")
    assert answer["ok"] and answer["member"] == "data.csv"


def test_a_workbook_inside_a_zip_is_read_even_though_it_is_unpacked_under_another_name(database, work):
    book = xlsx_bytes({"Sheet1": [["id", "city"], [1, "Amman"], [2, "Irbid"]]})
    answer = look(work, zipped({"report.xlsx": book}), "report.zip")
    assert answer["ok"], answer["error"]
    assert answer["kind"] == "xlsx" and answer["rows"] == [["1", "Amman"], ["2", "Irbid"]]


def test_layers_inside_layers_are_followed_up_to_two_and_no_further(database, work):
    inner = zipped({"data.csv": CSV})
    assert look(work, gzip.compress(inner), "a.zip.gz")["chain"] == ["gzip", "zip:data.csv"]
    assert look(work, zipped({"inner.zip": inner}), "b.zip")["chain"] == ["zip:inner.zip", "zip:data.csv"]
    assert look(work, gzip.compress(gzip.compress(CSV)), "c.gz.gz")["chain"] == ["gzip", "gzip"]
    too_deep = look(work, gzip.compress(zipped({"inner.zip": inner})), "d.zip.gz")
    assert not too_deep["ok"] and too_deep["error"]["code"] == "unsafe" and "layers" in too_deep["error"]["message"]


def test_a_member_choice_applies_to_the_outer_zip_only(database, work):
    inner = zipped({"a.csv": CSV, "b.csv": CSV})
    answer = look(work, zipped({"inner.zip": inner}), "x.zip", member="inner.zip")
    assert not answer["ok"] and answer["needs_member"] is True
    assert [member["name"] for member in answer["members"]] == ["a.csv", "b.csv"]


def test_zips_that_hold_nothing_usable_say_so(database, work):
    empty = look(work, b"PK\x05\x06" + b"\x00" * 18, "empty.zip")
    assert not empty["ok"] and "no files" in empty["error"]["message"] and empty["error"]["code"] == "missing"
    pictures = look(work, zipped({"a.png": b"\x89PNG\r\n\x1a\n0000", "b.jpg": b"\xff\xd8\xff\xe0 0000"}), "pics.zip")
    assert not pictures["ok"] and pictures["error"]["code"] == "unsupported" and not pictures.get("needs_member")
    assert "a.png" in pictures["error"]["message"] and "b.jpg" in pictures["error"]["message"]
    only_junk = look(work, zipped({"__MACOSX/._a.csv": b"x", ".DS_Store": b"x"}), "junk.zip")
    assert not only_junk["ok"] and only_junk["error"]["code"] == "unsupported"


def test_a_file_with_no_ending_is_tried_when_it_is_the_only_candidate(database, work):
    answer = look(work, zipped({"export": CSV, "photo.png": b"\x89PNG\r\n\x1a\n0000"}), "x.zip")
    assert answer["ok"] and answer["member"] == "export" and columns(answer) == ["id", "city", "value"]


def test_a_zip_bomb_is_refused_before_anything_large_is_written(database, work, tmp_path):
    bomb = make_zero_bomb(tmp_path / "bomb.zip", "zeros.csv", 40 * MEGABYTE)
    answer = look(work, bomb.read_bytes(), "bomb.zip", limits=Limits(unpacked_bytes=10 * MEGABYTE))
    assert not answer["ok"] and answer["error"]["code"] in ("too_large", "unsafe")
    assert sum(path.stat().st_size for path in work.rglob("*") if path.is_file()) < 10 * MEGABYTE


def test_a_gzip_bomb_is_stopped_at_the_limit(database, work):
    bomb = gzip.compress(bytes(40 * MEGABYTE), 9)
    answer = look(work, bomb, "bomb.csv.gz", limits=Limits(unpacked_bytes=8 * MEGABYTE))
    assert not answer["ok"] and answer["error"]["code"] == "too_large"
    assert sum(path.stat().st_size for path in work.rglob("*") if path.is_file()) <= 9 * MEGABYTE


# ---------------------------------------------------------------- things that are not data

def test_a_web_page_is_not_a_data_file_and_its_download_links_are_offered(database, work):
    page = (b"<!doctype html><html><body><a href='https://data.city.test/files/permits.csv'>Permits (CSV)</a>"
            b"<a href='https://data.city.test/get?id=7'>Download the latest export</a></body></html>")
    answer = look(work, page, "page.html")
    assert not answer["ok"] and answer["error"]["code"] == "page" and answer["page"] is True
    assert [link["label"] for link in answer["links"]] == ["Permits (CSV)", "Download the latest export"]
    assert "Choose one of the files it offers" in answer["error"]["message"]


def test_the_links_of_a_saved_web_page_cannot_be_followed_because_the_page_has_no_address(database, work):
    page = b"<!doctype html><html><body><a href='/files/permits.csv'>Permits (CSV)</a></body></html>"
    answer = look(work, page, "page.html")
    assert not answer["ok"] and answer["links"] == [] and "find the download link" in answer["error"]["message"]


@pytest.mark.parametrize("content, name, code", [
    (b"\x89PNG\r\n\x1a\n" + b"0" * 100, "x.png", "unsupported"),
    (b"MZ\x90\x00" + b"0" * 100, "x.exe", "unsupported"),
    (b"\n\n  \n", "blank.csv", "missing"),
])
def test_files_that_are_not_tables_are_explained(database, work, content, name, code):
    answer = look(work, content, name)
    assert not answer["ok"] and answer["error"]["code"] == code and answer["error"]["message"]


def test_a_file_that_is_no_longer_there_is_explained(database, work):
    file_id = put(CSV, "x.csv")
    store.path_for(file_id).unlink()
    answer = prepare.inspect(prepare.Options(file_id=file_id), work, Limits())
    assert not answer["ok"] and answer["error"]["code"] == "missing"
    assert not prepare.inspect(prepare.Options(), work, Limits())["ok"]
    assert prepare.inspect(prepare.Options(file_id="../../x"), work, Limits())["error"]["code"] == "missing"


def test_a_damaged_workbook_is_explained_in_plain_words(database, work):
    answer = look(work, b"PK\x03\x04" + b"garbage" * 50, "broken.xlsx")
    assert not answer["ok"] and answer["error"]["message"] and "Traceback" not in answer["error"]["message"]


# ---------------------------------------------------------------- files from the web

def test_a_file_from_a_web_address_is_read_and_described_with_that_address(database, work, allow):
    site = Site({"/permits.csv": lambda h: reply(h, 200, CSV, "text/csv"),
                 "/go": redirect("/permits.csv")})
    allow(site)
    answer = prepare.inspect(prepare.Options(url=site.url + "/go", obey_robots=False), work, Limits())
    assert answer["ok"] and answer["rows"][0] == ["1", "Amman", "10"]
    assert answer["source"]["kind"] == "url" and answer["source"]["url"] == site.url + "/permits.csv"  # after the redirect


def test_a_remote_file_is_downloaded_once_while_the_person_adjusts_the_settings(database, work, allow):
    site = Site({"/permits.csv": lambda h: reply(h, 200, CSV, "text/csv")})
    allow(site)
    token = "0123456789abcdef0123456789abcdef"
    for number in range(3):
        answer = prepare.inspect(prepare.Options(url=site.url + "/permits.csv", obey_robots=False, cache_token=token,
                                                 header="yes" if number else "auto"), work, Limits())
        assert answer["ok"]
    assert site.paths().count("/permits.csv") == 1


def test_a_page_at_a_web_address_offers_its_files(database, work, allow):
    portal = (b"<!doctype html><html><body><a href='/permits.csv'>Permits</a></body></html>")
    site = Site({"/portal": lambda h: reply(h, 200, portal, "text/html; charset=utf-8")})
    allow(site)
    answer = prepare.inspect(prepare.Options(url=site.url + "/portal", obey_robots=False), work, Limits())
    assert not answer["ok"] and answer["error"]["code"] == "page"
    assert answer["links"][0]["url"] == site.url + "/permits.csv"


def test_a_login_helper_is_used_for_the_download_but_never_appears_in_the_answer(database, work, allow):
    secret = "SECRET-KEY-98765"
    site = Site({"/permits.csv": lambda h: reply(h, 200, CSV, "text/csv")})
    allow(site)
    options = prepare.Options(url=site.url + "/permits.csv", obey_robots=False, headers={"X-Demo-Key": secret},
                              params={"api_key": secret})
    answer = prepare.inspect(options, work, Limits())
    assert answer["ok"] and secret in json.dumps(site.requests[-1]["headers"]) + site.requests[-1]["path"]
    assert secret not in json.dumps(answer, default=str)
    assert secret not in json.dumps(options.without_secrets())


def test_every_problem_on_the_way_is_an_answer_not_a_crash(database, work, allow):
    site = Site({"/missing.csv": lambda h: reply(h, 404, b"no", "text/plain")})
    allow(site)
    answer = prepare.inspect(prepare.Options(url=site.url + "/missing.csv", obey_robots=False), work, Limits())
    assert not answer["ok"] and answer["error"]["code"] == "network"
    blocked = prepare.inspect(prepare.Options(url="http://169.254.169.254/latest/meta-data/"), work, Limits())
    assert not blocked["ok"] and blocked["error"]["code"] == "unsafe"


# ---------------------------------------------------------------- the pieces

def test_the_settings_of_a_scraper_become_reading_options():
    from app.models import ScraperConfig

    settings = ScraperConfig(name="x", mode="file", start_url="https://data.test/a.csv", file_sheet="Data",
                             file_delimiter=";", file_skip_rows=3, api_headers={"X-K": "v"}, obey_robots=False)
    options = prepare.Options.from_settings(settings, "token")
    assert (options.url, options.sheet, options.delimiter, options.skip_rows, options.cache_token) == (
        "https://data.test/a.csv", "Data", ";", 3, "token")
    assert options.headers == {"X-K": "v"} and options.obey_robots is False
    assert "headers" not in options.without_secrets() and "params" not in options.without_secrets()


def test_choosing_a_member_covers_each_case():
    from app.files import safezip

    def member(name, kind="csv", problem=""):
        return safezip.Member(index=0, name=name, size=10, packed=10, kind=kind, problem=problem)

    assert prepare.choose_member([member("a.csv")], "").name == "a.csv"
    assert prepare.choose_member([member("a.csv"), member("b.csv")], "b.csv").name == "b.csv"
    assert prepare.choose_member([member("a.csv"), member("__MACOSX/._a.csv")], "").name == "a.csv"
    assert prepare.choose_member([member("data", kind="unknown")], "").name == "data"
    with pytest.raises(prepare.NeedsMember):
        prepare.choose_member([member("a.csv"), member("b.xlsx", "xlsx")], "")
    with pytest.raises(FileProblem):
        prepare.choose_member([member("a.csv")], "c.csv")
    with pytest.raises(FileProblem) as caught:
        prepare.choose_member([member("a.png", "image", problem="a picture")], "")
    assert "no data file ScrapeDesk can read" in caught.value.message and caught.value.code == "unsafe"
    with pytest.raises(FileProblem) as caught:
        prepare.choose_member([member("a.png", "image"), member("b.png", "image")], "")
    assert caught.value.code == "unsupported"
    with pytest.raises(prepare.NeedsMember):
        prepare.choose_member([member("data1", "unknown"), member("data2", "unknown")], "")


def test_a_file_that_breaks_after_some_good_rows_still_shows_them_with_a_warning(database, work):
    body = b'[{"id": 1, "city": "Amman"}, {"id": 2, "city": "Irbid"}, {"id": 3, "city": "Zar'
    answer = look(work, body, "cut.json")
    assert answer["ok"] and answer["rows"] == [["1", "Amman"], ["2", "Irbid"]]
    assert answer["warning"].startswith("The file stops being readable after row 2:")
    assert look(work, CSV, "fine.csv")["warning"] == ""
    nothing = look(work, b'[{"id": 1, "city": "Am', "cut-early.json")
    assert not nothing["ok"] and nothing["error"]["code"] in ("damaged", "missing")
