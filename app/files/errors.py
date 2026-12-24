"""One kind of problem for everything that can be wrong with a file. The message is written for the person who
chose the file and is shown as it is; `code` lets the dashboard and the tests tell the kinds apart."""

from __future__ import annotations


class FileProblem(Exception):
    """A file that can't be read, or that ScrapeDesk refuses to read.

    codes: unsafe (a trap: zip bomb, path trick, XML entity), too_large (a limit was reached), unsupported (a format
    ScrapeDesk doesn't read), damaged (the file is broken or isn't what it claims to be), password (needs a
    password), missing (nothing to read: no file, no data), option (a setting that doesn't fit the file),
    ocr (a scanned PDF that needs OCR, or OCR that isn't available), page (a web page, not a data file),
    network (the download failed), robots (the site's robots.txt asks programs not to fetch it)."""

    def __init__(self, message: str, code: str = "damaged"):
        super().__init__(message)
        self.message = message
        self.code = code

    def __str__(self) -> str:
        return self.message
