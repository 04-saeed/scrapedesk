"""PDF files become rows: tables over many pages, plain text lines, and OCR for scans (app/files/pdffile.py)."""


import pytest
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, Table as ReportTable, TableStyle
from reportlab.lib import colors

from app import config
from app.files import pdffile
from app.files.errors import FileProblem
from app.files.limits import Limits
from tests import filesupport as support

HAVE_TESSERACT = bool(pdffile.find_tesseract())
needs_tesseract = pytest.mark.skipif(not HAVE_TESSERACT, reason="Tesseract is not installed here")


def read(path, limits=None, **options):
    layout = pdffile.analyze(path, limits=limits, **options)
    table = pdffile.open_table(path, layout, limits)
    return layout, table, list(table.rows())


# ---------------------------------------------------------------- tables drawn with lines

def test_a_table_over_many_pages_is_one_table_with_the_repeated_headers_skipped(tmp_path):
    path = support.pdf_table(tmp_path / "permits.pdf", support.permit_rows(120))
    layout, table, rows = read(path)
    assert layout.mode == "tables" and layout.strategy == "lines" and layout.info["pages"] == 4
    assert table.columns == ["Permit", "Address", "Value", "Status"]
    assert len(rows) == 120
    assert rows[0] == ["P-0001", "1 Main Street, Unit 1", "137.50", "Open"]
    assert rows[-1][0] == "P-0120" and rows[2][3] == "Closed"
    assert table.counts["repeated_headers"] == 3
    assert any("3 repeated header" in note for note in table.notes)


def test_the_title_above_the_table_is_not_part_of_it(tmp_path):
    path = support.pdf_table(tmp_path / "t.pdf", support.permit_rows(5), title="City permits report")
    layout, table, rows = read(path)
    assert [r[0] for r in rows] == ["P-0001", "P-0002", "P-0003", "P-0004", "P-0005"]


def test_without_a_header_every_row_is_data(tmp_path):
    path = support.pdf_table(tmp_path / "t.pdf", support.permit_rows(5))
    layout, table, rows = read(path, header="no")
    assert table.columns == ["column_1", "column_2", "column_3", "column_4"]
    assert rows[0] == ["Permit", "Address", "Value", "Status"] and len(rows) == 6


def test_values_stay_text(tmp_path):
    rows = [["Zip", "Phone", "Formula"], ["00501", "0791234567", "=1+1"], ["01234", "0007", "+5 apples"],
            ["10001", "123", "-text"]]
    path = support.pdf_table(tmp_path / "z.pdf", rows)
    layout, table, got = read(path)
    assert got[0][:2] == ["00501", "0791234567"] and got[1][0] == "01234"
    assert table.counts["formula_like"] == 3


def test_a_page_range_limits_what_is_read(tmp_path):
    path = support.pdf_table(tmp_path / "permits.pdf", support.permit_rows(120))
    layout, table, rows = read(path, pages="2-3")
    assert layout.pages == [2, 3]
    assert [r[0] for r in rows] == [f"P-{n:04d}" for n in range(33, 101)]  # what pages 2 and 3 hold
    assert table.counts["repeated_headers"] == 1  # page 2 has the header the table starts with; page 3 repeats it


def test_bad_page_ranges_are_explained(tmp_path):
    path = support.pdf_table(tmp_path / "t.pdf", support.permit_rows(5))
    for spec, word in (("abc", "isn't a page"), ("5-3", "range"), ("0", "range"), ("9", "doesn't exist")):
        with pytest.raises(FileProblem) as caught:
            pdffile.analyze(path, pages=spec)
        assert caught.value.code == "option" and word in caught.value.message


def test_parse_pages():
    assert pdffile.parse_pages("", 4) == [1, 2, 3, 4]
    assert pdffile.parse_pages("3, 1-2, 2", 4) == [3, 1, 2]
    assert pdffile.parse_pages("2-99", 4) == [2, 3, 4]
    assert pdffile.parse_pages("1-9999999", 3) == [1, 2, 3]


