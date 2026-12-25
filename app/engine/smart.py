"""Smart Mode: look at a URL once, decide which engine should scrape it, and say why.

Detection only. A blocked or CAPTCHA'd response is reported as blocked regardless of
mode - Smart Mode never retries with a different engine to get past one. That check
always runs first, before any other classification.

Four engines can be named: "http" (Fast), "browser", "api" (JSON) and "file" (Data file mode, which reads
CSV, Excel, JSON, XML, ZIP and PDF files, and lists the files that a download page links to).
"""

import json
from dataclasses import dataclass
from urllib.parse import urlsplit

from parsel import Selector

from app.engine import api_extract
from app.engine.detect import detect
from app.engine.extract import has_empty_component, looks_js_rendered, looks_like_challenge

FILE_EXTENSIONS = (".csv", ".tsv", ".xlsx", ".xls", ".xml", ".zip", ".pdf")
FILE_CONTENT_TYPES = (
    "application/pdf", "application/zip", "application/x-zip-compressed",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel", "text/csv", "text/tab-separated-values", "application/xml", "text/xml",
)


@dataclass
class SmartDecision:
    mode: str  # "http" | "browser" | "api" | "file"
    reason: str
    classification: str  # "table" | "list" | "json" | "file" | "js_rendered" | "blocked" | "empty"
    scroll_times: int = 0  # > 0 when Smart Mode found that scrolling reveals more items
    api_source: str = "response"
    script: str = ""


def _looks_like_json(content_type: str, html: str) -> bool:
    if "json" in content_type:
        return True
    stripped = html.lstrip()
    if not stripped or stripped[0] not in "{[":
        return False
    try:
        json.loads(stripped)
    except (ValueError, RecursionError):
        return False
    return True


def _looks_like_file(content_type: str, url: str) -> bool:
    if any(kind in content_type for kind in FILE_CONTENT_TYPES):
        return True
    return urlsplit(url).path.lower().endswith(FILE_EXTENSIONS)


def navigation_hint(page, url):
    links = page.css("a[href]")
    if not links:
        return None
    downloads = sum(1 for link in links if "download" in link.attrib or
                    link.attrib["href"].lower().split("?")[0].split("#")[0].endswith(FILE_EXTENSIONS + (".json",)))
    if downloads >= 2 and downloads * 2 >= len(links):
        return SmartDecision("file", "This page mostly links to downloadable files. The next step lists the files "
                             "it found so you can choose one. If the publisher has an official API, prefer it.",
                             "directory")
    menu = page.css("nav a[href], header a[href], footer a[href], [role=navigation] a[href]")
    if len(menu) == len(links):
        return SmartDecision("http", "Only navigation links were found. Open a category or results page first.",
                             "navigation")
    if urlsplit(url).path in ("", "/") and len(links) >= 3:
        return SmartDecision("http", "This looks like a homepage. Open a results page or check the publisher's "
                             "official API documentation.", "homepage")


def structured_source(html):
    if "<script" not in html.lower():
        return None
    if api_extract.detect_json(api_extract.find_json_ld(html), limit=1):
        return SmartDecision("api", "Found repeated records in JSON-LD on this page.", "json_ld", api_source="json_ld")
    for block in api_extract.embedded_blocks(html)[:20]:
        if len(block["selector"]) <= 300 and api_extract.detect_json(block["data"], limit=1):
            return SmartDecision("api", "Found a list in embedded JSON. The script is read as text.",
                                 "embedded", api_source="embedded", script=block["selector"])


def decide(status: int, content_type: str, url: str, html: str) -> SmartDecision:
    """Classify one already-fetched page and say which engine fits it."""
    content_type = (content_type or "").split(";")[0].strip().lower()

    if status in (401, 403, 429) or looks_like_challenge(html):
        return SmartDecision("http", "The site refused the request or showed a CAPTCHA. Smart Mode does not "
                             "switch engines to get around this - look for an official API or a data export "
                             "instead.", "blocked")

    if _looks_like_json(content_type, html):
        return SmartDecision("api", "The address returned JSON, not a web page - use JSON/API field extraction "
                             "instead of CSS selectors.", "json")

    if _looks_like_file(content_type, url):
        return SmartDecision("file", "This address is a data file, not a web page. Data file mode reads it and "
                             "shows what is inside before anything is saved.", "file")

    page = Selector(text=html)
    hint = navigation_hint(page, url)
    if hint and hint.classification == "directory" and not page.css("table"):
        return hint
    candidate = html
    if hint and hint.classification == "navigation":
        # Menu links can coexist with embedded data, JS shells or unlinked records.
        page.css("nav, [role=navigation], header a[href], footer a[href]").drop()
        candidate = page.get()
    found = detect(candidate, url, limit=1)
    if (hint and hint.classification == "homepage" and found and found[0]["item_selector"] in ("a", "body > a")
            and not page.css("article, table, main, script")):
        return hint
    if found:
        kind = found[0]["kind"]
        label = "data table" if kind == "table" else "repeating list"
        return SmartDecision("http", f"Found a {label} using a fast, plain-HTTP fetch - no browser needed.", kind)

    structured = structured_source(html)
    if structured:
        return structured
    if page.css('link[rel~="service-desc"], link[rel~="service-doc"], link[rel~="alternate"][type="application/json"]'):
        return SmartDecision("http", "The publisher advertises an API or alternate JSON feed. Check its documentation "
                             "and permissions before using JSON/API mode.", "api_available")
    if looks_js_rendered(html):
        if has_empty_component(html):
            return SmartDecision("browser", "A plain fetch found no repeating list, and the page has web components "
                                 "that are empty until JavaScript fills them in - switching to Browser mode.",
                                 "js_rendered")
        return SmartDecision("browser", "A plain fetch found almost no content, and the page looks like it "
                             "builds its content with JavaScript - switching to Browser mode.", "js_rendered")

    if hint:
        return hint
    return SmartDecision("http", "No repeating list, table or JavaScript shell was found with a fast, plain-HTTP "
                         "fetch. Browser mode is unlikely to find more - check the page, or write selectors "
                         "yourself below.", "empty")
