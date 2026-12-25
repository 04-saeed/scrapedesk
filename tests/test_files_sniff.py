"""What kind of file it is, and how its text is encoded (app/files/sniff.py, app/files/text.py)."""

import gzip
import json

import pytest
from filesupport import make_zip, xlsx_bytes

from app.files import sniff, text
from app.files.errors import FileProblem

ARABIC = ("اسم المتجر,المدينة,الهاتف\nمخبز الأمل,عمان,0791234567\nصيدلية النور,إربد,0777654321\n"
          "مكتبة الجامعة,الزرقاء,0788889999\nمطعم السلام,العقبة,0795551234\n") * 8


def write(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("name, data, kind", [
    ("a.csv", b"a,b\n1,2\n", "csv"),
    ("a.txt", b"a\tb\n1\t2\n", "csv"),
    ("a.dat", "اسم,مدينة\nأ,ب\n".encode(), "csv"),
    ("a.json", b'{"a": [1, 2, 3]}', "json"),
    ("a.json", b'[\n  {"a": 1},\n  {"a": 2}\n]', "json"),
    ("a.json", b'[{"a": 1}, {"a": 2}]', "json"),
    ("a.ndjson", b'{"a": 1}\n{"a": 2}\n{"a": 3}\n', "jsonl"),
    ("a.xml", b'<?xml version="1.0"?><root><a/></root>', "xml"),
    ("a.xml", b"<root><a>1</a></root>", "xml"),
    ("a.xml", b'<?xml version="1.0"?>\n<!-- note -->\n<catalog><b/></catalog>', "xml"),
    ("page.html", b"<!DOCTYPE html><html><body>hi</body></html>", "html"),
    ("page.xml", b'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><body/></html>', "html"),
    ("page", b"<div><a href='x.csv'>x</a></div>", "html"),
    ("a.pdf", b"%PDF-1.4\n1 0 obj\n", "pdf"),
    ("x", b"\x1f\x8b\x08\x00" + bytes(30), "gzip"),
    ("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(100), "xls"),
    ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(100), "ole"),
    ("pic.png", b"\x89PNG\r\n\x1a\n" + bytes(50), "image"),
    ("a.7z", b"7z\xbc\xaf\x27\x1c" + bytes(50), "archive"),
    ("blob.bin", bytes(range(256)) * 10, "unknown"),
])
def test_the_content_decides_not_the_name(tmp_path, name, data, kind):
    assert sniff.sniff(write(tmp_path, name, data), name) == kind


def test_a_pdf_with_leading_junk_is_still_a_pdf(tmp_path):
    assert sniff.sniff(write(tmp_path, "x.dat", b"\r\n\r\n   %PDF-1.7\n..."), "x.dat") == "pdf"


def test_an_excel_file_is_told_from_other_zips_and_office_files(tmp_path):
    book = write(tmp_path, "data.bin", xlsx_bytes({"One": [["a"], [1]]}))
    assert sniff.sniff(book, "data.bin") == "xlsx"
    assert sniff.sniff(make_zip(tmp_path / "w.zip", {"word/document.xml": b"<x/>", "[Content_Types].xml": b"<x/>"})) == "docx"
    assert sniff.sniff(make_zip(tmp_path / "p.zip", {"ppt/presentation.xml": b"<x/>"})) == "pptx"
    assert sniff.sniff(make_zip(tmp_path / "o.zip", {"mimetype": b"application/vnd.oasis.opendocument.spreadsheet",
                                                     "content.xml": b"<x/>"})) == "ods"
    assert sniff.sniff(make_zip(tmp_path / "plain.zip", {"a.csv": b"x\n1\n"})) == "zip"


def test_a_file_named_csv_that_is_really_a_zip_is_a_zip(tmp_path):
    archive = make_zip(tmp_path / "disguised.csv", {"a.csv": b"x\n1\n"})
    assert sniff.sniff(archive, "disguised.csv") == "zip"


def test_utf16_text_is_text(tmp_path):
    path = write(tmp_path, "u16.csv", "a,b\r\n1,2\r\n".encode("utf-16"))
    assert sniff.sniff(path, "u16.csv") == "csv"
    path = write(tmp_path, "u16.json", '{"a": 1}'.encode("utf-16-le"))
    assert sniff.sniff(path, "u16.json") == "json"


def test_an_empty_file_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        sniff.sniff(write(tmp_path, "e.csv", b""), "e.csv")
    assert caught.value.code == "missing"


def test_every_unsupported_kind_has_an_explanation():
    for kind in ("xls", "docx", "pptx", "ods", "ole", "archive", "image", "unknown"):
        assert sniff.UNSUPPORTED[kind] and kind in sniff.LABELS


# ---------------------------------------------------------------- encodings

def test_a_byte_order_mark_decides(tmp_path):
    assert text.detect(write(tmp_path, "a.csv", b"\xef\xbb\xbfa,b\n")) == text.Encoding("utf-8-sig", "byte order mark")
    assert text.detect(write(tmp_path, "b.csv", "a,b".encode("utf-16"))).name == "utf-16"
    assert text.detect(write(tmp_path, "c.csv", "a,b".encode("utf-32"))).name == "utf-32"


def test_utf16_without_a_mark_is_recognised(tmp_path):
    for name in ("utf-16-le", "utf-16-be"):
        found = text.detect(write(tmp_path, f"{name}.csv", "a,b\n1,2\n3,4\n".encode(name)))
        assert found.name == name


def test_valid_utf8_is_utf8(tmp_path):
    path = write(tmp_path, "a.csv", ARABIC.encode("utf-8"))
    assert text.detect(path) == text.Encoding("utf-8", "valid UTF-8")


def test_plain_ascii_is_reported_as_such(tmp_path):
    assert text.detect(write(tmp_path, "a.csv", b"a,b\n1,2\n")).how == "plain ASCII"


def test_arabic_in_windows_1256_is_found(tmp_path):
    found = text.detect(write(tmp_path, "ar.csv", ARABIC.encode("cp1256")))
    assert found.name in ("cp1256", "iso8859-6")
    decoded = text.read_sample(tmp_path / "ar.csv", found)
    assert "مخبز الأمل" in decoded and "عمان" in decoded


def test_western_european_text_in_windows_1252_is_found(tmp_path):
    rows = "Müller,Köln,€ 1.200\nGarcía,Málaga,€ 900\nFrançois,Lyon,“quoted”\n" * 20
    found = text.detect(write(tmp_path, "w.csv", rows.encode("cp1252")))
    assert found.name == "cp1252"
    assert "François" in text.read_sample(tmp_path / "w.csv", found)


def test_accents_after_a_long_ascii_start_are_not_missed(tmp_path):
    body = "id,name\n" + "".join(f"{n},plain{n}\n" for n in range(60_000)) + "99,Müller\n"
    path = write(tmp_path, "late.csv", body.encode("latin-1"))
    assert path.stat().st_size > text.SAMPLE
    found = text.detect(path)
    assert found.name == "cp1252"


def test_utf8_cut_in_the_middle_of_a_letter_at_the_end_is_not_utf8(tmp_path):
    assert text.utf8_error_at(write(tmp_path, "cut.csv", "abc é".encode()[:-1])) is not None


def test_a_name_that_is_not_an_encoding_is_refused():
    for name in ("nonsense", "rot13", "base64", "zlib"):
        with pytest.raises(FileProblem) as caught:
            text.check_name(name)
        assert caught.value.code == "option"
    assert text.check_name("UTF8") == "utf-8" and text.check_name("windows-1256") == "cp1256"


def test_reading_with_the_wrong_encoding_never_stops(tmp_path):
    path = write(tmp_path, "ar.csv", ARABIC.encode("cp1256"))
    with text.open_text(path, "utf-8") as handle:
        assert "\ufffd" in handle.read()


def test_the_sample_ends_on_a_whole_line(tmp_path):
    path = write(tmp_path, "big.csv", b"a,b\n" + b"123,456\n" * 100_000)
    sample = text.read_sample(path, "utf-8", max_bytes=1000)
    assert sample.endswith("\n") and len(sample) <= 1000 and "123,456\n123,456" in sample


def test_json_with_a_byte_order_mark_is_json(tmp_path):
    assert sniff.sniff(write(tmp_path, "b.json", b"\xef\xbb\xbf" + json.dumps({"a": [1]}).encode())) == "json"


def test_gzip_is_recognised_by_content(tmp_path):
    assert sniff.sniff(write(tmp_path, "data", gzip.compress(b"a,b\n1,2\n"))) == "gzip"
