"""What every reader hands on: a table with named columns and text values.

All values are text, whatever the file format. A ZIP code stays "00501", a phone number keeps its leading zero, and
an export to CSV or Excel never has to guess. The dashboard sorts a column as numbers when it asks to.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from app.files.errors import FileProblem

MAX_NAME = 60
MAX_COLUMNS = 1000
RESERVED = {"source_url", "scraped_at"}  # ScrapeDesk adds these two columns to every row itself
NUMBER = re.compile(r"[+-]?\s*[$€£]?\s*(\d[\d,]*(\.\d+)?|\.\d+)\s*%?")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufeff]")


def clean_name(raw) -> str:
    """A column name from a header cell: one line, no control characters, not too long."""
    name = _CONTROL.sub("", "" if raw is None else str(raw))
    return re.sub(r"\s+", " ", name).strip()[:MAX_NAME].strip()


def unique_names(raw: Iterable) -> list[str]:
    """Names for columns, from the header cells of a file: blanks become column_3, repeats become name_2, and the
    two names ScrapeDesk keeps for itself are changed."""
    names: list[str] = []
    taken: set[str] = set()
    for position, cell in enumerate(raw, start=1):
        name = clean_name(cell) or f"column_{position}"
        if name in RESERVED:
            name += "_value"
        candidate, number = name, 2
        while candidate in taken:
            suffix = f"_{number}"
            candidate, number = name[: MAX_NAME - len(suffix)] + suffix, number + 1
        taken.add(candidate)
        names.append(candidate)
    return names


def is_number(text: str) -> bool:
    return bool(NUMBER.fullmatch(text.strip())) if text else False


def parse_number(text: str) -> float | None:
    """A number written the way spreadsheets show it: 1,234.50  $12  45%  -3. None if it isn't one."""
    if not text or not NUMBER.fullmatch(text.strip()):
        return None
    cleaned = re.sub(r"[\s,$€£%]", "", text)
    try:
        return float(cleaned)
    except ValueError:
        return None


def cell_text(value) -> str:
    """Any value a reader meets, as text."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else format(value, ".15g")
    return value if isinstance(value, str) else str(value)


def column_kind(values: Iterable[str]) -> str:
    """number, date or text (or empty) for a column, judged from a sample of its values."""
    seen = [value.strip() for value in values if value and value.strip()]
    if not seen:
        return "empty"
    if all(is_number(value) for value in seen):
        return "number"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?|\d{1,2}/\d{1,2}/\d{2,4}", value) for value in seen):
        return "date"
    return "text"


@dataclass
class Table:
    """Named columns and the rows to go with them.

    `rows` is an iterator that reads the file as it is used (nothing is held in memory). Readers count what they
    repair or skip in `counts` while rows are read, so read the counts after the rows."""

    columns: list[str]
    source: Iterator[list[str]]
    info: dict = field(default_factory=dict)
    counts: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)
    close: object = None  # called when the person stops reading before the end
    problem: str = ""  # set by sample(): the file stopped being readable after some rows

    def rows(self) -> Iterator[list[str]]:
        try:
            yield from self.source
        finally:
            if self.close:
                self.close()

    def sample(self, count: int) -> list[list[str]]:
        """The first rows. A file that breaks after some good rows still gives those rows (and says what went wrong in
        `problem`); one that breaks before the first row is the caller's error."""
        found: list[list[str]] = []
        try:
            for row in self.rows():
                found.append(row)
                if len(found) >= count:
                    break
        except FileProblem as problem:
            if not found:
                raise
            self.problem = problem.message
        return found


def fit(row: list[str], width: int, counts: Counter, joiner: str = ",") -> list[str] | None:
    """A row made exactly `width` cells wide (None if it has nothing in it). Too short: padded. Too long: cells past
    the end that are empty are dropped; if they hold something, they go back into the last cell, which is what
    happened when an unquoted separator was typed inside it."""
    if len(row) > width:
        extra = row[width:]
        if any(cell.strip() for cell in extra):
            row = row[: width - 1] + [joiner.join(row[width - 1:])]
            counts["repaired"] += 1
        else:
            row = row[:width]
    elif len(row) < width:
        if row and any(cell.strip() for cell in row):
            counts["padded"] += 1
        row = row + [""] * (width - len(row))
    if not any(cell.strip() for cell in row):
        counts["blank"] += 1
        return None
    return row


def limit_cell(text: str, limit: int, counts: Counter) -> str:
    if len(text) > limit:
        counts["cut_cells"] += 1
        return text[:limit]
    if text[:1] in ("=", "+", "-", "@") and not is_number(text):
        counts["formula_like"] += 1
    return text


def _filled(record: list[str]) -> int:
    return sum(1 for cell in record if cell.strip())


def find_header_row(records: list[list[str]]) -> int:
    """Index of the first record that looks like the table's own first row, after any title lines above it."""
    if not records:
        return 0
    common = Counter(len(record) for record in records).most_common(1)[0][0]
    need = 1 if common == 1 else max(2, math.ceil(common / 2))
    for index, record in enumerate(records[:30]):
        if len(record) == common and _filled(record) >= need:
            return index
    return 0


def looks_like_header(first: list[str], rest: list[list[str]]) -> bool:
    """Is the first row the column names? Names are words; data rows have numbers where the names have words."""
    cells = [cell.strip() for cell in first]
    filled = [cell for cell in cells if cell]
    if not filled or len(filled) * 2 < len(cells):
        return False
    for position, cell in enumerate(cells):  # a word on top of a column of numbers or dates: a name
        below = [row[position].strip() for row in rest if position < len(row) and row[position].strip()]
        if cell and not is_number(cell) and len(below) >= 2 and \
                sum(column_kind([value]) in ("number", "date") for value in below) >= 0.7 * len(below):
            return True
    numbers = sum(is_number(cell) for cell in filled)
    return numbers * 2 < len(filled)
