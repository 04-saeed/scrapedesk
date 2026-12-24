"""Excel workbooks (.xlsx, .xlsm), read a row at a time.

Formulas are never run: a cell is read as the value Excel last saved for it, and a cell that was typed in as a formula
is only ever text. The workbook is opened read-only (rows are streamed, not loaded), its XML is parsed with defusedxml
when that is installed (it is a requirement of ScrapeDesk), and what the file *claims* about its own size is ignored:
a sheet that says it has a million rows and sixteen thousand columns would otherwise be padded out to all of them.
"""

from __future__ import annotations

import datetime
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.files import safezip, tabular
from app.files.errors import FileProblem
from app.files.limits import Limits

SAMPLE_ROWS = 100
EXCEL_MAX_ROWS = 1_048_576


@dataclass
class Sheet:
    name: str
    state: str  # visible, hidden or veryHidden
    rows_hint: int | None  # what the sheet says about itself: only a hint
    columns_hint: int | None

    @property
    def hidden(self) -> bool:
        return self.state != "visible"


def excel_text(value) -> str:
    """A cell value as text. Dates come out as 2024-03-05 (and 2024-03-05 14:30:00 when they have a time)."""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat() if value.time() == datetime.time(0) else value.replace(microsecond=0).isoformat(" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return tabular.cell_text(value)


def problem_from(error: BaseException) -> FileProblem:
    """The one clear message for whatever openpyxl, zipfile or the XML parsers raised."""
    name = type(error).__name__
    cause, chain = error, []
    while cause is not None and cause not in chain:  # openpyxl wraps what the XML parser said
        chain.append(cause)
        cause = cause.__cause__ or cause.__context__
    if any(type(item).__name__ in ("EntitiesForbidden", "DTDForbidden", "ExternalReferenceForbidden") for item in chain):
        return FileProblem("This workbook contains XML entity definitions, which are used to attack programs that read "
                           "them. ScrapeDesk did not read it.", "unsafe")
    return FileProblem(f"This Excel file can't be read ({name}: {error}). It may be damaged, or not a real .xlsx "
                       "file.", "damaged")


class _Book:
    """An opened workbook together with the file it is read from; closing it closes both."""

    def __init__(self, workbook, handle):
        self.workbook = workbook
        self.handle = handle

    @property
    def sheetnames(self) -> list[str]:
        return self.workbook.sheetnames

    def __getitem__(self, name: str):
        return self.workbook[name]

    def close(self) -> None:
        try:
            self.workbook.close()
        finally:
            self.handle.close()


def _open(path: Path, limits: Limits) -> _Book:
    safezip.check_container(path, limits)
    try:
        from openpyxl import load_workbook

        # The file is handed over open, not by name: openpyxl judges a *name* by its ending (.xlsx, .xlsm...) and
        # refuses anything else, but ScrapeDesk keeps uploads under an id with no ending, and a workbook inside a ZIP
        # is unpacked under a name of ScrapeDesk's own. What the file is was already decided from its content.
        handle = open(path, "rb")  # noqa: SIM115 - kept open for as long as rows are being read; _Book closes it
    except OSError as error:
        raise FileProblem(f"The file can't be opened: {error.strerror or error}.", "missing") from error
    try:
        return _Book(load_workbook(handle, read_only=True, data_only=True, keep_links=False), handle)
    except BaseException as error:
        handle.close()
        if isinstance(error, FileProblem):
            raise
        if not isinstance(error, Exception):
            raise  # KeyboardInterrupt and the like are not a damaged file
        raise problem_from(error) from error  # openpyxl and the XML parsers raise many kinds; one clear message


def list_sheets(path: Path, limits: Limits | None = None) -> list[Sheet]:
    limits = limits or Limits.current()
    book = _open(path, limits)
    try:
        sheets = []
        for name in book.sheetnames:
            sheet = book[name]
            rows = getattr(sheet, "max_row", None)
            columns = getattr(sheet, "max_column", None)
            usable = isinstance(rows, int) and 0 < rows < EXCEL_MAX_ROWS
            sheets.append(Sheet(name, getattr(sheet, "sheet_state", "visible"), rows if usable else None,
                                columns if isinstance(columns, int) and 0 < columns < 16_384 else None))
        return sheets
    finally:
        book.close()


def default_sheet(sheets: list[Sheet]) -> str:
    return next((sheet.name for sheet in sheets if not sheet.hidden), sheets[0].name if sheets else "")


def open_table(path: Path, sheet: str = "", header: str = "auto", skip: int | None = None,
               limits: Limits | None = None) -> tabular.Table:
    limits = limits or Limits.current()
    book = _open(path, limits)
    names = book.sheetnames
    if not names:
        book.close()
        raise FileProblem("This workbook has no sheets.", "missing")
    chosen = sheet or default_sheet([Sheet(name, getattr(book[name], "sheet_state", "visible"), None, None)
                                     for name in names])
    if chosen not in names:
        book.close()
        raise FileProblem(f"The workbook has no sheet called '{chosen}'. Its sheets are: {', '.join(names)}.", "option")
    worksheet = book[chosen]
    worksheet.reset_dimensions()  # ignore what the sheet says about its size
    counts: Counter = Counter()
    source = worksheet.iter_rows(values_only=True)

    def next_row() -> list[str] | None:
        try:
            for values in source:
                row = [excel_text(value) for value in values]
                while row and not row[-1].strip():
                    row.pop()  # trailing empty cells carry no information
                if row:
                    return row
        except FileProblem:
            raise
        except Exception as error:  # the sheet's XML is parsed as it is read, so a bad file shows up here
            raise problem_from(error) from error
        return None

    try:
        head: list[list[str]] = []
        while len(head) < SAMPLE_ROWS and (row := next_row()) is not None:
            head.append(row)
        if not head:
            raise FileProblem(f"The sheet '{chosen}' has no data in it.", "missing")
        width = min(max(len(row) for row in head), tabular.MAX_COLUMNS)
        padded = [row + [""] * (width - len(row)) for row in head]
        start = skip if skip is not None else tabular.find_header_row(padded)
        start = min(start, len(padded) - 1)
        has_header = {"yes": True, "no": False}.get(header)
        if has_header is None:
            has_header = tabular.looks_like_header(padded[start], padded[start + 1:start + 30])
        names_row = padded[start]
        if has_header:
            columns = tabular.unique_names(names_row)
            first_data = start + 1
        else:
            columns = [f"column_{n}" for n in range(1, width + 1)]
            first_data = start
    except BaseException:
        book.close()
        raise

    def rows():
        try:
            pending = head[first_data:]
            for row in pending:
                fitted = tabular.fit(row[: tabular.MAX_COLUMNS], len(columns), counts)
                if fitted is not None:
                    yield [tabular.limit_cell(cell, limits.cell_chars, counts) for cell in fitted]
            while (row := next_row()) is not None:
                fitted = tabular.fit(row[: tabular.MAX_COLUMNS], len(columns), counts)
                if fitted is not None:
                    yield [tabular.limit_cell(cell, limits.cell_chars, counts) for cell in fitted]
        finally:
            book.close()

    info = {"sheet": chosen, "header": has_header, "skip_rows": start}
    return tabular.Table(columns, rows(), info, counts, close=book.close)
