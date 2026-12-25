"""Delimited text: separator, header, title lines, encoding and the rows that come out (app/files/csvfile.py)."""

import pytest

from app.files import csvfile
from app.files.errors import FileProblem
from app.files.limits import Limits


def table(tmp_path, data, name="t.csv", limits=None, **options):
    path = tmp_path / name
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    layout = csvfile.analyze(path, **options)
    result = csvfile.open_table(path, layout, limits)
    return result, list(result.rows())


@pytest.mark.parametrize("separator, name", [(",", "comma"), (";", "semicolon"), ("\t", "tab"), ("|", "pipe")])
def test_the_separator_is_found(tmp_path, separator, name):
    text = "\n".join(separator.join(row) for row in [["id", "city", "price"], ["1", "Amman", "10"],
                                                     ["2", "Irbid", "20"], ["3", "Aqaba", "30"]]) + "\n"
    result, rows = table(tmp_path, text)
    assert result.info["delimiter_name"] == name
    assert result.columns == ["id", "city", "price"] and rows[1] == ["2", "Irbid", "20"]


def test_a_separator_inside_quotes_does_not_split(tmp_path):
    text = 'id,name,note\n1,"Smith, John","likes ""quotes"""\n2,Lee,plain\n3,"Doe, Jane",x\n'
    result, rows = table(tmp_path, text)
    assert rows[0] == ["1", "Smith, John", 'likes "quotes"'] and result.info["delimiter"] == ","


def test_semicolon_files_with_decimal_commas_are_not_split_on_the_commas(tmp_path):
    text = "item;price;weight\nbolt;1,5;0,25\nnut;2,25;0,10\nscrew;0,75;0,05\n"
    result, rows = table(tmp_path, text)
    assert result.info["delimiter"] == ";" and rows[0] == ["bolt", "1,5", "0,25"]


def test_tab_files_with_commas_in_the_text_are_read_by_tab(tmp_path):
    text = "owner\taddress\tvalue\nSmith, John\t12 Main St, Apt 3\t100\nDoe, Jane\t5 Elm St, Unit 2\t200\n"
    result, rows = table(tmp_path, text, name="owners.txt")
    assert result.info["delimiter_name"] == "tab" and rows[1][0] == "Doe, Jane"


def test_a_single_column_file_is_a_one_column_table(tmp_path):
    result, rows = table(tmp_path, "name\nAhmad\nSara\nLayla\n")
    assert result.columns == ["name"] and [r[0] for r in rows] == ["Ahmad", "Sara", "Layla"]


def test_the_header_is_found_and_numbers_are_not_mistaken_for_one(tmp_path):
    result, rows = table(tmp_path, "id,qty\n1,5\n2,6\n")
    assert result.info["header"] is True and result.columns == ["id", "qty"] and len(rows) == 2
    result, rows = table(tmp_path, "1,5\n2,6\n3,7\n")
    assert result.info["header"] is False and result.columns == ["column_1", "column_2"] and len(rows) == 3


def test_the_header_can_be_forced_either_way(tmp_path):
    result, rows = table(tmp_path, "id,qty\n1,5\n", header="no")
    assert result.columns == ["column_1", "column_2"] and rows[0] == ["id", "qty"]
    result, rows = table(tmp_path, "2020,2021\n1,5\n", header="yes")
    assert result.columns == ["2020", "2021"] and rows == [["1", "5"]]


def test_title_lines_above_the_header_are_skipped(tmp_path):
    text = "Building permits 2024,,,\nExported on 3 March,,,\nid,city,value,status\n1,Amman,10,open\n2,Irbid,20,closed\n"
    result, rows = table(tmp_path, text)
    assert result.info["skip_rows"] == 2 and result.columns == ["id", "city", "value", "status"] and len(rows) == 2


def test_the_skip_can_be_chosen(tmp_path):
    text = "junk\nid,city\n1,Amman\n2,Irbid\n"
    result, rows = table(tmp_path, text, skip=1)
    assert result.columns == ["id", "city"] and len(rows) == 2


def test_blank_lines_and_blank_rows_are_skipped_and_counted(tmp_path):
    result, rows = table(tmp_path, "a,b\n1,2\n\n,\n3,4\n   ,  \n")
    assert rows == [["1", "2"], ["3", "4"]] and result.counts["blank"] == 2


def test_short_and_long_rows_are_made_to_fit(tmp_path):
    text = "a,b,c\n1,2\n3,4,5,6\n7,8,9,,\n10,11,12\n"
    result, rows = table(tmp_path, text)
    assert rows == [["1", "2", ""], ["3", "4", "5,6"], ["7", "8", "9"], ["10", "11", "12"]]
    assert result.counts["repaired"] == 1 and result.counts["padded"] == 1


def test_empty_and_repeated_header_names_are_made_unique(tmp_path):
    result, _ = table(tmp_path, "name,,name,source_url,Name\n1,2,3,4,5\n", header="yes")
    assert result.columns == ["name", "column_2", "name_2", "source_url_value", "Name"]


