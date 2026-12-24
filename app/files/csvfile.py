"""CSV, TSV and other delimited text: detect how it is written, then read it a row at a time."""

from __future__ import annotations

import csv
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.files import tabular, text
from app.files.errors import FileProblem
from app.files.limits import Limits

CANDIDATES = [",", "\t", ";", "|"]  # in the order they win a tie
NAMES = {",": "comma", "\t": "tab", ";": "semicolon", "|": "pipe"}
SAMPLE_RECORDS = 200
FIELD_LIMIT = 10_000_000  # a cell longer than this is not a cell: the quotes are broken or this isn't a CSV file
csv.field_size_limit(FIELD_LIMIT)


@dataclass
class Layout:
    encoding: text.Encoding
    delimiter: str
    skip: int  # records before the header (a title, a note)
    header: bool
    width: int  # columns in the table
    skip_was_found: bool = False  # the skip was found by looking at the file, not chosen


def _records(sample: str, delimiter: str, limit: int = SAMPLE_RECORDS) -> list[list[str]]:
    found: list[list[str]] = []
    try:
        for record in csv.reader(sample.splitlines(keepends=True), delimiter=delimiter):
            if record:
                found.append(record)
            if len(found) >= limit:
                break
    except csv.Error:
        pass
    return found


def detect_delimiter(sample: str) -> str:
    """The separator that splits the sample's records into the same number of cells, record after record."""
    best, best_score = ",", 0.0
    for position, candidate in enumerate(CANDIDATES):
        counts = [len(record) for record in _records(sample, candidate)]
        if not counts:
            continue
        common, times = Counter(counts).most_common(1)[0]
        score = (times / len(counts)) * (1 + math.log(common, 10)) if common > 1 else 0.0
        if score > best_score + 1e-9:
            best, best_score = candidate, score
    return best


def analyze(path: Path, encoding: str = "", delimiter: str = "", header: str = "auto", skip: int | None = None) -> Layout:
    """How this file is laid out. Anything the person chose is used as chosen; the rest is found by looking."""
    found = text.chosen(encoding) if encoding else text.detect(path)
    sample = text.read_sample(path, found)
    if "\x00" in sample[:4096]:
        raise FileProblem("This file has binary data in it and isn't a text table. If it is UTF-16 text, choose "
                          "UTF-16 as the encoding.", "damaged")
    if delimiter:
        if delimiter not in CANDIDATES and len(delimiter) != 1:
            raise FileProblem("The separator must be a single character, for example a comma or a tab.", "option")
        separator = delimiter
    else:
        separator = detect_delimiter(sample)
    records = _records(sample, separator)
    if not records:
        raise FileProblem("The file has no rows in it.", "missing")
    start = skip if skip is not None else tabular.find_header_row(records)
    start = min(start, len(records) - 1)
    first, rest = records[start], records[start + 1:start + 30]
    has_header = {"yes": True, "no": False}.get(header, None)
    if has_header is None:
        has_header = tabular.looks_like_header(first, rest)
    common = Counter(len(record) for record in records[start:start + 60]).most_common(1)[0][0]
    return Layout(found, separator, start, has_header, max(len(first), common), skip_was_found=skip is None and start > 0)


def estimate_rows(path: Path, layout: Layout) -> int:
    """About how many rows there are: the lines in the file, less the title lines and the header."""
    lines = 0
    last = b"\n"
    with open(path, "rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            lines += block.count(b"\n")
            last = block[-1:]
    if last != b"\n":
        lines += 1
    return max(lines - layout.skip - (1 if layout.header else 0), 0)


def open_table(path: Path, layout: Layout, limits: Limits | None = None) -> tabular.Table:
    limits = limits or Limits.current()
    handle = text.open_text(path, layout.encoding)
    reader = csv.reader(handle, delimiter=layout.delimiter)
    counts: Counter = Counter()

    def read():
        return next(reader)

    try:
        for _ in range(layout.skip):
            try:
                read()
            except StopIteration:
                break
        names: list[str] = []
        first_data: list[str] | None = None
        while True:
            try:
                record = read()
            except StopIteration:
                handle.close()
                raise FileProblem("The file has no rows in it.", "missing") from None
            except csv.Error as error:
                handle.close()
                raise _csv_problem(error) from None
            if record and any(cell.strip() for cell in record):
                break
        record = [cell.lstrip("\ufeff") if position == 0 else cell for position, cell in enumerate(record)]
        width = max(layout.width, len(record))
        if width > tabular.MAX_COLUMNS:
            handle.close()
            raise FileProblem(f"The file has {width:,} columns. ScrapeDesk reads up to {tabular.MAX_COLUMNS:,}: this is "
                              "probably not a table, or the separator is wrong.", "damaged")
        if layout.header:
            names = tabular.unique_names(record + [""] * (width - len(record)))
        else:
            names = [f"column_{n}" for n in range(1, width + 1)]
            first_data = record
    except BaseException:
        handle.close()
        raise

    def rows():
        try:
            if first_data is not None:
                fitted = tabular.fit(first_data, len(names), counts, layout.delimiter)
                if fitted is not None:
                    yield [tabular.limit_cell(cell, limits.cell_chars, counts) for cell in fitted]
            while True:
                try:
                    record = next(reader)
                except StopIteration:
                    return
                except csv.Error as error:
                    raise _csv_problem(error) from None
                if not record:
                    continue
                fitted = tabular.fit(record, len(names), counts, layout.delimiter)
                if fitted is not None:
                    yield [tabular.limit_cell(cell, limits.cell_chars, counts) for cell in fitted]
        finally:
            handle.close()

    info = {"encoding": layout.encoding.name, "encoding_label": layout.encoding.label,
            "delimiter": layout.delimiter, "delimiter_name": NAMES.get(layout.delimiter, layout.delimiter),
            "header": layout.header, "skip_rows": layout.skip}
    return tabular.Table(names, rows(), info, counts, close=handle.close)


def _csv_problem(error: csv.Error) -> FileProblem:
    if "field larger than field limit" in str(error):
        return FileProblem("A single cell in this file is longer than 10 million characters, so the quotes in the file "
                           "are probably broken or this isn't a delimited text file.", "damaged")
    return FileProblem(f"The file can't be read as delimited text: {error}", "damaged")
