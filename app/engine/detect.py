"""Guess what to scrape: find repeating blocks and tables, and name their fields.

The idea: listing pages repeat the same structure (product cards, job rows,
search results). We build candidate selectors from tags and class names, score
how "list-like" each one is, then look inside the items for fields.
"""

import math
import re
from collections import Counter

from parsel import Selector

from app.engine.extract import base_of, extract_rows, extract_value, select, visible_text
from app.models import FieldRule

SAFE_NAME = re.compile(r"^-?[A-Za-z_][A-Za-z0-9_-]*$")  # usable in CSS without escaping
IGNORED_REGIONS = {"nav", "header", "footer", "aside", "script", "style", "select", "noscript", "svg"}
# Layout classes (Bootstrap, Tailwind...) describe looks, not content.
UTILITY_CLASS = re.compile(r"^(col|row|grid|flex|block|inline|text|font|bg|border|rounded|shadow|w|h|p[xytblr]?|m[xytblr]?|"
                           r"gap|items|justify|space|leading|tracking|d|float|clearfix)(-|$)")
CANDIDATE_TAGS = {"article", "div", "li", "tr", "a", "section", "dl"}
CURRENCY = r"(?:[$€£¥₹₪]|USD|EUR|GBP|JOD|AED|SAR|EGP|JD|د\.أ)"
PRICE = re.compile(rf"(?:{CURRENCY}\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?{CURRENCY})(?![A-Za-z])")
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
MIN_ITEMS = 3
MAX_FIELDS = 8


def _classes(element) -> list[str]:
    """Usable class names, the descriptive ones first."""
    names = [name for name in element.get("class", "").split() if SAFE_NAME.match(name)]
    return sorted(names, key=lambda name: bool(UTILITY_CLASS.match(name)))


def _short(element) -> str:
    """A compact selector for one element: tag#id, tag.class or tag."""
    identifier = element.get("id", "")
    if identifier and SAFE_NAME.match(identifier) and not re.search(r"\d{2,}", identifier):
        return f"{element.tag}#{identifier}"
    classes = _classes(element)
    return f"{element.tag}.{classes[0]}" if classes else element.tag


def _in_ignored_region(element) -> bool:
    return element.tag in IGNORED_REGIONS or any(a.tag in IGNORED_REGIONS for a in element.iterancestors())


def menu_only(html: str) -> bool:
    """True when a page's repeated links all sit in navigation areas (menu, header, footer or side panel)."""
    inside = outside = 0
    for link in Selector(text=html).root.iter("a"):
        if not link.get("href"):
            continue
        if _in_ignored_region(link):
            inside += 1
        else:
            outside += 1
    return inside >= MIN_ITEMS and outside < MIN_ITEMS


def _candidate_selectors(root) -> set[str]:
    counts: Counter[str] = Counter()
    for element in root.iter():
        if not isinstance(element.tag, str) or (element.tag not in CANDIDATE_TAGS and
                                               not ("-" in element.tag and SAFE_NAME.match(element.tag))):
            continue
        if "-" in element.tag:
            counts[element.tag] += 1
        parent = element.getparent()
        classes = _classes(element)
        if classes:
            for name in classes[:4]:
                counts[f"{element.tag}.{name}"] += 1
        elif parent is not None:
            counts[f"{_short(parent)} > {element.tag}"] += 1
    return {selector for selector, count in counts.items() if count >= MIN_ITEMS}


def _leaf_count(element) -> int:
    """How many separate pieces of information an element holds."""
    count = 0
    for node in element.iter():
        if not isinstance(node.tag, str) or node.tag in ("script", "style"):
            continue
        if node.tag == "img" or (node.text and node.text.strip()):
            count += 1
    return count


def _score(elements) -> float:
    sample = elements[:40]
    ids = set(map(id, elements))
    if any(id(ancestor) in ids for element in sample for ancestor in element.iterancestors()):
        return 0  # items must not contain one another
    text_length = sum(min(len(visible_text(e)), 300) for e in sample) / len(sample)
    if text_length < 3:
        return 0
    leaves = sum(min(_leaf_count(e), 7) for e in sample) / len(sample)
    shapes = Counter(frozenset(c.tag for c in e if isinstance(c.tag, str)) for e in sample)
    consistency = shapes.most_common(1)[0][1] / len(sample)
    score = min(len(elements), 60) * leaves * math.log1p(text_length) * (0.3 + 0.7 * consistency)
    return score * (0.3 if leaves < 2 else 1)


