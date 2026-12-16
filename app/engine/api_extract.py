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
            found.extend(_find_arrays(value, f"{path}.{key}" if path else key))
    elif isinstance(data, list):
        for entry in data[:1]:  # peek one level into the first item only, keeps this cheap
            found.extend(_find_arrays(entry, path))
    return found


def _fields_for(sample: dict) -> list[_JsonRule]:
    fields = []
    for key, value in sample.items():
        if not isinstance(value, (dict, list)):
            fields.append(_JsonRule(_clean_name(key), key))
        elif isinstance(value, dict):
            for subkey, subvalue in value.items():
                if not isinstance(subvalue, (dict, list)):
                    fields.append(_JsonRule(_clean_name(f"{key}_{subkey}"), f"{key}.{subkey}"))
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
