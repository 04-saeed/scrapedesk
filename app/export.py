"""Export rows as CSV, Excel or JSON.

Scraped text is untrusted: a value such as "=HYPERLINK(...)" must not become a
live formula when the file is opened in a spreadsheet.
"""

import csv
import io
import json
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

PLAIN_NUMBER = re.compile(r"[+-]?\d[\d,]*(\.\d+)?%?")


def safe_text(value: str) -> str:
    if value.startswith(("=", "+", "-", "@", "\t", "\r")) and not PLAIN_NUMBER.fullmatch(value):
        return "'" + value
    return value


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([safe_text(c) for c in columns])
    for row in rows:
        writer.writerow([safe_text(str(row.get(c, ""))) for c in columns])
    return buffer.getvalue().encode("utf-8-sig")  # the BOM makes Excel read Arabic correctly


def to_json(rows: list[dict]) -> bytes:
    return json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")


def to_xlsx(rows: list[dict], columns: list[str]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Data"
    for row_number, values in enumerate([columns] + [[r.get(c, "") for c in columns] for r in rows], start=1):
        for column_number, value in enumerate(values, start=1):
            cell = sheet.cell(row_number, column_number)
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", str(value))[:32_000]
            cell.data_type = "s"  # always text, never a formula
    for number, name in enumerate(columns, start=1):
        header = sheet.cell(1, number)
        header.font = Font(bold=True, color="FFFFFF")
        header.fill = PatternFill("solid", fgColor="1F4E46")
        longest = max([len(name)] + [len(str(r.get(name, ""))) for r in rows[:200]])
        sheet.column_dimensions[get_column_letter(number)].width = min(max(longest + 3, 10), 60)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
