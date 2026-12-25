"""PDF files: tables, or plain lines of text, with optional OCR for pages that are only pictures.

Two ways to read a PDF's tables, because PDFs have no real tables, only text and lines drawn in places:
  lines  the table is drawn with ruled lines (pdfplumber finds the cells from the lines)
  text   the table is only text lined up in columns; the columns are found from the white space between them

A table that goes on for many pages is joined into one, and a header row repeated at the top of each page is skipped.
"Text lines" mode gives one row per line of text (page, line, text), which suits letters, lists and anything that is
not a table. Pages that are scans (a picture, no text) can be read with OCR when the free Tesseract program is
installed; OCR gives lines of text, never tables.

Nothing here is trusted: a PDF is read in the import worker process, which has a time and memory limit.
"""

from __future__ import annotations

import copy
import os
import re
import shutil
import statistics
import subprocess
import tempfile
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app import config
from app.files import tabular
from app.files.errors import FileProblem
from app.files.limits import Limits

MODES = ("tables", "text")
STRATEGIES = ("lines", "text")
SAMPLE_PAGES = 12  # pages looked at to choose the layout of the tables
OCR_DPI = 200
OCR_LONGEST_SIDE = 5000  # pixels; a huge page is drawn smaller rather than using gigabytes
OCR_PAGE_SECONDS = 180
MIN_CHARS_FOR_TEXT = 50
PICTURE_SHARE = 0.5  # a page is "a picture" when images cover more than this much of it and it has hardly any text
LANGUAGE = re.compile(r"[A-Za-z0-9_]{2,24}(\+[A-Za-z0-9_]{2,24}){0,3}")


@dataclass
class Layout:
    mode: str
    strategy: str
    pages: list[int]
    total_pages: int
    header: str = "auto"
    ocr: bool = False
    language: str = "eng"
    width: int = 0  # number of columns
    boundaries: list[float] = field(default_factory=list)  # "text" strategy: x positions that separate the columns
    header_cells: list[str] | None = None
    info: dict = field(default_factory=dict)


# ---------------------------------------------------------------- opening, and what goes wrong

def problem_from(error: BaseException) -> FileProblem:
    chain, seen = [], set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(type(current).__name__)
        current = current.__cause__ or current.__context__
    if "PDFPasswordIncorrect" in chain or "PDFEncryptionError" in chain:
        return FileProblem("This PDF is protected with a password. ScrapeDesk can't read it. Remove the protection "
                           "(open it in a PDF reader that knows the password and save a copy) and upload that.",
                           "password")
    if "RecursionError" in chain:
        return FileProblem("This PDF is built in a way that can't be read safely (it nests too deeply).", "damaged")
    return FileProblem("This PDF is damaged or isn't a normal PDF file, so it can't be read.", "damaged")


def _open(path: Path):
    import pdfplumber

    try:
        return pdfplumber.open(path)
    except Exception as error:
        raise problem_from(error) from error


def parse_pages(spec: str, total: int) -> list[int]:
    """'1-5,8,10-12' as page numbers. An empty text means all of them."""
    spec = (spec or "").replace(" ", "")
    if not spec:
        return list(range(1, total + 1))
    chosen: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        found = re.fullmatch(r"(\d{1,7})(?:-(\d{1,7}))?", part)
        if not found:
            raise FileProblem(f"'{part}' isn't a page or a range of pages. Write them like 1-5,8,10-12.", "option")
        first, last = int(found[1]), int(found[2] or found[1])
        if first < 1 or last < first:
            raise FileProblem(f"'{part}' isn't a range of pages. A range goes from a smaller page number to a bigger one.",
                              "option")
        if first > total:
            raise FileProblem(f"This PDF has {total} pages, so page {first} doesn't exist.", "option")
        for number in range(first, min(last, total) + 1):
            if number not in seen:
                seen.add(number)
                chosen.append(number)
    return chosen


def _clean(text) -> str:
    return " ".join(str(text).split()) if text else ""


# ---------------------------------------------------------------- what a page is

def _probe(page) -> str:
    """text, scan (mostly a picture, hardly any text) or blank."""
    chars = len(page.chars)
    if chars >= MIN_CHARS_FOR_TEXT:
        return "text"
    area = max(page.width * page.height, 1.0)
    covered = 0.0
    for image in page.images:
        covered += max(image.get("x1", 0) - image.get("x0", 0), 0) * max(image.get("bottom", 0) - image.get("top", 0), 0)
    if covered / area > PICTURE_SHARE:
        return "scan"
    return "text" if chars else "blank"


