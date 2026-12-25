"""Single-pass exports for CSV, Excel, JSON, JSON Lines, XML and SQLite.

Scraped text is untrusted: a value such as "=HYPERLINK(...)" must not become a
live formula when the file is opened in a spreadsheet.
"""

import csv
import io
import json
import re
import sqlite3
from itertools import islice, chain
from typing import Literal
from urllib.parse import urlsplit
from xml.sax.saxutils import escape, quoteattr

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

PLAIN_NUMBER = re.compile(r"[+-]?\d[\d,]*(\.\d+)?%?")


def safe_text(value: str) -> str:
    if (value.startswith(("\t", "\r", "\n")) or
            value.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))) and not PLAIN_NUMBER.fullmatch(value):
        return "'" + value
    return value


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([safe_text(c) for c in columns])
    for row in rows:
        writer.writerow([safe_text(str(row.get(c, ""))) for c in columns])
    return buffer.getvalue().encode("utf-8-sig")  # the BOM makes Excel read Arabic correctly


Format = Literal["csv", "xlsx", "json", "jsonl", "xml", "sqlite"]
MEDIA = {"csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "json": "application/json", "jsonl": "application/x-ndjson", "xml": "application/xml",
         "sqlite": "application/vnd.sqlite3"}
SHEET_ROWS = 1_048_576


def configuration(settings):
    """Allowlist reusable rules. Never serialize the entire stored configuration."""
    from app import redact
    allowed = ("name mode item_selector fields next_selector next_button_selector html_page_param html_page_step "
               "load_more_selector max_pages max_items max_runtime_seconds delay key_field "
               "detail_link_selector detail_fields detail_depth detail_next_selector max_detail_pages "
               "api_item_path api_fields api_pagination api_page_param api_page_size api_cursor_path "
               "api_continue_path api_source api_method api_page_in browser scroll_times").split()
    result = {key: settings[key] for key in allowed if key in settings}
    parts = urlsplit(settings["start_url"])
    result["start_url"] = f"{parts.scheme}://{parts.netloc.rsplit('@', 1)[-1]}" + (
        "/" if settings.get("profile_id") else parts.path)
    result["obey_robots"] = True
    return redact.redact_data(result)


def write_file(path, rows, columns: list[str], kind: Format):
    """Consume a single-pass iterator. The caller owns the private output directory."""
    def projected():
        for row in rows:
            yield {key: row.get(key, "") for key in columns}

    if kind == "xlsx":
        write_workbook(path, projected(), columns)
        return
    if kind == "sqlite":
        # Fixed SQL schema supports arbitrary untrusted names, even case-only differences.
        connection = sqlite3.connect(path)
        try:
            with connection:
                connection.execute("CREATE TABLE records(id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
                connection.execute("CREATE TABLE columns(position INTEGER PRIMARY KEY, name TEXT NOT NULL)")
                connection.executemany("INSERT INTO columns VALUES (?,?)", enumerate(columns))
                connection.executemany("INSERT INTO records(data) VALUES (?)",
                                       ((json.dumps(r, ensure_ascii=False),) for r in projected()))
        finally:
            connection.close()
        return
    with open(path, "w", encoding="utf-8-sig" if kind == "csv" else "utf-8", newline="") as out:
        if kind == "csv":
            writer = csv.writer(out)
            writer.writerow([safe_text(c) for c in columns])
            for row in projected():
                writer.writerow([safe_text(str(v)) for v in row.values()])
        elif kind == "xml":
            out.write('<?xml version="1.0" encoding="UTF-8"?>\n<records>\n')
            for row in projected():
                out.write("<record>")
                for key, value in row.items():
                    name = quoteattr(xml_text(key))
                    out.write(f"<field name={name}>{escape(xml_text(str(value)))}</field>")
                out.write("</record>\n")
            out.write("</records>")
        else:
            if kind == "json":
                out.write("[")
            for index, row in enumerate(projected()):
                if index and kind == "json":
                    out.write(",")
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
            if kind == "json":
                out.write("]")


def xml_text(value):
    return ILLEGAL_CHARACTERS_RE.sub("", value).replace("\ufffe", "").replace("\uffff", "")


def write_workbook(path, rows, columns):
    book = Workbook(write_only=True)
    sample = list(islice(rows, 200))
    widths = [min(60, max([10, len(key) + 3] + [len(str(row[key])) + 3 for row in sample]))
              for key in columns]

    def cell(sheet, value, header=False):
        item = WriteOnlyCell(sheet, value=xml_text(str(value))[:32_000])
        item.data_type = "s"
        if header:
            item.font = Font(bold=True, color="FFFFFF")
            item.fill = PatternFill("solid", fgColor="1F4E46")
        return item

    def start():
        sheet = book.create_sheet("Data" if not book.worksheets else f"Data {len(book.worksheets) + 1}")
        sheet.freeze_panes = "A2"
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.append([cell(sheet, c, True) for c in columns])
        return sheet

    sheet, count = start(), 1
    last = get_column_letter(len(columns))
    for row in chain(sample, rows):
        if count == SHEET_ROWS:
            sheet.auto_filter.ref = f"A1:{last}{count}"
            sheet.close()
            sheet, count = start(), 1
        sheet.append([cell(sheet, v) for v in row.values()])
        count += 1
    sheet.auto_filter.ref = f"A1:{last}{count}"
    book.save(path)


def to_json(rows: list[dict]) -> bytes:
    return json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")


def to_xlsx(rows: list[dict], columns: list[str]) -> bytes:
    buffer = io.BytesIO()
    write_file(buffer, iter(rows), columns, "xlsx")
    return buffer.getvalue()
