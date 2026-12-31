"""Turn a page of HTML into rows of data using the user's selectors.

These are pure functions (no network, no database) so they are easy to test.
Selectors are CSS by default. A selector starting with "/", "./" or "(" is XPath.
"""

import re
from collections import namedtuple
from urllib.parse import unquote, unquote_plus, urljoin, urlsplit

import phonenumbers
from parsel import Selector

from app import config

# A one-off field rule for internal use (the detail-page link), without importing
# FieldRule from app.models - that module imports from here, so importing back
# would create a circular import. extract_value only needs these three attributes.
_Rule = namedtuple("_Rule", "selector type attribute")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Countries whose phone numbers are read when they are written without a country code (PHONE_REGIONS in
# the settings, "JO,US" unless changed). A number written with a leading "+" is read correctly regardless.
PHONE_REGIONS = config.PHONE_REGIONS

SKIPPED_TAGS = {"script", "style", "noscript", "template"}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figcaption",
    "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav",
    "ol", "p", "pre", "section", "table", "tbody", "td", "th", "thead", "tr", "ul",
}
NEXT_WORDS = {"next", "next page", "next »", "next ›", "next →", "›", "»", "→", ">", "التالي", "التالى"}


def is_xpath(selector: str) -> bool:
    return selector.startswith(("/", "./", "("))


def check_selector(selector: str) -> None:
    """Raise ValueError with a readable message if the selector cannot be parsed."""
    if not selector:
        return
    probe = Selector(text="<html><body></body></html>")
    try:
        probe.xpath(selector) if is_xpath(selector) else probe.css(selector)
    except Exception as error:
        raise ValueError(f"'{selector}' is not a valid CSS or XPath selector") from error


def select(node: Selector, selector: str, inside_item: bool = False):
    """Run a selector on a node. An empty selector means the node itself."""
    if not selector:
        return [node]
    if is_xpath(selector):
        # Inside an item, "//x" would search the whole page, so keep it local.
        if inside_item and selector.startswith("//"):
            selector = "." + selector
        return node.xpath(selector)
    return node.css(selector)


def visible_text(element) -> str:
    """The text a reader would see, with block elements separated by spaces."""
    parts: list[str] = []

    def walk(current):
        tag = current.tag
        if not isinstance(tag, str) or tag in SKIPPED_TAGS:  # comments have no string tag
            return
        block = tag in BLOCK_TAGS
        if block:
            parts.append(" ")
        if current.text:
            parts.append(current.text)
        for child in current:
            walk(child)
            if child.tail:
                parts.append(child.tail)
        if block:
            parts.append(" ")

    walk(element)
    return " ".join("".join(parts).split())


NOT_FOUND = ("Page not found (404). Check the address. A page you only see after signing in looks "
             "like this too, because ScrapeDesk doesn't sign in.")


def safe_url(base_url: str, value: str) -> str:
    """Make a link absolute, keeping only http and https addresses."""
    if not value:
        return ""
    try:
        absolute = urljoin(base_url, value.strip())
        return absolute if urlsplit(absolute).scheme in ("http", "https") else ""
    except ValueError:
        return ""


def _first(element, tag: str, attribute: str):
    if element.tag == tag and element.get(attribute):
        return element
    return next((child for child in element.iter(tag) if child.get(attribute)), None)


def find_email(text: str) -> str:
    match = EMAIL_RE.search(text)
    return match.group(0) if match else ""


def find_phone(text: str) -> str:
    """The first phone number in the text. Each country in PHONE_REGIONS is tried, and the number that
    comes first in the text wins (the earlier country in the list wins a tie)."""
    first = None
    for region in PHONE_REGIONS:
        for match in phonenumbers.PhoneNumberMatcher(text, region):
            if first is None or match.start < first.start:
                first = match
            break
    if first is None:
        return ""
    return phonenumbers.format_number(first.number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)


def normalize_phone(raw: str) -> str:
    """Format a phone number consistently. Falls back to the original text if it
    doesn't parse as a number (a tel: link can hold anything)."""
    for region in PHONE_REGIONS:
        try:
            parsed = phonenumbers.parse(raw, region)
        except phonenumbers.NumberParseException:
            continue
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    # Not a real number in any of those countries: keep the old, more forgiving rule for the first one.
    try:
        parsed = phonenumbers.parse(raw, PHONE_REGIONS[0])
    except phonenumbers.NumberParseException:
        return raw.strip()
    if not phonenumbers.is_possible_number(parsed):
        return raw.strip()
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)