# ---------------------------------------------------------------- tables drawn with lines

def _ruled_tables(page) -> list[list[list[str]]]:
    found = []
    for table in page.extract_tables():
        rows = [[_clean(cell) for cell in row] for row in table if row]
        if rows:
            found.append(rows)
    return found


# ---------------------------------------------------------------- tables made of text in columns

def _lines_of_words(page) -> tuple[list[list[dict]], float]:
    words = page.extract_words(x_tolerance=2, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
    if not words:
        return [], 6.0
    words.sort(key=lambda word: (word["top"], word["x0"]))
    lines: list[list[dict]] = []
    for word in words:
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= 3:
            lines[-1].append(word)
        else:
            lines.append([word])
    for line in lines:
        line.sort(key=lambda word: word["x0"])
    height = statistics.median(word["bottom"] - word["top"] for word in words)
    return lines, max(5.0, 0.8 * height)


def _cells(line: list[dict], gap: float) -> list[dict]:
    cells: list[dict] = []
    for word in line:
        if cells and word["x0"] - cells[-1]["x1"] <= gap:
            cells[-1]["text"] += " " + word["text"]
            cells[-1]["x1"] = max(cells[-1]["x1"], word["x1"])
        else:
            cells.append({"text": word["text"], "x0": word["x0"], "x1": word["x1"]})
    return cells


def _rows_of_cells(page) -> list[list[dict]]:
    """The lines of a page that have two or more cells: what a table row looks like."""
    lines, gap = _lines_of_words(page)
    rows = [_cells(line, gap) for line in lines]
    return [cells for cells in rows if len(cells) >= 2]


def find_boundaries(rows: list[list[dict]]) -> list[float]:
    """Where the columns split: the narrow vertical strips that (almost) no row has text in."""
    if len(rows) < 2:
        return []
    low = min(cell["x0"] for cells in rows for cell in cells)
    high = max(cell["x1"] for cells in rows for cell in cells)
    size = int(high - low) + 2
    covered = [0] * size
    for cells in rows:
        marked = [False] * size
        for cell in cells:
            for x in range(int(cell["x0"] - low), min(int(cell["x1"] - low) + 1, size)):
                marked[x] = True
        for x, on in enumerate(marked):
            covered[x] += on
    allowed = max(1, int(len(rows) * 0.02))
    boundaries: list[float] = []
    start = None
    for x in range(size + 1):
        empty = x < size and covered[x] <= allowed
        if empty and start is None:
            start = x
        elif not empty and start is not None:
            if x - start >= 3 and start > 0 and x < size:  # an inside strip, not the margins
                boundaries.append(low + (start + x) / 2)
            start = None
    return boundaries


def _place(cells: list[dict], boundaries: list[float], width: int) -> list[str]:
    row = [""] * width
    for cell in cells:
        column = min(bisect_right(boundaries, (cell["x0"] + cell["x1"]) / 2), width - 1)
        row[column] = f"{row[column]} {cell['text']}".strip()
    return row


# ---------------------------------------------------------------- looking at the file

def analyze(path: Path, mode: str = "", strategy: str = "lines", pages: str = "", header: str = "auto",
            ocr: bool = False, language: str = "eng", limits: Limits | None = None) -> Layout:
    limits = limits or Limits.current()
    if strategy not in STRATEGIES:
        raise FileProblem("The table method must be 'lines' or 'text'.", "option")
    if mode not in ("", *MODES):
        raise FileProblem("The PDF mode must be 'tables' or 'text'.", "option")
    check_language(language)
    pdf = _open(path)
    try:
        total = len(pdf.pages)
        if total == 0:
            raise FileProblem("This PDF has no pages.", "missing")
        chosen = parse_pages(pages, total)
        if len(chosen) > limits.pdf_pages:
            raise FileProblem(f"This PDF has {len(chosen):,} pages to read and ScrapeDesk reads up to "
                              f"{limits.pdf_pages:,} at a time. Choose a range of pages (for example 1-{limits.pdf_pages}) "
                              "or raise MAX_PDF_PAGES in the .env file.", "too_large")
        info: dict = {"pages": total, "selected_pages": len(chosen), "tables": [], "scanned_pages": [],
                      "blank_pages": [], "text_pages": 0, "sample_pages": 0,
                      "title": _clean((pdf.metadata or {}).get("Title", ""))[:200]}
        ruled_tables: list[tuple[int, list[list[str]]]] = []
        word_rows: list[tuple[int, list[list[dict]]]] = []
        for number in chosen[:SAMPLE_PAGES]:
            page = pdf.pages[number - 1]
            try:
                kind = _probe(page)
                info["sample_pages"] += 1
                if kind == "scan":
                    info["scanned_pages"].append(number)
                elif kind == "blank":
                    info["blank_pages"].append(number)
                else:
                    info["text_pages"] += 1
                    for table in _ruled_tables(page):
                        ruled_tables.append((number, table))
                    rows = _rows_of_cells(page)
                    if len(rows) >= 3:
                        word_rows.append((number, rows))
            except Exception:  # one page that can't be read is reported, not fatal
                info.setdefault("sample_bad_pages", []).append(number)
            finally:
                page.flush_cache()
        ruled = [(n, t) for n, t in ruled_tables if len(t) >= 2 and len(t[0]) >= 2]
        spaced = [(n, r) for n, r in word_rows]
        info["tables"] = [{"page": n, "rows": len(t), "columns": len(t[0])} for n, t in ruled[:20]]
        info["text_tables_pages"] = [n for n, _ in spaced]
        if not mode:
            mode = "tables" if (ruled or spaced) and info["text_pages"] else "text"
        info["suggested_mode"] = mode
        if mode == "tables" and strategy == "lines" and not ruled and spaced:
            info["suggested_strategy"] = "text"
        if info["scanned_pages"] and not info["text_pages"]:
            info["needs_ocr"] = True
            mode = "text"
            info["suggested_mode"] = "text"
        layout = Layout(mode=mode, strategy=strategy, pages=chosen, total_pages=total, header=header, ocr=ocr,
                        language=language, info=info)
        if mode == "tables":
            if strategy == "lines":
                _decide_ruled(layout, ruled)
            else:
                _decide_spaced(layout, spaced)
        return layout
    finally:
        pdf.close()


def _decide_ruled(layout: Layout, ruled: list[tuple[int, list[list[str]]]]) -> None:
    if not ruled:
        return
    weight: Counter = Counter()
    for _, table in ruled:
        weight[len(table[0])] += len(table)
    layout.width = weight.most_common(1)[0][0]
    first = next(table for _, table in ruled if len(table[0]) == layout.width)
    _decide_header(layout, first)


def _decide_spaced(layout: Layout, spaced: list[tuple[int, list[list[dict]]]]) -> None:
    rows = [cells for _, page_rows in spaced for cells in page_rows]
    layout.boundaries = find_boundaries(rows)
    layout.width = len(layout.boundaries) + 1
    if spaced:
        first = [_place(cells, layout.boundaries, layout.width) for cells in spaced[0][1]]
        _decide_header(layout, first)


def _decide_header(layout: Layout, table: list[list[str]]) -> None:
    first, rest = table[0], table[1:30]
    if layout.header == "yes" or (layout.header == "auto" and tabular.looks_like_header(first, rest)):
        layout.header_cells = list(first)


def _key(row: list[str]) -> tuple[str, ...]:
    return tuple(cell.casefold() for cell in row)


# ---------------------------------------------------------------- reading

def open_table(path: Path, layout: Layout, limits: Limits | None = None) -> tabular.Table:
    limits = limits or Limits.current()
    counts: Counter = Counter()
    notes: list[str] = []
    info = copy.deepcopy(layout.info)  # what reading finds is added to it; the layout stays as it was
    info.update({"mode": layout.mode, "strategy": layout.strategy, "header": layout.header_cells is not None})
    if layout.mode == "text":
        columns = ["page", "line", "text"]
        source = _text_rows(path, layout, limits, counts, notes, info)
    else:
        if layout.width < 2:
            hint = " Try the 'text alignment' method, or read it as text lines." if layout.strategy == "lines" else ""
            raise FileProblem("No table was found in the pages of this PDF." + hint, "missing")
        if layout.header_cells is not None:
            columns = tabular.unique_names(layout.header_cells)
        else:
            columns = tabular.unique_names([""] * layout.width)
        source = _table_rows(path, layout, limits, counts, notes, info)
    return tabular.Table(columns, source, info, counts, notes, close=source.close)


def _pages(pdf, layout: Layout, counts: Counter, info: dict) -> Iterator[tuple[int, object]]:
    for number in layout.pages:
        page = pdf.pages[number - 1]
        try:
            yield number, page
        finally:
            page.flush_cache()


def _table_rows(path: Path, layout: Layout, limits: Limits, counts: Counter, notes: list[str],
                info: dict) -> Iterator[list[str]]:
    pdf = _open(path)
    header_key = _key(layout.header_cells) if layout.header_cells is not None else None
    scanned: list[int] = []
    produced = 0
    try:
        for number, page in _pages(pdf, layout, counts, info):
            try:
                kind = _probe(page)
                if kind == "scan":
                    scanned.append(number)
                    continue
                if kind == "blank":
                    continue
                if layout.strategy == "lines":
                    tables = _ruled_tables(page)
                else:
                    tables = [[_place(cells, layout.boundaries, layout.width) for cells in _rows_of_cells(page)]]
            except FileProblem:
                raise
            except Exception:
                counts["bad_pages"] += 1
                info.setdefault("bad_pages", []).append(number)
                continue
            for table in tables:
                if not table or len(table[0]) != layout.width:
                    if table:
                        counts["other_tables"] += 1
                    continue
                for row in table:
                    if header_key is not None and _key(row) == header_key:
                        counts["repeated_headers"] += 1
                        continue
                    fitted = tabular.fit([tabular.limit_cell(cell, limits.cell_chars, counts) for cell in row],
                                         layout.width, counts)
                    if fitted is None:
                        continue
                    produced += 1
                    yield fitted
        if header_key is not None and counts["repeated_headers"]:
            counts["repeated_headers"] -= 1  # the first one is the header itself
        _finish_notes(counts, notes, scanned, layout)
        if not produced:
            if scanned:
                raise _scan_problem(layout)
            raise FileProblem("No table rows were found on the pages that were read. Try the other table method, or "
                              "read the PDF as text lines.", "missing")
    finally:
        pdf.close()


def _text_rows(path: Path, layout: Layout, limits: Limits, counts: Counter, notes: list[str],
               info: dict) -> Iterator[list[str]]:
    pdf = _open(path)
    scanned: list[int] = []
    produced = 0
    ocr_done = 0
    tesseract = None
    try:
        if layout.ocr and info.get("scanned_pages"):
            tesseract = ocr_ready(layout.language)
        for number, page in _pages(pdf, layout, counts, info):
            try:
                kind = _probe(page)
                if kind == "blank":
                    continue
                if kind == "scan":
                    scanned.append(number)
                    if layout.ocr:
                        if ocr_done >= limits.ocr_pages:
                            counts["ocr_skipped"] += 1
                            continue
                        tesseract = tesseract or ocr_ready(layout.language)
                        text = _ocr(page, number, tesseract, layout.language, limits)
                        ocr_done += 1
                        counts["ocr_pages"] += 1
                    else:
                        text = page.extract_text() or ""
                else:
                    text = page.extract_text() or ""
            except FileProblem:
                raise
            except Exception:
                counts["bad_pages"] += 1
                info.setdefault("bad_pages", []).append(number)
                continue
            line_number = 0
            for line in text.splitlines():
                line = _clean(line)
                if not line:
                    continue
                line_number += 1
                produced += 1
                yield [str(number), str(line_number), tabular.limit_cell(line, limits.cell_chars, counts)]
        _finish_notes(counts, notes, [n for n in scanned if not layout.ocr], layout)
        if not produced:
            if scanned and not layout.ocr:
                raise _scan_problem(layout)
            raise FileProblem("No text was found on the pages that were read.", "missing")
    finally:
        pdf.close()


def _finish_notes(counts: Counter, notes: list[str], scanned: list[int], layout: Layout) -> None:
    if scanned:
        shown = ", ".join(str(n) for n in scanned[:10]) + (" …" if len(scanned) > 10 else "")
        notes.append(f"{len(scanned)} page(s) are pictures with no text ({shown}) and were not read. "
                     "Turn on OCR to read them.")
    if counts["ocr_pages"]:
        notes.append(f"{counts['ocr_pages']} page(s) were read with OCR. OCR can misread letters and digits, so check "
                     "the values.")
    if counts["ocr_skipped"]:
        notes.append(f"OCR is limited to {config.MAX_OCR_PAGES} pages per run; {counts['ocr_skipped']} more scanned "
                     "page(s) were left out. Choose a page range, or raise MAX_OCR_PAGES in the .env file.")
    if counts["other_tables"]:
        notes.append(f"{counts['other_tables']} table(s) with a different number of columns were left out.")
    if counts["bad_pages"]:
        notes.append(f"{counts['bad_pages']} page(s) couldn't be read and were skipped.")
    if counts["repeated_headers"]:
        notes.append(f"{counts['repeated_headers']} repeated header row(s) were skipped.")


def _scan_problem(layout: Layout) -> FileProblem:
    return FileProblem("The pages of this PDF are pictures (a scan), so there is no text to read. Choose 'text lines', "
                       "turn on OCR, and make sure Tesseract is installed (see the OCR notes in the user guide).", "ocr")


# ---------------------------------------------------------------- OCR (optional)

def find_tesseract() -> str | None:
    """The Tesseract program: the TESSERACT_PATH setting if there is one, else the PATH, else the usual Windows places."""
    if config.TESSERACT_PATH:
        return config.TESSERACT_PATH if Path(config.TESSERACT_PATH).is_file() else None
    found = shutil.which("tesseract")
    if found:
        return found
    if os.name == "nt":
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.append(str(Path(local) / "Programs"))
        for root in roots:
            candidate = Path(root) / "Tesseract-OCR" / "tesseract.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          env=environment, creationflags=flags, stdin=subprocess.DEVNULL)


@lru_cache(maxsize=8)
def _languages(tesseract: str, stamp: float) -> tuple[str, ...]:
    result = _run([tesseract, "--list-langs"], 30)
    names = []
    for line in (result.stdout + "\n" + result.stderr).splitlines():
        line = line.strip()
        if line and not line.lower().startswith("list of") and re.fullmatch(r"[A-Za-z0-9_]+", line):
            names.append(line)
    return tuple(names)


def languages(tesseract: str) -> tuple[str, ...]:
    try:
        stamp = Path(tesseract).stat().st_mtime
    except OSError:
        stamp = 0.0
    try:
        return _languages(tesseract, stamp)
    except (OSError, subprocess.SubprocessError):
        return ()


def check_language(language: str) -> None:
    if not LANGUAGE.fullmatch(language or ""):
        raise FileProblem("The OCR language must be a Tesseract language code such as eng, ara or eng+ara.", "option")


def ocr_status() -> dict:
    """What the dashboard shows about OCR: is it available, and in which languages."""
    path = find_tesseract()
    if not path:
        if config.TESSERACT_PATH:
            reason = "The TESSERACT_PATH setting in the .env file points to a file that isn't there."
        else:
            reason = "Tesseract (the free OCR program) isn't installed, or ScrapeDesk can't find it."
        return {"available": False, "path": "", "reason": reason, "languages": []}
    found = [name for name in languages(path) if name != "osd"]
    if not found:
        return {"available": False, "path": path, "languages": [],
                "reason": "Tesseract is installed but didn't list any languages. Reinstall it with its language data."}
    return {"available": True, "path": path, "languages": found, "reason": ""}


def ocr_ready(language: str) -> str:
    """The Tesseract path, once it is certain that OCR can run in this language; else a plain explanation."""
    check_language(language)
    status = ocr_status()
    if not status["available"]:
        raise FileProblem(status["reason"] + " OCR needs it. Install Tesseract (it is free), or turn OCR off.", "ocr")
    missing = [name for name in language.split("+") if name not in status["languages"]]
    if missing:
        raise FileProblem(f"Tesseract has no language data for {', '.join(missing)}. It has: "
                          f"{', '.join(status['languages'])}. Install the language data (on Windows run the Tesseract "
                          "installer again and tick the language), or choose another language.", "ocr")
    return status["path"]


def _ocr(page, number: int, tesseract: str, language: str, limits: Limits) -> str:
    longest = max(page.width, page.height, 1.0)
    dpi = min(OCR_DPI, OCR_LONGEST_SIDE / longest * 72)
    picture = page.to_image(resolution=dpi).original
    folder = config.TEMP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix="ocr-") as work:
        target = Path(work) / "page.png"
        picture.convert("L").save(target)
        picture.close()
        try:
            result = _run([tesseract, str(target), "stdout", "-l", language, "--psm", "6",
                           "-c", "preserve_interword_spaces=1"], OCR_PAGE_SECONDS)
        except subprocess.TimeoutExpired as error:
            raise FileProblem(f"OCR took longer than {OCR_PAGE_SECONDS} seconds on page {number}, so it was stopped.",
                              "ocr") from error
        except OSError as error:
            raise FileProblem(f"Tesseract could not be started ({error.strerror or error}).", "ocr") from error
    if result.returncode != 0:
        raise FileProblem(f"Tesseract failed on page {number}.", "ocr")
    return result.stdout
