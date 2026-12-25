"""Excel workbooks: sheets, values, and the tricks a workbook can play (app/files/xlsxfile.py)."""

import datetime
import io
import re
import time
import zipfile

import pytest
from filesupport import make_zero_bomb, make_zip, shared_strings_xlsx, xlsx_bytes

from app.files import xlsxfile
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE, Limits


def book(tmp_path, sheets, name="book.xlsx", hidden=()):
    path = tmp_path / name
    path.write_bytes(xlsx_bytes(sheets, hidden))
    return path


def read(path, **options):
    opened = xlsxfile.open_table(path, **options)
    return opened, list(opened.rows())


def edit_part(path, part, change):
    """Rewrite one XML part of the workbook."""
    source = zipfile.ZipFile(path)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            data = source.read(info.filename)
            target.writestr(info.filename, change(data.decode("utf-8")).encode("utf-8") if info.filename == part else data)
    path.write_bytes(out.getvalue())
    return path


def test_sheets_are_listed_with_the_hidden_ones_marked(tmp_path):
    path = book(tmp_path, {"Permits": [["id", "city"], [1, "Amman"], [2, "Irbid"]], "Secret": [["x"], [1]],
                           "Contractors": [["name"], ["Ali"]]}, hidden=("Secret",))
    sheets = xlsxfile.list_sheets(path)
    assert [(s.name, s.hidden) for s in sheets] == [("Permits", False), ("Secret", True), ("Contractors", False)]
    assert sheets[0].rows_hint == 3 and sheets[0].columns_hint == 2
    assert xlsxfile.default_sheet(sheets) == "Permits"


def test_the_first_sheet_is_read_unless_another_is_chosen(tmp_path):
    path = book(tmp_path, {"A": [["id", "city"], [1, "Amman"], [2, "Irbid"]], "B": [["name"], ["Ali"], ["Sara"]]})
    first, rows = read(path)
    assert first.columns == ["id", "city"] and rows == [["1", "Amman"], ["2", "Irbid"]]
    second, rows = read(path, sheet="B")
    assert second.columns == ["name"] and rows == [["Ali"], ["Sara"]]


def test_a_sheet_that_does_not_exist_names_the_ones_that_do(tmp_path):
    path = book(tmp_path, {"A": [["x"], [1]], "B": [["y"], [2]]})
    with pytest.raises(FileProblem) as caught:
        xlsxfile.open_table(path, sheet="Nope")
    assert caught.value.code == "option" and "A, B" in caught.value.message


def test_values_come_out_as_text_the_way_excel_shows_them(tmp_path):
    path = book(tmp_path, {"V": [["when", "stamp", "qty", "price", "ok", "zip", "note"],
                                 [datetime.date(2024, 3, 5), datetime.datetime(2024, 3, 5, 14, 30, 7), 3, 2.5, True,
                                  "00501", "text"],
                                 [datetime.datetime(2024, 12, 31), None, 4.0, 1e-7, False, "01234", None]]})
    _, rows = read(path)
    assert rows[0] == ["2024-03-05", "2024-03-05 14:30:07", "3", "2.5", "true", "00501", "text"]
    assert rows[1] == ["2024-12-31", "", "4", "1e-07", "false", "01234", ""]


def test_a_formula_is_never_evaluated(tmp_path):
    path = book(tmp_path, {"F": [["a", "b"], [1, "=1+1"], [2, "=A3*10"]]})
    path = edit_part(path, "xl/worksheets/sheet1.xml", lambda xml: re.sub(r"(<f>[^<]*</f>)<v\s*/>|(<f>[^<]*</f>)", r"\1\2<v>77</v>", xml))
    _, rows = read(path)
    assert rows == [["1", "77"], ["2", "77"]]  # the value saved with the file, whatever the formula says


def test_a_formula_with_no_saved_value_is_empty_not_run(tmp_path):
    path = book(tmp_path, {"F": [["a", "b"], [1, "=1+1"], [2, "=2+2"]]})
    _, rows = read(path)
    assert rows == [["1", ""], ["2", ""]]