def extract_value(item: Selector, rule, base_url: str) -> str:
    matches = select(item, rule.selector, inside_item=True)
    if not matches:
        return ""
    element = matches[0].root
    if not hasattr(element, "tag"):  # the selector ended in ::text or ::attr(...)
        value = " ".join(str(element).split())
        if rule.type in ("link", "image"):
            return safe_url(base_url, value)
        if rule.type == "email":
            return find_email(value)
        if rule.type == "phone":
            return find_phone(value)
        return value
    if rule.type == "text":
        return visible_text(element)
    if rule.type == "link":
        anchor = _first(element, "a", "href")
        return safe_url(base_url, anchor.get("href")) if anchor is not None else ""
    if rule.type == "image":
        images = [element] if element.tag == "img" else element.iter("img")
        for image in images:
            # Lazy-loading sites keep the real address in data-src.
            for attribute in ("data-src", "data-lazy-src", "src"):
                value = image.get(attribute, "")
                if value and not value.startswith("data:"):
                    return safe_url(base_url, value)
        return ""
    if rule.type == "email":
        anchor = _first(element, "a", "href")
        if anchor is not None and anchor.get("href", "").lower().startswith("mailto:"):
            return unquote(anchor.get("href")[len("mailto:"):].split("?", 1)[0])
        return find_email(visible_text(element))
    if rule.type == "phone":
        anchor = _first(element, "a", "href")
        if anchor is not None and anchor.get("href", "").lower().startswith("tel:"):
            return normalize_phone(unquote(anchor.get("href")[len("tel:"):]))
        return find_phone(visible_text(element))
    value = element.get(rule.attribute, "").strip()
    return safe_url(base_url, value) if rule.attribute.lower() == "href" else value


def first_link(page: Selector, selector: str, base_url: str) -> str:
    return extract_value(page, _Rule(selector, "link", ""), base_url)


def base_of(page: Selector, url: str) -> str:
    base = page.css("base::attr(href)").get()
    return urljoin(url, base) if base else url


def extract_rows_with_links(html: str, url: str, item_selector: str, rules,
                             link_selector: str = "") -> list[tuple[dict, str]]:
    """Like extract_rows, but also returns the detail-page link found in each item
    (or "" if link_selector is empty or doesn't match). Used for deep scraping."""
    page = Selector(text=html)
    base_url = base_of(page, url)
    results = []
    for item in select(page, item_selector):
        row = {rule.name: extract_value(item, rule, base_url) for rule in rules}
        if not any(row.values()):
            continue
        link = first_link(item, link_selector, base_url) if link_selector else ""
        results.append((row, link))
    return results


def extract_rows(html: str, url: str, item_selector: str, rules) -> list[dict]:
    return [row for row, _ in extract_rows_with_links(html, url, item_selector, rules)]


PAGE_PARAM_RE = re.compile(r"[?&](page|p|pg|pagenum|page_number)=(\d+)", re.I)
TRAILING_NUM_RE = re.compile(r"/(\d+)/?$")


def increment_page(url: str, name: str, step: int = 1) -> str:
    """Move one query value on to the next page without re-encoding filters or changing the host.

    Step 1 means the value is a page number: an address without it is page 1, so the next page is 2.
    A larger step means the value is an offset that grows by that many records each time: an address without it
    starts at offset 0, so the next page starts at `step`."""
    parts = urlsplit(url)
    fields = parts.query.split("&") if parts.query else []
    found = False
    for index, field in enumerate(fields):
        key, _, value = field.partition("=")
        if unquote_plus(key) != name:
            continue
        number = unquote_plus(value)
        if found or not re.fullmatch(r"[0-9]{1,12}", number):
            raise ValueError("Use a single page parameter with a whole number of up to 12 digits")
        fields[index] = f"{key}={int(number) + step}"
        found = True
    if not found:
        fields.append(f"{name}={step if step > 1 else 2}")
    return parts._replace(query="&".join(fields), fragment="").geturl()


def _current_page_number(url: str) -> int:
    """Best guess at which numbered page this URL is. 1 if there's no sign of one."""
    match = PAGE_PARAM_RE.search(url)
    if match:
        return int(match.group(2))
    match = TRAILING_NUM_RE.search(urlsplit(url).path)
    return int(match.group(1)) if match else 1


def _numbered_page_url(page: Selector, url: str, base_url: str) -> str:
    """A link whose visible text is just the next page number, e.g. "3" after page 2."""
    wanted = _current_page_number(url) + 1
    for anchor in page.css("a[href]"):
        label = visible_text(anchor.root).strip()
        if label.isdigit() and int(label) == wanted:
            return safe_url(base_url, anchor.attrib["href"])
    return ""


