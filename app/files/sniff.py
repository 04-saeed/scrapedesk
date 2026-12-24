"""What kind of file this really is. The name and the server's Content-Type are hints; the first bytes decide."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

from app.files import safezip
from app.files.errors import FileProblem
from app.files.limits import Limits

LABELS = {
    "csv": "Delimited text (CSV, TSV or similar)", "xlsx": "Excel workbook (.xlsx)", "json": "JSON", "jsonl": "JSON Lines",
    "xml": "XML", "pdf": "PDF", "zip": "ZIP archive", "gzip": "gzip-compressed file", "html": "Web page",
    "xls": "Old Excel workbook (.xls)", "docx": "Word document", "pptx": "PowerPoint presentation",
    "ods": "OpenDocument spreadsheet", "ole": "Microsoft Office file", "archive": "Archive (rar, 7z, tar or similar)",
    "image": "Image", "unknown": "Unknown file type",
}
# Kinds ScrapeDesk reads. The others are recognised, so they can be explained instead of mis-read.
READABLE = {"csv", "xlsx", "json", "jsonl", "xml", "pdf", "zip", "gzip"}

UNSUPPORTED = {
    "xls": "Old Excel files (.xls) can't be read. Open the file in Excel, choose Save As, and save it as an Excel "
           "Workbook (.xlsx) or as CSV; then use that file.",
    "docx": "Word documents can't be read. If the data is in a table, copy it into Excel and save it as .xlsx or CSV.",
    "pptx": "PowerPoint files can't be read. Export the data as CSV or Excel instead.",
    "ods": "OpenDocument spreadsheets can't be read. Save the file as .xlsx or CSV from LibreOffice, then use that.",
    "ole": "This is an older Microsoft Office file, which can't be read. Save it as .xlsx or CSV first.",
    "archive": "Only ZIP archives can be opened. Unpack this one with a tool of your choice, or make a ZIP of the file.",
    "image": "This is a picture, not a data file.",
    "unknown": "ScrapeDesk doesn't recognise this file. It reads CSV, TSV, Excel (.xlsx), JSON, XML, PDF and ZIP files.",
}

_OTHER_BINARY = [(b"\x89PNG", "image"), (b"\xff\xd8\xff", "image"), (b"GIF8", "image"), (b"Rar!", "archive"),
                 (b"7z\xbc\xaf", "archive"), (b"BZh", "archive"), (b"\xfd7zXZ", "archive"), (b"MZ", "archive"),
                 (b"\x7fELF", "archive"), (b"RIFF", "image")]
_CONTENT_TYPES = {"text/csv": "csv", "text/tab-separated-values": "csv", "application/csv": "csv",
                  "application/json": "json", "application/geo+json": "json", "application/x-ndjson": "jsonl",
                  "text/xml": "xml", "application/xml": "xml", "application/pdf": "pdf", "application/zip": "zip",
                  "application/x-zip-compressed": "zip", "application/gzip": "gzip", "application/x-gzip": "gzip",
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
                  "application/vnd.ms-excel": "xls", "text/html": "html", "text/plain": "csv"}
_HTML_TAGS = {"html", "head", "body", "div", "table", "p", "span", "ul", "ol", "a", "script", "meta", "title", "!doctype"}


def _zip_kind(path: Path, limits: Limits) -> str:
    try:
        names = safezip.check_container(path, limits)
    except FileProblem:
        return "zip"  # the reason is given when the archive is opened
    wanted = set(names)
    if "xl/workbook.xml" in wanted:
        return "xlsx"
    if "word/document.xml" in wanted:
        return "docx"
    if "ppt/presentation.xml" in wanted:
        return "pptx"
    if "mimetype" in wanted:
        try:
            with zipfile.ZipFile(path) as archive:
                if archive.read("mimetype", pwd=None)[:80].startswith(b"application/vnd.oasis.opendocument"):
                    return "ods"
        except (zipfile.BadZipFile, KeyError, RuntimeError, OSError):
            pass
    return "zip"


def _text_kind(head: bytes) -> str:
    """json, jsonl, xml, html or csv for something that is text."""
    from app.files import text

    for mark, name in text._BOMS:
        if head.startswith(mark):
            text_head = head.decode(name, errors="replace")
            break
    else:
        if len(head) >= 8 and (head[1::2].count(0) >= len(head) // 4 or head[0::2].count(0) >= len(head) // 4):
            text_head = head.decode("utf-16-le" if head[1::2].count(0) > head[0::2].count(0) else "utf-16-be",
                                    errors="replace")
        elif b"\x00" in head[:4096]:
            return "unknown"
        else:
            text_head = head.decode("utf-8", errors="replace")
    stripped = text_head.lstrip("\ufeff \t\r\n")
    lowered = stripped[:300].lower()
    if lowered.startswith("<!doctype html") or lowered.startswith("<html"):
        return "html"
    if stripped.startswith("<"):
        root = re.search(r"<([A-Za-z!][\w:.!-]*)", re.sub(r"<(\?|!--)[\s\S]*?(\?>|-->)", "", stripped[:4000]))
        tag = root.group(1).lower() if root else ""
        return "html" if tag in _HTML_TAGS else "xml"
    if stripped.startswith(("{", "[")):
        lines = [line for line in stripped.splitlines()[:6] if line.strip()]
        complete = 0
        for line in lines:
            try:
                value = json.loads(line)
            except ValueError:
                break
            complete += isinstance(value, (dict, list))
        return "jsonl" if complete >= 2 and complete == len(lines) else "json"
    printable = sum(ch.isprintable() or ch in "\t\r\n" for ch in stripped[:4000])
    return "csv" if not stripped or printable / max(len(stripped[:4000]), 1) > 0.85 else "unknown"


def sniff(path: Path, name: str = "", content_type: str = "", limits: Limits | None = None) -> str:
    """The kind of the file at `path`: one of LABELS."""
    limits = limits or Limits.current()
    with open(path, "rb") as handle:
        head = handle.read(64 * 1024)
    if not head:
        raise FileProblem("The file is empty.", "missing")
    if b"%PDF-" in head[:1024]:
        return "pdf"
    if head[:2] == b"\x1f\x8b":
        return "gzip"
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"):
        return _zip_kind(path, limits)
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "xls" if name.lower().endswith(".xls") else "ole"
    for magic, kind in _OTHER_BINARY:
        if head.startswith(magic) and not (magic == b"MZ" and name.lower().endswith((".csv", ".txt"))):
            return kind
    kind = _text_kind(head)
    if kind == "unknown":
        hinted = _CONTENT_TYPES.get(content_type.split(";")[0].strip().lower())
        return hinted if hinted in ("xls",) else "unknown"
    return kind