def _field_selector(element, item) -> str:
    classes = _classes(element)
    if classes:
        return f"{element.tag}.{classes[0]}"
    parent = element.getparent()
    if parent is not None and parent is not item:
        parent_classes = _classes(parent)
        if parent_classes:
            return f".{parent_classes[0]} {element.tag}"
        return f"{parent.tag} > {element.tag}"
    return element.tag


def _clean_name(raw: str) -> str:
    if UTILITY_CLASS.match(raw):
        return "text"
    name = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    name = re.sub(r"^(product|item|card|listing|job|post|result)_(?=.)", "", name)
    return name[:30] or "text"


def _adjacent_fields(item, found):
    """Recognize metadata in a differently shaped companion row, never another primary row."""
    if item.tag != "tr" or not _classes(item):
        return
    companion = item.xpath("following-sibling::*[1][self::tr]")
    marker = _classes(item)[0]
    if not companion or marker in _classes(companion[0]):
        return
    prefix = ("./following-sibling::*[1][self::tr and "
              f"not(contains(concat(' ', normalize-space(@class), ' '), ' {marker} '))]")
    for node in companion[0].iterdescendants():
        if not isinstance(node.tag, str) or not SAFE_NAME.match(node.tag):
            continue
        label = visible_text(node).casefold()
        if node.tag == "a" and re.search(r"\b(comments?|replies|discuss)\b", label):
            path = ("//a[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),"
                    " 'comment') or contains(., 'replies') or contains(., 'discuss')]")
            found.setdefault((prefix + path, "text"), "comments")
            continue
        elif node.tag == "a" and label:
            # Many bylines have no class. Match a profile route segment, never
            # interpolate the account name or query parameters into a rule.
            profile = re.search(r"(?:^|/)(users?|authors?|profiles?|members?)([/?])",
                                node.get("href", "").split("#")[0])
            if "author" in node.get("rel", "").split():
                path = "//a[contains(concat(' ', normalize-space(@rel), ' '), ' author ')]"
            elif profile:
                segment, sep = profile.groups()
                path = f"//a[contains(concat('/', @href), '/{segment}{sep}')]"
            else:
                path = ""
            if path:
                found.setdefault((prefix + path, "text"), "author")
                continue
        if _classes(node) and node.tag not in ("td", "th") and label:
            cls = _classes(node)[0]
            path = f"//{node.tag}[contains(concat(' ', normalize-space(@class), ' '), ' {cls} ')]"
            name = _clean_name(cls)
            if name.endswith(("user", "author", "byline")):
                name = "author"
            found.setdefault((prefix + path, "text"), name)


