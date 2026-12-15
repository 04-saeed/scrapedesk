"""Smart Mode: look at a URL once, decide which engine should scrape it, and say why.

Detection only. A blocked or CAPTCHA'd response is reported as blocked regardless of
mode - Smart Mode never retries with a different engine to get past one. That check
always runs first, before any other classification.
"""

import json
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.engine.detect import detect
from app.engine.extract import looks_js_rendered, looks_like_challenge

FILE_EXTENSIONS = (".csv", ".xlsx", ".xls", ".xml", ".zip", ".pdf")
FILE_CONTENT_TYPES = (
    "application/pdf", "application/zip", "application/x-zip-compressed",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel", "text/csv", "application/xml", "text/xml",
)


@dataclass
class SmartDecision:
    mode: str  # "http" | "browser" | "api" | "file"
    reason: str
    classification: str  # "table" | "list" | "json" | "file" | "js_rendered" | "blocked" | "empty"
    scroll_times: int = 0  # > 0 when Smart Mode found that scrolling reveals more items


def _looks_like_json(content_type: str, html: str) -> bool:
    if "json" in content_type:
        return True
    stripped = html.lstrip()
    if not stripped or stripped[0] not in "{[":
        return False
    try:
        json.loads(stripped)
    except ValueError:
        return False
    return True


def _looks_like_file(content_type: str, url: str) -> bool:
    if any(kind in content_type for kind in FILE_CONTENT_TYPES):
        return True
    return urlsplit(url).path.lower().endswith(FILE_EXTENSIONS)


def decide(status: int, content_type: str, url: str, html: str) -> SmartDecision:
    """Classify one already-fetched page and say which engine fits it."""
    content_type = (content_type or "").split(";")[0].strip().lower()

    if status in (401, 403, 429) or (status == 503 and looks_like_challenge(html)):
        return SmartDecision("http", "The site refused the request or showed a CAPTCHA. Smart Mode does not "
                             "switch engines to get around this - look for an official API or a data export "
                             "instead.", "blocked")

    if _looks_like_json(content_type, html):
        return SmartDecision("api", "The address returned JSON, not a web page - use JSON/API field extraction "
                             "instead of CSS selectors.", "json")

    if _looks_like_file(content_type, url):
        return SmartDecision("file", "The address points at a downloadable file, not a web page - import it "
                             "instead of scraping it.", "file")

    found = detect(html, url, limit=1)
    if found:
        kind = found[0]["kind"]
        label = "data table" if kind == "table" else "repeating list"
        return SmartDecision("http", f"Found a {label} using a fast, plain-HTTP fetch - no browser needed.", kind)

    if looks_js_rendered(html):
        return SmartDecision("browser", "A plain fetch found almost no content, and the page looks like it "
                             "builds its content with JavaScript - switching to Browser mode.", "js_rendered")

    return SmartDecision("http", "No repeating list, table or JavaScript shell was found with a fast, plain-HTTP "
                         "fetch. Browser mode is unlikely to find more - check the page, or write selectors "
                         "yourself below.", "empty")