def test_cells_with_line_breaks_stay_in_one_row(tmp_path):
    result, rows = table(tmp_path, 'id,note\n1,"line one\nline two"\n2,plain\n')
    assert len(rows) == 2 and rows[0][1] == "line one\nline two"


def test_a_byte_order_mark_is_not_part_of_the_first_name(tmp_path):
    result, _ = table(tmp_path, b"\xef\xbb\xbfid,city\n1,Amman\n")
    assert result.columns == ["id", "city"]
    result, _ = table(tmp_path, b"\xef\xbb\xbfid,city\n1,Amman\n", encoding="utf-8")
    assert result.columns == ["id", "city"]


def test_arabic_in_windows_1256_is_read_correctly(tmp_path):
    text = ("اسم المتجر,المدينة\nمخبز الأمل,عمان\nصيدلية النور,إربد\nمكتبة الجامعة,الزرقاء\nمطعم السلام,العقبة\n") * 6
    result, rows = table(tmp_path, text.encode("cp1256"))
    assert result.columns == ["اسم المتجر", "المدينة"] and rows[0] == ["مخبز الأمل", "عمان"]
    assert result.info["encoding"] in ("cp1256", "iso8859-6")


def test_an_encoding_chosen_by_the_person_is_used(tmp_path):
    result, rows = table(tmp_path, "name\nMüller\n".encode("cp1252"), encoding="cp1252")
    assert rows == [["Müller"]] and result.info["encoding"] == "cp1252"


def test_utf16_files_are_read(tmp_path):
    result, rows = table(tmp_path, "id,city\r\n1,عمان\r\n2,إربد\r\n".encode("utf-16"))
    assert result.columns == ["id", "city"] and rows[0] == ["1", "عمان"]


def test_a_very_long_cell_is_cut_and_counted(tmp_path):
    limits = Limits(cell_chars=50)
    result, rows = table(tmp_path, "a,b\n1," + "x" * 500 + "\n2,short\n", limits=limits)
    assert len(rows[0][1]) == 50 and result.counts["cut_cells"] == 1


def test_cells_that_look_like_formulas_are_counted_and_kept_as_text(tmp_path):
    result, rows = table(tmp_path, 'a,b\n=HYPERLINK("http://evil"),+1\n-5,@SUM(A1)\n=1+1,ok\n')
    assert rows[0][0] == '=HYPERLINK("http://evil")' and rows[1][0] == "-5"
    assert result.counts["formula_like"] == 3  # =HYPERLINK, @SUM and =1+1; "+1" and "-5" are plain numbers


def test_a_binary_file_is_not_a_table(tmp_path):
    path = tmp_path / "bin.csv"
    path.write_bytes(b"a,b\n1,2\x00\x00\x00\x01\n" * 10)
    with pytest.raises(FileProblem) as caught:
        csvfile.analyze(path)
    assert caught.value.code == "damaged"


def test_a_cell_bigger_than_the_field_limit_is_reported(tmp_path):
    path = tmp_path / "open.csv"
    path.write_bytes(b'a,b\n1,"' + b"x" * (csvfile.FIELD_LIMIT + 10) + b'"\n')
    layout = csvfile.analyze(path)
    with pytest.raises(FileProblem) as caught:
        list(csvfile.open_table(path, layout).rows())
    assert "10 million" in caught.value.message


def test_an_empty_or_blank_file_is_reported(tmp_path):
    path = tmp_path / "blank.csv"
    path.write_bytes(b"\n\n\n")
    with pytest.raises(FileProblem):
        csvfile.open_table(path, csvfile.analyze(path))


def test_a_file_with_only_a_header_has_no_rows(tmp_path):
    result, rows = table(tmp_path, "a,b,c\n")
    assert result.columns == ["a", "b", "c"] and rows == []


def test_too_many_columns_is_refused(tmp_path):
    path = tmp_path / "wide.csv"
    path.write_text(",".join(f"c{n}" for n in range(1500)) + "\n" + ",".join("1" for _ in range(1500)) + "\n")
    with pytest.raises(FileProblem):
        csvfile.open_table(path, csvfile.analyze(path))


def test_a_large_file_is_read_row_by_row(tmp_path):
    path = tmp_path / "large.csv"
    with open(path, "w", encoding="utf-8") as out:
        out.write("id,name,amount\n")
        for number in range(200_000):
            out.write(f"{number},name{number},{number * 3}\n")
    layout = csvfile.analyze(path)
    opened = csvfile.open_table(path, layout)
    count, last = 0, None
    for row in opened.rows():
        count += 1
        last = row
    assert count == 200_000 and last == ["199999", "name199999", "599997"]
    assert csvfile.estimate_rows(path, layout) == 200_000


def test_stopping_early_closes_the_file(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a,b\n" + "1,2\n" * 1000)
    opened = csvfile.open_table(path, csvfile.analyze(path))
    assert len(opened.sample(5)) == 5
    import gc
    gc.collect()  # nothing should be left holding the file open on Windows
    path.unlink()  # raises PermissionError on Windows if the handle is still open