def _fields_for(item_nodes: list[Selector], url: str) -> list[FieldRule]:
    sample = item_nodes[:20]
    found: dict[tuple[str, str], str] = {}  # (selector, type) -> suggested name
    order = {"title": 0, "link": 1, "price": 2, "image": 3,
             "author": 4, "comments": 4, "age": 4, "score": 4}

    for item_node in sample[:6]:
        item = item_node.root
        _adjacent_fields(item, found)
        if item.tag == "a" and item.get("href"):
            found.setdefault(("", "link"), "link")
        for element in item.iter():
            if not isinstance(element.tag, str) or element.tag in ("script", "style"):
                continue
            selector = "" if element is item else _field_selector(element, item)
            if element.tag == "a" and element.get("href") and element is not item:
                if re.search(r"(?:^|[/?&=])(?:vote|upvote|downvote|flag|hide|logout)(?:[/?&#=]|$)",
                             element.get("href"), re.I):
                    continue
                # If the selector also matches an earlier control, identify this
                # anchor by its position within this record.
                if not (matches := item_node.css(selector)) or matches[0].root is not element:
                    index = list(item.iter("a")).index(element) + 1
                    selector = f"(.//a)[{index}]"
                found.setdefault((selector, "link"), "link")
                if element.get("title") and (element.text or "").rstrip().endswith(("...", "…")):
                    found.setdefault((selector, "attribute"), "title")
            if element.tag == "img":
                found.setdefault((selector, "image"), "image")
                continue
            own_text = (element.text or "").strip()
            if element.tag in HEADINGS:
                found.setdefault((selector, "text"), "title")
            elif own_text:
                if PRICE.search(own_text):
                    name = "price"
                elif _classes(element):
                    name = _clean_name(_classes(element)[0])
                elif element.tag == "a":
                    name = "title"
                elif element is item:
                    name = "text"
                else:
                    name = _clean_name(element.tag if element.tag not in ("span", "div", "p") else "text")
                found.setdefault((selector, "text"), name)

    scored = []
    for (selector, kind), name in found.items():
        rule = FieldRule(name=name, selector=selector, type=kind, attribute="title" if kind == "attribute" else "")
        values = [extract_value(node, rule, url) for node in sample]
        filled = [value for value in values if value]
        coverage = len(filled) / len(sample)
        if coverage < 0.6:
            continue
        # The same text in every item is a label or button, not data.
        if len(sample) >= MIN_ITEMS and len(set(filled)) < 2 and kind != "image":
            continue
        priority = 0
        if kind == "link":
            anchors = [matches[0].root for node in sample if (matches := select(node, selector, True))]
            priority = -sum(min(60, len(visible_text(a))) +
                            80 * any(p.tag in HEADINGS or "title" in p.get("class", "").lower()
                                     for p in a.iterancestors()) for a in anchors) / len(sample)
        rank = (order.get(name, 5), priority, -coverage, kind != "attribute", len(selector))
        scored.append((rank, rule, tuple(values)))

    fields, seen_values, used_names, used_kinds = [], set(), Counter(), Counter()
    for _, rule, _ in scored:
        if rule.type == "attribute":  # we have the full title, so hide the cut-off one
            cut_off = FieldRule(name="cut_off", selector=rule.selector)
            seen_values.add(tuple(extract_value(node, cut_off, url) for node in sample))
    for _, rule, values in sorted(scored, key=lambda entry: entry[0]):
        if values in seen_values:
            continue  # two selectors pointing at the same data
        if rule.type in ("link", "image") and used_kinds[rule.type]:
            continue
        seen_values.add(values)
        used_kinds[rule.type] += 1
        used_names[rule.name] += 1
        if used_names[rule.name] > 1:
            rule = rule.model_copy(update={"name": f"{rule.name}_{used_names[rule.name]}"})
        fields.append(rule)
        if len(fields) == MAX_FIELDS:
            break
    return fields


def _unique_selector(element, page: Selector) -> str:
    parts: list[str] = []
    current = element
    while current is not None and current.tag != "html":
        part = _short(current)
        parent = current.getparent()
        if parent is not None and "#" not in part:
            same = [c for c in parent if c.tag == current.tag]
            if len(same) > 1:
                part += f":nth-of-type({same.index(current) + 1})"
        parts.insert(0, part)
        selector = " > ".join(parts)
        if len(page.css(selector)) == 1:
            return selector
        current = parent
    return " > ".join(parts)


def _outside_menus(selector: str, page: Selector) -> tuple[str, list]:
    """Return a selector and its matches, never including menu or footer elements."""
    matches = select(page, selector)
    nodes = [n for n in matches if not _in_ignored_region(n.root)]
    if len(nodes) == len(matches) or len(nodes) < MIN_ITEMS:
        return selector, nodes if len(nodes) == len(matches) else []
    wanted = [n.root for n in nodes]
    shared = list(wanted[0].iterancestors())
    for element in wanted[1:]:
        ancestors = set(element.iterancestors())
        shared = [a for a in shared if a in ancestors]
    container = _unique_selector(shared[0], page)
    for narrowed in (f"{container} {selector}", f"{container} > {_short(wanted[0])}", f"{container} {_short(wanted[0])}"):
        found = select(page, narrowed)
        if [n.root for n in found] == wanted:
            return narrowed, list(found)
    return selector, []


def _tables(page: Selector, url: str) -> list[dict]:
    results = []
    for table in page.css("table"):
        rows = [tr for tr in table.css("tr") if tr.css("td")]
        headers = [visible_text(th.root) for th in table.css("tr")[:1].css("th")]
        if len(rows) < MIN_ITEMS or len(headers) < 2 or _in_ignored_region(table.root):
            continue
        used: Counter[str] = Counter()
        fields = []
        for position, header in enumerate(headers[:20], start=1):
            name = _clean_name(header) if _clean_name(header) != "text" else (header[:30] or f"column_{position}")
            used[name] += 1
            if used[name] > 1:
                name = f"{name}_{used[name]}"
            fields.append(FieldRule(name=name, selector=f"td:nth-child({position})"))
        selector = f"{_unique_selector(table.root, page)} tr"
        preview = extract_rows(page.get(), url, selector, fields)
        if len(preview) >= MIN_ITEMS:
            # A real table with headers is a strong signal.
            score = min(len(preview), 60) * min(len(fields), 7) * 6
            results.append({"kind": "table", "item_selector": selector, "fields": fields,
                            "count": len(preview), "rows": preview[:5], "score": score})
    return results