def test_text_that_looks_like_a_formula_is_kept_as_text_and_counted(tmp_path):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["name", "link"])
    for value in ('=HYPERLINK("http://evil.example","click")', "@SUM(1,1)", "-5"):
        cell = sheet.cell(sheet.max_row + 1, 1, value)
        cell.data_type = "s"  # stored as a string, not a formula
    path = tmp_path / "text.xlsx"
    workbook.save(path)
    opened, rows = read(path)
    assert rows[0][0] == '=HYPERLINK("http://evil.example","click")' and rows[1][0] == "@SUM(1,1)"
    assert opened.counts["formula_like"] == 2


def test_title_rows_above_the_header_are_skipped(tmp_path):
    path = book(tmp_path, {"R": [["Annual report 2024"], ["prepared by planning"], ["id", "city", "value"],
                                 [1, "Amman", 10], [2, "Irbid", 20]]})
    opened, rows = read(path)
    assert opened.columns == ["id", "city", "value"] and len(rows) == 2 and opened.info["skip_rows"] == 2


def test_empty_rows_and_ragged_rows_are_handled(tmp_path):
    path = book(tmp_path, {"R": [["a", "b", "c"], [1, 2], [None, None, None], [" ", None, ""], [3, 4, 5]]})
    opened, rows = read(path)
    assert rows == [["1", "2", ""], ["3", "4", "5"]]


def test_a_sheet_with_no_data_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        xlsxfile.open_table(book(tmp_path, {"Empty": [[None, None]]}))
    assert caught.value.code == "missing"


def test_a_sheet_that_claims_a_huge_size_is_not_padded_out_to_it(tmp_path):
    path = book(tmp_path, {"Lie": [["a", "b", "c"], [1, 2, 3], [4, 5, 6]]})
    path = edit_part(path, "xl/worksheets/sheet1.xml",
                     lambda xml: re.sub(r'<dimension ref="[^"]*"\s*/>', '<dimension ref="A1:XFD1048576"/>', xml))
    assert xlsxfile.list_sheets(path)[0].rows_hint is None  # a claim of a million rows is not repeated as a fact
    started = time.time()
    opened, rows = read(path)
    assert rows == [["1", "2", "3"], ["4", "5", "6"]] and time.time() - started < 5


def test_a_large_sheet_is_streamed(tmp_path):
    from openpyxl import Workbook

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Big")
    sheet.append(["id", "name", "amount"])
    for number in range(60_000):
        sheet.append([number, f"name{number}", number * 2])
    path = tmp_path / "big.xlsx"
    workbook.save(path)
    opened = xlsxfile.open_table(path)
    count = last = 0
    for row in opened.rows():
        count += 1
        last = row
    assert count == 60_000 and last == ["59999", "name59999", "119998"]


def shared_book(tmp_path, rows=(("a", "b"), ("x", "y")), name="shared.xlsx"):
    path = tmp_path / name
    path.write_bytes(shared_strings_xlsx([list(row) for row in rows]))
    return path


def test_text_stored_the_way_excel_stores_it_is_read(tmp_path):
    opened, rows = read(shared_book(tmp_path, [("name", "qty"), ("Ahmad", 3), ("سارة", 4)]))
    assert opened.columns == ["name", "qty"] and rows == [["Ahmad", "3"], ["سارة", "4"]]


ENTITIES = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
            '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>')


@pytest.mark.parametrize("part", ["xl/sharedStrings.xml", "xl/worksheets/sheet1.xml"])
def test_xml_entities_in_a_workbook_are_refused(tmp_path, part):
    path = shared_book(tmp_path)
    root = {"xl/sharedStrings.xml": "sst", "xl/worksheets/sheet1.xml": "worksheet"}[part]

    def attack(xml):
        body = xml.split("?>", 1)[1]
        return ENTITIES + body.replace("<t>a</t>", "<t>&lol3;</t>").replace("<v>0</v>", "<v>&lol3;</v>") \
            if root == "sst" else ENTITIES + body.replace("<v>1</v>", "<v>&lol3;</v>")

    edit_part(path, part, attack)
    with pytest.raises(FileProblem) as caught:
        read(path)
    assert caught.value.code == "unsafe" and "entity" in caught.value.message


