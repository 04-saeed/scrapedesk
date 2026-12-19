"""A bounded, inert representation of listing elements for the column picker."""

import re
from itertools import islice

from parsel import Selector

from app.engine.detect import detect
from app.engine.extract import base_of, extract_value, select
from app.models import FieldRule

MAX_CARDS = 6
MAX_NODES = 32
SKIP = {"script", "style", "form", "input", "textarea", "select", "button", "iframe", "template",
        "noscript", "svg", "object", "head"}


def paths(element, root):
    """Equivalent CSS and XPath, relative to one card, including repeated sibling cells."""
    if element is root:
        return ":scope", "./self::*"
    css, xpath = [], []
    current = element
    while current is not root:
        tag = current.tag
        if not isinstance(tag, str) or not re.fullmatch("[a-z][a-z0-9-]*", tag) or len(css) >= 12:
            return None
        n = 1 + sum(1 for _ in current.itersiblings(tag=tag, preceding=True))
        css.append(f"{tag}:nth-of-type({n})")
        xpath.append(f"{tag}[{n}]")
        current = current.getparent()
    return " > ".join([":scope", *reversed(css)]), "/".join([".", *reversed(xpath)])


def options(element):
    if element.tag == "img":
        return ["image"]
    result = ["text"]
    if element.tag == "a":
        href = element.get("href", "").lower()
        result.append("email" if href.startswith("mailto:") else "phone" if href.startswith("tel:") else "link")
    return result


def hidden(element):
    style = re.sub(r"\s+", "", element.get("style", "").lower())
    return (element.tag in SKIP or "hidden" in element.attrib or "display:none" in style
            or "visibility:hidden" in style
            or element.get("aria-hidden", "").lower() == "true")


def sample_card(item, base):
    root = item.root
    nodes = []
    for element in islice(root.iter(), 160):
        if not isinstance(element.tag, str) or hidden(element) or any(hidden(p) for p in element.iterancestors()):
            continue
        if element is not root and element.tag not in ("a", "img", "td", "th") and not (element.text or "").strip():
            continue
        if any(hidden(child) for child in element.iterdescendants() if isinstance(child.tag, str)):
            continue  # don't include hidden content in a parent text sample
        selectors = paths(element, root)
        if not selectors or max(map(len, selectors)) > 500:
            continue
        css, xpath = selectors
        values = {}
        for kind in options(element):
            rule = FieldRule(name="sample", selector=xpath, type=kind)
            value = extract_value(item, rule, base)
            if value:
                values[kind] = value[:180]
        if not values:
            continue
        label = "Whole item" if element is root else element.tag
        nodes.append({"label": label, "css": css, "xpath": xpath, "values": values})
        if len(nodes) >= MAX_NODES:
            break
    return nodes


def snapshot(html, url, item_selector):
    page = Selector(text=html)
    if not item_selector:
        suggestions = detect(html, url, limit=1)
        if not suggestions:
            raise ValueError("No repeated items found. Enter an item selector to choose the sample.")
        item_selector = suggestions[0]["item_selector"]
    items = select(page, item_selector)
    base = base_of(page, url)
    cards = []
    for item in items[:30]:
        if not hasattr(item.root, "tag") or not isinstance(item.root.tag, str):
            raise ValueError("Choose a whole item element instead of an attribute or text value.")
        if item.root.tag == "tr" and not item.css("td"):
            continue
        card = sample_card(item, base)
        if card:
            cards.append(card)
        if len(cards) == MAX_CARDS:
            break
    if not cards:
        raise ValueError("No visible values found. Check the item selector and loading mode.")
    return {"item_selector": item_selector, "cards": cards}
