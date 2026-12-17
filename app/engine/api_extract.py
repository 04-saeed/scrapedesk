"""Turn a JSON API response (or a page's JSON-LD block) into rows, using JMESPath.

Pure functions (no network, no database), same philosophy as extract.py. JMESPath
is the JSON equivalent of a CSS selector here: "orders[*].total",
"address.city", "tags[0]" all just work, including nested objects and arrays.
"""

import json
import re
from collections import namedtuple

import jmespath
from jmespath.exceptions import JMESPathError
from parsel import Selector

from app.engine.extract import select

# A one-off field rule for internal use (detect_json's suggestions), without
# importing JsonFieldRule from app.models - same reasoning as extract.py's _Rule.
_JsonRule = namedtuple("_JsonRule", "name path")

MIN_ITEMS = 2
MAX_FIELDS = 10


def check_json_path(path: str) -> None:
    """Raise ValueError with a readable message if the path cannot be parsed."""
    if not path:
        return
    try:
        jmespath.compile(path)
    except JMESPathError as error:
        raise ValueError(f"'{path}' is not a valid JSON path") from error


def _flatten(value) -> str:
    """Turn a JSON value into export-friendly text: scalars as-is, objects and
    arrays as compact JSON text (so nested data isn't silently dropped)."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def extract_value(item, path: str) -> str:
    if not path:
        return _flatten(item)
    try:
        value = jmespath.search(path, item)
    except JMESPathError:
        return ""
    return _flatten(value)


def extract_items(data, item_path: str) -> list:
    """The list of items to turn into rows. A single object becomes a one-item list."""
    found = data
    if item_path:
        try:
            found = jmespath.search(item_path, data)
        except JMESPathError:
            return []
    if found is None:
        return []
    return found if isinstance(found, list) else [found]


def extract_rows(data, item_path: str, rules) -> list[dict]:
    rows = []
    for item in extract_items(data, item_path):
        row = {rule.name: extract_value(item, rule.path) for rule in rules}
        if any(row.values()):
            rows.append(row)
    return rows


def find_json_ld(html: str) -> list:
    """All JSON-LD blocks on an HTML page (schema.org structured data), parsed.
    Several <script> tags, or one holding a list, both become a flat list."""
    blocks = []
    for text in Selector(text=html).css('script[type="application/ld+json"]::text').getall():
        try:
            parsed = json.loads(text)
        except ValueError:
            continue
        blocks.extend(parsed) if isinstance(parsed, list) else blocks.append(parsed)
    return blocks


def _clean_name(key: str) -> str:
    name = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
    return name[:30] or "value"


def _find_arrays(data, path: str = "") -> list[tuple[str, list]]:
    """Every non-empty list of similarly-shaped objects found in the data, with
    the JMESPath that reaches it - candidates for "the items"."""
    found = []
    if isinstance(data, list) and len(data) >= MIN_ITEMS and all(isinstance(entry, dict) for entry in data):
        found.append((path, data))
    if isinstance(data, dict):
        for key, value in data.items():
            found.extend(_find_arrays(value, key_path(path, str(key))))
    elif isinstance(data, list):
        for entry in data[:1]:  # peek one level into the first item only, keeps this cheap
            found.extend(_find_arrays(entry, path))
    return found


def _fields_for(sample: dict) -> list[_JsonRule]:
    fields = []
    for key, value in sample.items():
        path = key_path("", str(key))
        if not isinstance(value, (dict, list)):
            fields.append(_JsonRule(_clean_name(str(key)), path))
        elif isinstance(value, dict):
            for subkey, subvalue in value.items():
                if not isinstance(subvalue, (dict, list)):
                    fields.append(_JsonRule(_clean_name(f"{key}_{subkey}"), key_path(path, str(subkey))))
        if len(fields) >= MAX_FIELDS:
            break
    return fields[:MAX_FIELDS]


def detect_json(data, limit: int = 3) -> list[dict]:
    """Guess the item list and its fields, the JSON equivalent of detect.py's
    HTML heuristics. Returns up to `limit` suggestions, longest list first."""
    candidates = sorted(_find_arrays(data), key=lambda c: (-len(c[1]), c[0].count(".")))
    results, seen_lengths = [], set()
    for path, items in candidates:
        if len(items) in seen_lengths:
            continue  # the same list found again through a different path
        seen_lengths.add(len(items))
        fields = _fields_for(items[0])
        if not fields:
            continue
        rows = extract_rows(data, path, fields)
        if not rows:
            continue
        results.append({"kind": "json", "item_path": path,
                        "fields": [{"name": f.name, "path": f.path} for f in fields],
                        "count": len(rows), "rows": rows[:5]})
        if len(results) >= limit:
            break
    return results


# ---------------------------------------------------------------- JSON inside a web page

# Scripts that hold data and are not code: <script type="application/json">, and the ids frameworks use.
_DATA_SCRIPT_IDS = {"__NEXT_DATA__", "__NUXT_DATA__", "__NUXT__", "__APOLLO_STATE__", "__INITIAL_STATE__",
                    "__PRELOADED_STATE__", "__REDUX_STATE__"}
_NOT_DATA_TYPES = ("ld+json", "importmap", "speculationrules")  # JSON-LD has its own source
# window.__STATE__ = {...};   self["x"] = [...];   var data = {...};
_ASSIGNMENT = re.compile(r"""(?:(?:window|self|globalThis)\s*(?:\.\s*[A-Za-z_$][\w$]*|\[\s*["'][^"']+["']\s*\])|"""
                         r"""\b(?:var|let|const)\s+[A-Za-z_$][\w$]*)\s*=\s*(?=[\[{])""")
MAX_SCRIPT_CHARS = 5_000_000


def _parse_script(text: str):
    """The JSON in a script's text: the whole text, or the object/array a `name = {...};` assignment holds.
    The script is only read as text - it is never run. Returns (data, kind) or (None, "")."""
    text = text.strip()
    if not text or len(text) > MAX_SCRIPT_CHARS:
        return None, ""
    try:
        return json.loads(text), "json"
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for match in _ASSIGNMENT.finditer(text):
        try:
            data, _ = decoder.raw_decode(text, match.end())
        except ValueError:
            continue
        if isinstance(data, (dict, list)) and data:
            return data, "assignment"
    return None, ""


def _css_path(element) -> str:
    """A CSS selector that finds this element again: its id, or the chain of tags with their position."""
    identifier = element.get("id")
    if identifier and re.fullmatch(r"[A-Za-z_][\w-]*", identifier):
        return f"script#{identifier}"
    parts = []
    node = element
    while node is not None and isinstance(node.tag, str):
        siblings = [other for other in (node.getparent() if node.getparent() is not None else [node])
                    if other.tag == node.tag]
        position = siblings.index(node) + 1 if len(siblings) > 1 else 0
        parts.append(f"{node.tag}:nth-of-type({position})" if position else node.tag)
        node = node.getparent()
    return " > ".join(reversed(parts))


def embedded_blocks(html: str) -> list[dict]:
    """Every <script> on the page that holds JSON data, for choosing one: {selector, label, bytes, data}."""
    found = []
    for script in Selector(text=html).xpath("//script"):
        element = script.root
        text = element.text or ""
        kind_of_type = (element.get("type") or "").lower()
        if any(word in kind_of_type for word in _NOT_DATA_TYPES):
            continue
        identifier = element.get("id") or ""
        looks_like_data = "json" in kind_of_type or identifier in _DATA_SCRIPT_IDS
        if not looks_like_data and not _ASSIGNMENT.search(text[:20_000]):
            continue
        data, kind = _parse_script(text)
        if data is None:
            continue
        label = f"script#{identifier}" if identifier else ("a JSON script" if kind == "json" else "a script with data in it")
        found.append({"selector": _css_path(element), "label": f"{label} ({len(text.encode('utf-8')) // 1024 or 1} KB)",
                      "bytes": len(text.encode("utf-8")), "data": data})
    return found


def find_embedded_json(html: str, selector: str = ""):
    """The JSON that a web page carries inside a <script> tag (the way many sites hand their data to the
    page), or None. With a `selector` (CSS or XPath) it reads that element; without one it looks at the
    scripts that hold data: <script type="application/json">, __NEXT_DATA__ and the like, and
    `window.__STATE__ = {...}` assignments. One block gives its data, several give a list of blocks."""
    if selector:
        blocks = []
        for node in select(Selector(text=html), selector):
            root = getattr(node, "root", None)
            text = root if isinstance(root, str) else "".join(root.itertext()) if root is not None else ""
            data, _ = _parse_script(text)
            if data is not None:
                blocks.append(data)
    else:
        blocks = [block["data"] for block in embedded_blocks(html)]
    if not blocks:
        return None
    return blocks[0] if len(blocks) == 1 else blocks


class NoJson(ValueError):
    """The response has no JSON to read fields from. The message is for the person."""


def load_data(text: str, source: str = "response", selector: str = ""):
    """The JSON to read fields from, by where it is: the response itself, a page's JSON-LD block, or the
    JSON inside a page's <script> tag. Raises NoJson with a plain explanation."""
    if source == "json_ld":
        return find_json_ld(text)
    if source == "embedded":
        data = find_embedded_json(text, selector)
        if data is None:
            raise NoJson("No JSON was found inside this page" + (f" at '{selector}'" if selector else "")
                         + ". ScrapeDesk looked for <script type=\"application/json\"> blocks, __NEXT_DATA__ and "
                           "window.name = {...} assignments. Check the address, or enter the selector of the script "
                           "that holds the data.")
        return data
    try:
        return json.loads(text)
    except ValueError:
        if text.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
            raise NoJson("The address returned a web page, not JSON. Check the address, or use Fast or Browser "
                         "mode, or the 'JSON-LD' / 'embedded JSON' source for data inside a page.") from None
        raise NoJson("The response wasn't valid JSON. Check the address and the request.") from None


# ---------------------------------------------------------------- the JSON tree

_PLAIN_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
TREE_MAX_DEPTH = 10
TREE_MAX_NODES = 2500
TREE_ARRAY_PEEK = 3  # items of an array that are opened; the rest are only counted
TREE_TEXT_LIMIT = 160


def key_path(parent: str, key: str) -> str:
    """The JMESPath for `key` inside `parent`. A name with a dash, a space or anything else that is not a
    plain identifier is written in quotes, which is how JMESPath spells it."""
    part = key if _PLAIN_KEY.fullmatch(key) else json.dumps(key, ensure_ascii=False)
    return f"{parent}.{part}" if parent else part


def _scalar_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    return "string"


def json_tree(data) -> dict:
    """The data as a tree to show and click: every node has its `path` (a JMESPath), `type` and a short
    `preview`; objects and arrays have `children`. Large data is cut down - arrays open their first
    items and say how many there are in all, long text is shortened - so the tree is always small.
    `item_list` marks an array of objects: a good candidate for "the items"."""
    budget = {"nodes": 0, "cut": False}

    def build(value, path: str, key: str, depth: int) -> dict:
        budget["nodes"] += 1
        if isinstance(value, dict):
            node = {"key": key, "path": path, "type": "object", "count": len(value), "children": []}
            if depth >= TREE_MAX_DEPTH:
                budget["cut"] = True
                return node
            for name, child in value.items():
                if budget["nodes"] >= TREE_MAX_NODES:
                    budget["cut"] = True
                    break
                node["children"].append(build(child, key_path(path, str(name)), str(name), depth + 1))
            return node
        if isinstance(value, list):
            node = {"key": key, "path": path, "type": "array", "count": len(value), "children": [],
                    "item_list": bool(value) and all(isinstance(entry, dict) for entry in value)}
            if depth >= TREE_MAX_DEPTH:
                budget["cut"] = True
                return node
            for index, child in enumerate(value[:TREE_ARRAY_PEEK]):
                if budget["nodes"] >= TREE_MAX_NODES:
                    budget["cut"] = True
                    break
                node["children"].append(build(child, f"{path}[{index}]", f"[{index}]", depth + 1))
            return node
        text = _flatten(value)
        shortened = len(text) > TREE_TEXT_LIMIT
        return {"key": key, "path": path, "type": _scalar_type(value),
                "preview": text[:TREE_TEXT_LIMIT] + ("..." if shortened else "")}

    tree = build(data, "", "(response)", 0)
    tree["cut"] = budget["cut"]
    return tree