def test_a_pdf_with_too_many_pages_asks_for_a_range(tmp_path):
    path = support.pdf_table(tmp_path / "permits.pdf", support.permit_rows(120))
    with pytest.raises(FileProblem) as caught:
        pdffile.analyze(path, limits=Limits(pdf_pages=2))
    assert caught.value.code == "too_large" and "range of pages" in caught.value.message
    assert pdffile.analyze(path, pages="1-2", limits=Limits(pdf_pages=2)).pages == [1, 2]


def test_a_second_table_with_another_shape_is_left_out_and_counted(tmp_path):
    small = ReportTable([["Total", "Amount"], ["All", "9"]])
    small.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    path = support.pdf_table(tmp_path / "two.pdf", support.permit_rows(10), extra=[small])
    layout, table, rows = read(path)
    assert len(rows) == 10 and table.counts["other_tables"] == 1
    assert any("different number of columns" in note for note in table.notes)


def test_a_repeated_header_is_recognised_whatever_its_letter_case_or_spacing():
    assert pdffile._key(["Permit", "ADDRESS "]) == pdffile._key(["permit", "address "])
    assert pdffile._key(["a", "b"]) != pdffile._key(["a", "c"])


def test_a_page_that_cannot_be_read_is_skipped_and_reported(tmp_path, monkeypatch):
    path = support.pdf_table(tmp_path / "permits.pdf", support.permit_rows(120))
    real = pdffile._ruled_tables

    def flaky(page):
        if page.page_number == 2:
            raise ValueError("broken content stream")
        return real(page)

    monkeypatch.setattr(pdffile, "_ruled_tables", flaky)
    layout, table, rows = read(path)
    assert table.counts["bad_pages"] == 1 and table.info["bad_pages"] == [2]
    got = [r[0] for r in rows]
    assert "P-0033" not in got and "P-0032" in got and "P-0067" in got  # page 2 is missing, its neighbours are not
    assert any("couldn't be read" in note for note in table.notes)


# ---------------------------------------------------------------- tables made of text in columns

def test_a_table_without_lines_is_found_by_its_columns(tmp_path):
    path = support.pdf_table(tmp_path / "plain.pdf", support.permit_rows(60), ruled=False)
    layout = pdffile.analyze(path)
    assert layout.info.get("suggested_strategy") == "text"  # lines found nothing, the text method did
    layout, table, rows = read(path, mode="tables", strategy="text")
    assert table.columns == ["Permit", "Address", "Value", "Status"]
    assert len(rows) == 60 and rows[0] == ["P-0001", "1 Main Street, Unit 1", "137.50", "Open"]
    assert rows[58][1] == "59 Main Street, Unit 3"


def test_right_aligned_numbers_and_empty_cells_stay_in_their_columns(tmp_path):
    rows = [["Name", "Amount", "Note"]] + [[f"Item {n}", f"{n * 1000:,}", "" if n % 2 else f"note {n}"] for n in range(1, 31)]
    path = support.pdf_table(tmp_path / "r.pdf", rows, ruled=False, right_align=(1,))
    layout, table, got = read(path, mode="tables", strategy="text")
    assert table.columns == ["Name", "Amount", "Note"] and len(got) == 30
    assert got[0] == ["Item 1", "1,000", ""] and got[1] == ["Item 2", "2,000", "note 2"] and got[29][1] == "30,000"


def test_lines_that_are_one_cell_are_not_rows(tmp_path):
    story = [Paragraph("This is a long paragraph of ordinary text that runs across the page and is not a table row at all.",
                       getSampleStyleSheet()["Normal"])]
    path = support.pdf_table(tmp_path / "p.pdf", support.permit_rows(20), ruled=False, extra=story)
    layout, table, rows = read(path, mode="tables", strategy="text")
    assert len(rows) == 20


def test_find_boundaries_ignores_the_margins():
    cells = [[{"text": "a", "x0": 50, "x1": 80}, {"text": "b", "x0": 150, "x1": 190}, {"text": "c", "x0": 300, "x1": 340}]
             for _ in range(10)]
    boundaries = pdffile.find_boundaries(cells)
    assert len(boundaries) == 2 and 80 < boundaries[0] < 150 and 190 < boundaries[1] < 300