@pytest.mark.parametrize("part", ["xl/sharedStrings.xml", "xl/worksheets/sheet1.xml"])
def test_an_external_entity_in_a_workbook_does_not_read_files(tmp_path, part):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-CONTENT")
    path = shared_book(tmp_path)
    doctype = f'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY xxe SYSTEM "file://{secret}">]>'
    edit_part(path, part, lambda xml: doctype + xml.split("?>", 1)[1].replace("<t>a</t>", "<t>&xxe;</t>")
              .replace("<v>1</v>", "<v>&xxe;</v>"))
    try:
        _, rows = read(path)
    except FileProblem as caught:
        assert "TOP-SECRET" not in caught.message
    else:
        assert "TOP-SECRET-CONTENT" not in repr(rows)


def test_a_zip_that_is_not_a_workbook_is_reported(tmp_path):
    path = make_zip(tmp_path / "not.xlsx", {"hello.txt": b"hi"})
    with pytest.raises(FileProblem) as caught:
        read(path)
    assert caught.value.code == "damaged"


def test_a_workbook_that_unpacks_to_too_much_is_refused(tmp_path):
    path = make_zero_bomb(tmp_path / "bomb.xlsx", "xl/worksheets/sheet1.xml", 64 * MEGABYTE)
    with pytest.raises(FileProblem) as caught:
        xlsxfile.open_table(path, limits=Limits(unpacked_bytes=20 * MEGABYTE))
    assert caught.value.code in ("too_large", "unsafe")


def test_the_xml_parser_used_is_the_defused_one():
    import openpyxl.xml

    assert openpyxl.xml.DEFUSEDXML, "openpyxl must use defusedxml (it is installed with ScrapeDesk)"


def test_a_very_long_cell_is_cut(tmp_path):
    path = book(tmp_path, {"L": [["a", "b"], [1, "x" * 5000]]})
    opened, rows = read(path, limits=Limits(cell_chars=100))
    assert len(rows[0][1]) == 100 and opened.counts["cut_cells"] == 1


def test_stopping_early_closes_the_workbook(tmp_path):
    path = book(tmp_path, {"A": [["a"]] + [[n] for n in range(500)]})
    opened = xlsxfile.open_table(path)
    assert len(opened.sample(3)) == 3
    path.unlink()  # a workbook left open would block this on Windows


@pytest.mark.parametrize("name", ["0123456789abcdef0123456789abcdef", "upload.bin", "report.xlsx.part", "data.txt", "x"])
def test_a_workbook_is_read_whatever_its_stored_file_name_is(tmp_path, name):
    """Uploads are kept under an id with no ending, and a workbook unpacked from a ZIP gets a name of ScrapeDesk's own:
    what the file *is* was decided from its content, so the name must not matter."""
    path = book(tmp_path, {"Permits": [["id", "city"], [1, "Amman"], [2, "Irbid"]]}, name=name)
    assert [s.name for s in xlsxfile.list_sheets(path)] == ["Permits"]
    opened, rows = read(path)
    assert opened.columns == ["id", "city"] and rows == [["1", "Amman"], ["2", "Irbid"]]


def test_the_workbook_file_is_closed_after_reading_it(tmp_path):
    """On Windows an open file can't be deleted, and a work folder with a leftover handle can't be cleaned up."""
    path = book(tmp_path, {"A": [["id"], [1], [2]]}, name="noending")
    opened = xlsxfile.open_table(path)
    assert list(opened.rows()) == [["1"], ["2"]]
    path.unlink()  # fails on Windows if the reader still holds the file
    assert not path.exists()
    abandoned = book(tmp_path, {"A": [["id"], [1]]}, name="noending2")
    table = xlsxfile.open_table(abandoned)
    table.close()
    abandoned.unlink()


def test_a_file_that_is_not_a_workbook_is_refused_with_the_plain_message(tmp_path):
    path = tmp_path / "noending"
    path.write_bytes(b"this is not a workbook at all")
    with pytest.raises(FileProblem) as caught:
        xlsxfile.open_table(path)
    assert caught.value.code in ("damaged", "unsupported")