def find_next_url(html: str, url: str, next_selector: str = "") -> str:
    """Find the next page: the user's selector first, then common conventions -
    a rel="next" link, a "Next" button, or numbered page links (?page=N, /page/N)."""
    page = Selector(text=html)
    base_url = base_of(page, url)
    # Keep element positions intact for manual selectors, including ::attr(href)
    # and XPath /@href. Ignore disabled controls in all automatic paths too.
    for control in page.css("[disabled], [inert], [aria-disabled], .disabled, .is-disabled"):
        node = control.root
        if ("disabled" in node.attrib or "inert" in node.attrib
                or node.get("aria-disabled", "").strip().lower() == "true"
                or {"disabled", "is-disabled"}.intersection(node.get("class", "").split())):
            for link in node.iter("a", "link"):
                link.attrib.pop("href", None)
    if next_selector:
        for match in select(page, next_selector):
            element = match.root
            if not hasattr(element, "tag"):
                return safe_url(base_url, str(element))
            anchor = element if element.get("href") else _first(element, "a", "href")
            if anchor is not None:
                return safe_url(base_url, anchor.get("href"))
        return ""

    href = page.css('a[rel~="next"]::attr(href), link[rel~="next"]::attr(href)').get()
    if not href:
        for anchor in page.css("a[href]"):
            label = visible_text(anchor.root) or anchor.attrib.get("aria-label", "")
            parent = anchor.root.getparent()
            classes = f"{anchor.attrib.get('class', '')} {parent.get('class', '') if parent is not None else ''}"
            if label.strip().lower() in NEXT_WORDS or "next" in classes.lower().split():
                href = anchor.attrib["href"]
                break
    if not href or href.startswith("#"):
        return _numbered_page_url(page, url, base_url)
    return safe_url(base_url, href)


# Text that only bot-check pages contain.
CHALLENGE_MARKERS = (
    "cf-challenge", "cf_chl_", "px-captcha", "captcha-delivery.com", "<title>just a moment", "verify you are human",
)
# CAPTCHA widgets also sit in ordinary contact forms.
CAPTCHA_WIDGETS = ("g-recaptcha", "h-captcha")


def looks_like_challenge(html: str) -> bool:
    """True if the page seems to be a CAPTCHA or bot check.

    Only meaningful when nothing could be extracted: many normal pages include a
    CAPTCHA widget on a contact form.
    """
    lowered = html.lower()
    if any(marker in lowered for marker in CHALLENGE_MARKERS):
        return True
    if any(widget in lowered for widget in CAPTCHA_WIDGETS):
        # Treat it as a wall only if the page holds little besides the widget.
        body = Selector(text=html).css("body")
        return not body or len(visible_text(body[0].root)) < 400
    return False


# Common markers of a JavaScript framework's empty "shell" page: real content gets
# filled in by a script after the page loads, so a plain HTTP fetch never sees it.
SPA_SHELL_MARKERS = ('id="root"', "id='root'", 'id="app"', "id='app'", "ng-version", "data-reactroot", "__next")


def has_empty_component(html: str) -> bool:
    """True if the page has a script and a web component (a tag name with a dash) that holds nothing yet: the usual
    sign of a component that draws its own content after the page has loaded."""
    body = Selector(text=html).css("body")
    return bool("<script" in html.lower() and body and any(
        isinstance(el.tag, str) and "-" in el.tag and not len(el) and not (el.text or "").strip()
        and not any(parent.tag in ("svg", "math") for parent in el.iterancestors())  # <font-face> and the like
        for el in body[0].root.iter()))


def looks_js_rendered(html: str) -> bool:
    """True if a plain HTTP fetch probably won't see this page's real content -
    an (almost) empty shell that a JavaScript framework fills in client-side.

    Used by Smart Mode to decide whether Browser mode is technically necessary.
    """
    lowered = html.lower()
    body = Selector(text=html).css("body")
    text_length = len(visible_text(body[0].root)) if body else 0
    if has_empty_component(html):
        return True
    if text_length >= 200:
        return False
    # Sparse text plus any script at all is enough: a real content page this
    # short wouldn't be a useful scraping target anyway, framework or not.
    return any(marker in lowered for marker in SPA_SHELL_MARKERS) or "<script" in lowered


def owner_label(value):
    return " ".join(value.casefold().split()) in {"fsbo", "for sale by owner", "owner posted"}


def keep_property_card(row, mode):
    return not mode or (bool(row.get("address", "").strip()) and
                        (mode != "owner" or owner_label(row.get("listing_label", ""))))
