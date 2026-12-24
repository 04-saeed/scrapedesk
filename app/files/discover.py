"""A web page that offers data files to download: find the links, so the person can pick one.

The address of a "download page" gives HTML, not data. Looking through it for the files it offers (links to .csv, .xlsx,
.json ... files, JSON-LD "Dataset" descriptions, "Download CSV" buttons) lets the person choose a file instead of
being told to hunt for the link. Nothing is fetched here: the chosen address is downloaded later like any other, with
every safety check.
"""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from parsel import Selector

MAX_HTML = 5 * 1024 * 1024
MAX_LINKS = 60
MAX_LABEL = 120
EXTENSIONS = {".csv": "csv", ".tsv": "csv", ".xlsx": "xlsx", ".xls": "xls", ".json": "json", ".geojson": "json",
              ".jsonl": "jsonl", ".ndjson": "jsonl", ".xml": "xml", ".zip": "zip", ".gz": "gzip", ".pdf": "pdf"}
MIME = {"text/csv": "csv", "application/json": "json", "application/geo+json": "json", "application/xml": "xml",
        "text/xml": "xml", "application/pdf": "pdf", "application/zip": "zip",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
        "application/vnd.ms-excel": "xls", "text/tab-separated-values": "csv", "application/x-ndjson": "jsonl"}
WORDS = {"csv": "csv", "excel": "xlsx", "xlsx": "xlsx", "json": "json", "xml": "xml", "pdf": "pdf", "zip": "zip",
         "spreadsheet": "xlsx"}
DOWNLOAD_TEXT = re.compile(r"\b(download|export)\b", re.IGNORECASE)


def _label(text: str) -> str:
    return " ".join((text or "").split())[:MAX_LABEL]


def _kind_from_address(address: str) -> str:
    return EXTENSIONS.get(PurePosixPath(unquote(urlsplit(address).path).lower()).suffix, "")


def _kind_from_words(text: str) -> str:
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in WORDS:
            return WORDS[word]
    return ""


def _datasets(data, depth: int = 0):
    if depth > 6:
        return
    if isinstance(data, list):
        for item in data:
            yield from _datasets(item, depth + 1)
    elif isinstance(data, dict):
        kinds = data.get("@type")
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if "Dataset" in kinds:
            yield data
        for key in ("@graph", "mainEntity", "dataset", "hasPart"):
            if key in data:
                yield from _datasets(data[key], depth + 1)


def _as_list(value):
    return value if isinstance(value, list) else ([] if value is None else [value])


def _add(found: dict, address: str, base: str, label: str, kind: str, source: str) -> None:
    if len(found) >= MAX_LINKS or not isinstance(address, str) or not address.strip():
        return
    full = urldefrag(urljoin(base, address.strip())).url  # a #fragment is never sent to the server
    if urlsplit(full).scheme not in ("http", "https") or full in found or full == urldefrag(base).url:
        return  # not a web address, already listed, or the page itself (a "#top" link)
    found[full] = {"url": full, "label": _label(label) or PurePosixPath(urlsplit(full).path).name or full,
                   "kind": kind or _kind_from_address(full), "source": source}


def find_data_links(html: str, base_url: str) -> list[dict]:
    """[{url, label, kind, source}] for the data files a page offers; kind is "" when only the download starts will tell."""
    selector = Selector(text=html[:MAX_HTML])
    found: dict[str, dict] = {}
    for block in selector.css('script[type="application/ld+json"]::text').getall():
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for dataset in _datasets(data):
            for part in _as_list(dataset.get("distribution")):
                if not isinstance(part, dict):
                    continue
                format_ = str(part.get("encodingFormat", "")).lower()
                kind = MIME.get(format_.split(";")[0].strip(), "") or _kind_from_words(format_)
                _add(found, part.get("contentUrl") or part.get("url"), base_url,
                     str(part.get("name") or dataset.get("name") or ""), kind, "dataset description")
    for link in selector.css("link[rel~=alternate][href]"):
        kind = MIME.get(link.attrib.get("type", "").split(";")[0].strip().lower(), "")
        if kind:
            _add(found, link.attrib["href"], base_url, link.attrib.get("title", ""), kind, "alternate version")
    for anchor in selector.css("a[href]"):
        address = anchor.attrib["href"]
        text = _label(" ".join(anchor.css("*::text").getall()))
        kind = _kind_from_address(address)
        explicit = "download" in anchor.attrib or bool(DOWNLOAD_TEXT.search(text))
        if kind or explicit:
            _add(found, address, base_url, text or anchor.attrib.get("title", ""),
                 kind or _kind_from_words(text + " " + anchor.attrib.get("download", "")), "link")
    return list(found.values())
