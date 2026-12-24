"""What reading a file may cost. The defaults come from app/config.py (and from the .env file); they are read
when `Limits.current()` is called, not when this module is imported, so a test can change them."""

from __future__ import annotations

from dataclasses import dataclass

from app import config

MEGABYTE = 1024 * 1024
RATIO_FLOOR = 32 * MEGABYTE  # a file smaller than this can't hurt, however well it compresses


def megabytes(size: int) -> str:
    return f"{size / MEGABYTE:,.0f} MB" if size >= MEGABYTE else f"{size / 1024:,.0f} KB"


@dataclass(frozen=True)
class Limits:
    upload_bytes: int = 300 * MEGABYTE  # a file the person uploaded
    download_bytes: int = 500 * MEGABYTE  # a file taken from a web address
    unpacked_bytes: int = 1024 * MEGABYTE  # one file taken out of a ZIP or .gz
    archive_members: int = 5000
    ratio: int = 250  # how many times bigger than its packed size a file may be (once it is big enough to matter)
    rows: int = 1_000_000
    memory_bytes: int = 1536 * MEGABYTE
    seconds: int = 3600
    pdf_pages: int = 500
    ocr_pages: int = 50
    json_bytes: int = 64 * MEGABYTE  # the biggest JSON document that is read whole
    cell_chars: int = 100_000  # a cell longer than this is cut
    preview_bytes: int = 8 * MEGABYTE  # how much of a text file a preview reads
    preview_rows: int = 50

    @classmethod
    def current(cls) -> "Limits":
        return cls(upload_bytes=int(config.MAX_UPLOAD_MB * MEGABYTE), download_bytes=int(config.MAX_DOWNLOAD_MB * MEGABYTE),
                   unpacked_bytes=int(config.MAX_UNPACKED_MB * MEGABYTE),
                   archive_members=config.MAX_ARCHIVE_MEMBERS, ratio=config.MAX_COMPRESSION_RATIO,
                   rows=config.MAX_IMPORT_ROWS, memory_bytes=int(config.MAX_IMPORT_MEMORY_MB * MEGABYTE),
                   seconds=config.MAX_IMPORT_SECONDS, pdf_pages=config.MAX_PDF_PAGES, ocr_pages=config.MAX_OCR_PAGES,
                   json_bytes=int(config.MAX_JSON_MB * MEGABYTE))