LOAD_MORE_WORDS = {"load more", "show more", "view more", "more results", "see more",
                   "load more results", "show more results"}


def find_next_button(html: str) -> str:
    """Suggest only a unique result-page button outside forms."""
    page = Selector(text=html)
    matches = []
    for button in page.css("button, [role='button']"):
        if button.xpath("ancestor-or-self::*[self::form or @form or @href or @disabled or @inert]"):
            continue
        if button.attrib.get("aria-disabled", "").lower() == "true":
            continue
        label = button.attrib.get("aria-label") or visible_text(button.root)
        if label.strip().casefold() in ("next", "next page", "next results", "التالي", "التالية"):
            matches.append(button)
    return _unique_selector(matches[0].root, page) if len(matches) == 1 else ""


def find_load_more(html: str) -> str:
    """A selector for a "Load more" button, if the page has one - so Browser mode
    can click it without the user having to find and type the selector themselves."""
    page = Selector(text=html)
    for element in page.css("button, a"):
        label = visible_text(element.root).strip().lower()
        if label in LOAD_MORE_WORDS and not _in_ignored_region(element.root):
            return _unique_selector(element.root, page)
    return ""


def detect(html: str, url: str, limit: int = 3) -> list[dict]:
    """Return up to `limit` suggestions, best first."""
    page = Selector(text=html)
    results = _tables(page, url)

    scored = []
    for candidate in sorted(_candidate_selectors(page.root)):
        selector, nodes = _outside_menus(candidate, page)
        if len(nodes) < MIN_ITEMS:
            continue
        if nodes[0].root.tag == "tr" and " > tr" in candidate:
            # An unclassified companion row also generates a broad table > tr
            # candidate. Do not count those rows as separate primary records.
            primary = Counter(cls for node in nodes for cls in _classes(node.root))
            if any(MIN_ITEMS <= count < len(nodes) and
                   sum(cls in _classes(n.root) and bool(n.xpath(
                       "following-sibling::*[1][self::tr and not(@class)]")) for n in nodes) >= MIN_ITEMS
                   for cls, count in primary.items()):
                continue
        score = _score([n.root for n in nodes])
        if "-" in nodes[0].root.tag and all(n.css("h1 a, h2 a, h3 a, h4 a") for n in nodes[:6]):
            # Prefer a complete component to an equally informative inner wrapper.
            score *= 1.1
        if UTILITY_CLASS.match(selector.rsplit(".", 1)[-1]):
            score *= 0.95  # on a tie, prefer a class that names the content
        if score > 0:
            scored.append((score, selector, nodes))
    scored.sort(key=lambda entry: (-entry[0], entry[1].count(" "), len(entry[1]), entry[1]))

    accepted: set = set()  # elements already covered by a better suggestion
    table_rows = any(result["kind"] == "table" for result in results)
    for score, selector, nodes in scored[:15]:
        elements = [n.root for n in nodes]
        if table_rows and elements[0].tag == "tr":
            continue
        # Skip the same list again, or just a smaller part of each item (e.g. its title link).
        if all(e in accepted or any(a in accepted for a in e.iterancestors()) for e in elements):
            continue
        fields = _fields_for(nodes, base_of(page, url))
        if not fields:
            continue
        accepted.update(elements)
        rows = extract_rows(html, url, selector, fields)
        results.append({"kind": "list", "item_selector": selector, "fields": fields,
                        "count": len(rows), "rows": rows[:5], "score": score})
        if len(results) >= limit + 2:
            break

    unique, seen = [], set()
    for result in sorted(results, key=lambda r: (-r["score"], r["item_selector"].count(" "))):
        # The same links (or first column) means the same list found another way.
        link = next((f.name for f in result["fields"] if f.type == "link"), result["fields"][0].name)
        signature = (result["count"], tuple(row.get(link) for row in result["rows"]))
        if signature not in seen:
            seen.add(signature)
            unique.append(result)
    return [
        {"kind": r["kind"], "item_selector": r["item_selector"], "count": r["count"], "rows": r["rows"],
         "fields": [f.model_dump() for f in r["fields"]]}
        for r in unique[:limit]
    ]