def test_no_table_in_a_page_of_prose_says_so(tmp_path):
    path = support.pdf_lines(tmp_path / "prose.pdf", [["Dear Sir, this is a letter about the permit."] * 12])
    layout = pdffile.analyze(path)
    assert layout.mode == "text"  # nothing looks like a table, so text lines are suggested
    with pytest.raises(FileProblem) as caught:
        read(path, mode="tables")
    assert caught.value.code == "missing" and "No table" in caught.value.message


# ---------------------------------------------------------------- text lines

def test_text_mode_gives_one_row_per_line(tmp_path):
    path = support.pdf_lines(tmp_path / "letter.pdf", [["Dear Ali,", "", "Your permit was approved.", "Regards"],
                                                      ["Page two starts here", "and goes on"]])
    layout, table, rows = read(path, mode="text")
    assert table.columns == ["page", "line", "text"]
    assert rows == [["1", "1", "Dear Ali,"], ["1", "2", "Your permit was approved."], ["1", "3", "Regards"],
                    ["2", "1", "Page two starts here"], ["2", "2", "and goes on"]]


def test_text_mode_with_a_page_range(tmp_path):
    path = support.pdf_lines(tmp_path / "letter.pdf", [["one"], ["two"], ["three"]])
    layout, table, rows = read(path, mode="text", pages="2-3")
    assert [r[2] for r in rows] == ["two", "three"] and rows[0][0] == "2"


def test_a_page_with_no_text_and_no_pictures_is_just_skipped(tmp_path):
    path = support.pdf_lines(tmp_path / "gap.pdf", [["first"], [], ["third"]])
    layout, table, rows = read(path, mode="text")
    assert [r[2] for r in rows] == ["first", "third"] and layout.info["blank_pages"] == [2]


# ---------------------------------------------------------------- files that are not usable

def test_a_password_protected_pdf_is_refused_plainly(tmp_path):
    path = support.encrypted_pdf(tmp_path / "locked.pdf")
    with pytest.raises(FileProblem) as caught:
        pdffile.analyze(path)
    assert caught.value.code == "password" and "password" in caught.value.message


def test_a_damaged_pdf_is_reported(tmp_path):
    good = support.pdf_table(tmp_path / "good.pdf", support.permit_rows(5)).read_bytes()
    for name, content in (("cut.pdf", good[: len(good) // 3]), ("junk.pdf", b"%PDF-1.4\nthis is not a pdf at all" * 5),
                          ("empty.pdf", b"%PDF-")):
        path = tmp_path / name
        path.write_bytes(content)
        with pytest.raises(FileProblem) as caught:
            read(path)
        assert caught.value.code == "damaged" and "damaged" in caught.value.message


def test_bad_options_are_refused_before_the_file_is_opened(tmp_path):
    path = support.pdf_table(tmp_path / "t.pdf", support.permit_rows(5))
    with pytest.raises(FileProblem):
        pdffile.analyze(path, strategy="magic")
    with pytest.raises(FileProblem):
        pdffile.analyze(path, mode="chart")
    for language in ("eng; rm -rf /", "-c", "e", "eng+", "a" * 40):
        with pytest.raises(FileProblem) as caught:
            pdffile.analyze(path, language=language)
        assert caught.value.code == "option"


# ---------------------------------------------------------------- scans and OCR

def test_a_scan_is_recognised_and_explained_without_ocr(tmp_path):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["PERMIT 4471 APPROVED", "OWNER ALI HASSAN"]])
    layout = pdffile.analyze(path)
    assert layout.info["needs_ocr"] is True and layout.info["scanned_pages"] == [1] and layout.mode == "text"
    with pytest.raises(FileProblem) as caught:
        read(path)
    assert caught.value.code == "ocr" and "pictures" in caught.value.message


@needs_tesseract
def test_ocr_reads_a_scan_into_text_lines(tmp_path):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["PERMIT 4471 APPROVED", "OWNER ALI HASSAN"], ["SECOND PAGE TEXT"]])
    layout, table, rows = read(path, ocr=True)
    text = " | ".join(row[2] for row in rows)
    assert "PERMIT 4471 APPROVED" in text and "OWNER ALI HASSAN" in text and "SECOND PAGE TEXT" in text
    assert {row[0] for row in rows} == {"1", "2"}
    assert table.counts["ocr_pages"] == 2 and any("OCR" in note for note in table.notes)


@needs_tesseract
def test_ocr_can_read_arabic(tmp_path):
    if "ara" not in pdffile.ocr_status()["languages"]:
        pytest.skip("Arabic data is not installed for Tesseract here")
    path = support.scanned_pdf(tmp_path / "ar.pdf", [["مرحبا بكم في عمان", "رخصة البناء"]], size=60, right_to_left=True)
    layout, table, rows = read(path, ocr=True, language="ara")
    text = " ".join(row[2] for row in rows)
    assert "عمان" in text and "رخصة" in text


@needs_tesseract
def test_ocr_is_limited_to_a_number_of_pages(tmp_path):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["PAGE ONE"], ["PAGE TWO"], ["PAGE THREE"]])
    layout, table, rows = read(path, ocr=True, limits=Limits(ocr_pages=1))
    assert {row[0] for row in rows} == {"1"} and table.counts["ocr_skipped"] == 2
    assert any("limited to" in note for note in table.notes)


@needs_tesseract
def test_a_pdf_with_text_pages_and_scanned_pages_uses_both(tmp_path):
    scan = support.scanned_pdf(tmp_path / "scan.pdf", [["SCANNED PAGE LINE"]])
    text_pdf = support.pdf_lines(tmp_path / "text.pdf", [["A normal line of real text on the first page, long enough to count as text content."]])
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.append(str(text_pdf))
    writer.append(str(scan))
    merged = tmp_path / "mixed.pdf"
    with open(merged, "wb") as out:
        writer.write(out)
    layout, table, rows = read(merged, mode="text", ocr=True)
    assert rows[0][0] == "1" and "normal line" in rows[0][2]
    assert any(row[0] == "2" and "SCANNED PAGE LINE" in row[2] for row in rows)


def test_a_missing_tesseract_is_explained(tmp_path, monkeypatch):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["HELLO WORLD"]])
    monkeypatch.setattr(config, "TESSERACT_PATH", str(tmp_path / "nowhere" / "tesseract"))
    with pytest.raises(FileProblem) as caught:
        read(path, ocr=True)
    assert caught.value.code == "ocr" and "TESSERACT_PATH" in caught.value.message
    status = pdffile.ocr_status()
    assert status["available"] is False and "TESSERACT_PATH" in status["reason"]
    assert status["path"] == ""


def test_tesseract_not_installed_at_all_is_explained(tmp_path, monkeypatch):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["HELLO WORLD"]])
    monkeypatch.setattr(config, "TESSERACT_PATH", "")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(pdffile.shutil, "which", lambda name: None)
    with pytest.raises(FileProblem) as caught:
        read(path, ocr=True)
    assert caught.value.code == "ocr" and "isn't installed" in caught.value.message and "free" in caught.value.message


@needs_tesseract
def test_a_language_that_is_not_installed_is_explained(tmp_path):
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["HELLO WORLD"]])
    with pytest.raises(FileProblem) as caught:
        read(path, ocr=True, language="eng+zzz")
    assert caught.value.code == "ocr" and "zzz" in caught.value.message and "eng" in caught.value.message


@needs_tesseract
def test_ocr_status_lists_languages():
    status = pdffile.ocr_status()
    assert status["available"] is True and "eng" in status["languages"] and "osd" not in status["languages"]


@needs_tesseract
def test_ocr_never_uses_a_shell(tmp_path, monkeypatch):
    seen = []
    real = pdffile._run

    def watch(command, timeout):
        seen.append(command)
        return real(command, timeout)

    monkeypatch.setattr(pdffile, "_run", watch)
    path = support.scanned_pdf(tmp_path / "scan.pdf", [["HELLO WORLD"]])
    read(path, ocr=True)
    assert all(isinstance(command, list) for command in seen) and seen[-1][0].endswith("tesseract")
