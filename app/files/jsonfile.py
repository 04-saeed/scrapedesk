"""JSON and JSON Lines files.

A file that is a list of records (the usual shape of a data download) is read one record at a time, so its size
doesn't matter. Any other JSON has to be read whole, which is why that has a size limit (MAX_JSON_MB). Records become
rows: nested objects turn into columns named like address.city, and lists become text.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from app.engine import api_extract
from app.files import tabular, text
from app.files.errors import FileProblem
from app.files.limits import Limits, megabytes

SAMPLE_RECORDS = 1000
MAX_DEPTH = 4
MAX_COLUMNS = 300
READ_SIZE = 1024 * 1024
JSON_WHITESPACE = " \t\r\n\ufeff"


@dataclass
class Layout:
    encoding: text.Encoding
    shape: str  # "array" (a list of records), "lines" (JSON Lines) or "document" (anything else)
    item_path: str = ""  # where the records are inside a "document"
    candidates: list[dict] = field(default_factory=list)  # lists of records found in a "document"
    chosen: bool = False  # the person named the item path (it was not found by ScrapeDesk)


# ---------------------------------------------------------------- reading records

def _first_character(path: Path, encoding: text.Encoding) -> str:
    with text.open_text(path, encoding) as handle:
        while chunk := handle.read(4096):
            stripped = chunk.lstrip(JSON_WHITESPACE)
            if stripped:
                return stripped[0]
    raise FileProblem("The file is empty.", "missing")


def stream_array(handle, read_size: int = READ_SIZE) -> Iterator:
    """The items of a JSON array at the top of a text stream, one at a time, without holding the whole array."""
    decoder = json.JSONDecoder()
    buffer = ""
    position = 0
    at_end = False

    def fill(size: int) -> None:
        nonlocal buffer, position, at_end
        chunk = handle.read(size)
        if not chunk:
            at_end = True
            return
        buffer = buffer[position:] + chunk
        position = 0

    def skip(characters: str) -> bool:
        """Move past `characters`. False if the text ends first."""
        nonlocal position
        while True:
            while position < len(buffer) and buffer[position] in characters:
                position += 1
            if position < len(buffer):
                return True
            if at_end:
                return False
            fill(read_size)

    if not skip(JSON_WHITESPACE):
        raise FileProblem("The file is empty.", "missing")
    if buffer[position] != "[":
        raise FileProblem("This JSON file isn't a list of records.", "damaged")
    position += 1
    after_comma = needs_comma = False
    cut_off = FileProblem("The JSON list is cut off: it never closes.", "damaged")
    while True:
        if not skip(JSON_WHITESPACE):
            raise cut_off
        character = buffer[position]
        if character == "]":
            if after_comma:
                raise FileProblem("The JSON list has a comma before its closing bracket.", "damaged")
            return
        if needs_comma:
            if character != ",":
                raise FileProblem("The JSON list is missing a comma between two records.", "damaged")
            position += 1
            after_comma, needs_comma = True, False
            continue
        size = read_size
        while True:
            try:
                value, end = decoder.raw_decode(buffer, position)
            except json.JSONDecodeError as error:
                if at_end:
                    raise FileProblem(f"The JSON can't be read near character {error.pos + 1}: {error.msg}.",
                                      "damaged") from error
            except RecursionError as error:
                raise FileProblem("The JSON is nested too deeply to read.", "damaged") from error
            else:
                # A number that ends exactly where the text read so far ends may go on in the next piece.
                if at_end or (end < len(buffer) and buffer[end] not in "0123456789.eE+-"):
                    break
            size *= 2  # a record bigger than the piece read so far: read more at once
            fill(size)
        position = end
        after_comma, needs_comma = False, True
        yield value


def stream_lines(handle, counts: Counter) -> Iterator:
    for line in handle:
        line = line.strip(JSON_WHITESPACE)
        if not line:
            continue
        try:
            yield json.loads(line)
        except (ValueError, RecursionError):
            counts["bad_lines"] += 1


def _load_document(path: Path, encoding: text.Encoding, limits: Limits):
    size = path.stat().st_size
    if size > limits.json_bytes:
        raise FileProblem(
            f"This JSON file is {megabytes(size)}, and it isn't a plain list of records, so it has to be read whole. "
            f"The limit for that is {megabytes(limits.json_bytes)} (MAX_JSON_MB). Convert it to JSON Lines or CSV, or raise the limit.",
            "too_large")
    try:
        with text.open_text(path, encoding) as handle:
            return json.loads(handle.read())
    except RecursionError as error:
        raise FileProblem("The JSON is nested too deeply to read.", "damaged") from error
    except ValueError as error:
        raise FileProblem(f"This isn't valid JSON ({error}).", "damaged") from error


def _candidates(data) -> list[dict]:
    found = []
    seen: set[str] = set()
    for path, items in sorted(api_extract._find_arrays(data), key=lambda c: (-len(c[1]), c[0].count("."))):
        if path in seen:
            continue
        seen.add(path)
        found.append({"path": path, "count": len(items)})
        if len(found) >= 8:
            break
    return found


def analyze(path: Path, kind: str = "json", item_path: str = "", encoding: str = "",
            limits: Limits | None = None) -> Layout:
    limits = limits or Limits.current()
    found = text.chosen(encoding) if encoding else text.detect(path)
    if kind == "jsonl":
        return Layout(found, "lines")
    first = _first_character(path, found)
    if first == "[" and not item_path:
        return Layout(found, "array")
    data = _load_document(path, found, limits)
    candidates = _candidates(data)
    if item_path:
        api_extract.check_json_path(item_path)
    elif isinstance(data, list):
        return Layout(found, "array")
    elif not candidates and (empty := _empty_lists(data)):
        # An answer such as {"items": [], "total": 0} is a list of records that happens to be empty, not one record.
        raise FileProblem(f"The list '{empty[0]}' in this file is empty, so there are no records to read.", "missing")
    return Layout(found, "document", item_path or (candidates[0]["path"] if candidates else ""), candidates,
                  chosen=bool(item_path))


# What the list of records is usually called in an answer that wraps it ({"items": [...], "total": 5}). Only an empty
# list with one of these names counts as "no records": an object with, say, an empty "tags" list is one record.
COLLECTION_NAMES = {"items", "results", "data", "records", "rows", "entries", "list", "features", "hits", "values",
                    "elements", "content", "docs", "documents", "resources", "objects", "nodes", "edges", "files",
                    "products", "users", "orders", "events", "issues", "repos", "pages", "posts", "articles",
                    "children", "collection", "datasets", "datasources", "organizations", "people", "locations"}


def _empty_lists(data, prefix: str = "", depth: int = 0) -> list[str]:
    """Where a document has an empty list of records (looked for in the first two levels)."""
    found = []
    if isinstance(data, dict) and depth < 2:
        for key, value in data.items():
            if isinstance(value, list) and not value and str(key).lower() in COLLECTION_NAMES:
                found.append(f"{prefix}{key}")
            elif isinstance(value, dict):
                found.extend(_empty_lists(value, f"{prefix}{key}.", depth + 1))
    return found


# ---------------------------------------------------------------- records into rows

def _scalar(value) -> bool:
    return not isinstance(value, (dict, list))


def flatten(value, prefix: str = "", out: dict | None = None, depth: int = 0) -> dict[str, str]:
    """One record as {column: text}: nested objects become address.city, lists of plain values become "a; b", and
    anything more complicated stays as JSON text, so nothing is thrown away."""
    out = {} if out is None else out
    if isinstance(value, dict):
        for key, entry in value.items():
            name = f"{prefix}{key}"
            if isinstance(entry, dict) and entry and depth < MAX_DEPTH:
                flatten(entry, f"{name}.", out, depth + 1)
            elif isinstance(entry, list) and entry and all(_scalar(item) for item in entry):
                out[name] = "; ".join(tabular.cell_text(item) for item in entry)
            elif isinstance(entry, (dict, list)):
                out[name] = json.dumps(entry, ensure_ascii=False) if entry else ""
            else:
                out[name] = tabular.cell_text(entry)
    elif isinstance(value, list):
        for position, entry in enumerate(value, start=1):
            out[f"{prefix}column_{position}"] = tabular.cell_text(entry) if _scalar(entry) \
                else json.dumps(entry, ensure_ascii=False)
    else:
        out[f"{prefix}value" if prefix else "value"] = tabular.cell_text(value)
    return out


def _feature(item):
    """A GeoJSON feature is its properties, plus what kind of shape it has and the shape itself."""
    if isinstance(item, dict) and item.get("type") == "Feature" and isinstance(item.get("properties"), dict):
        geometry = item.get("geometry") or {}
        return {**item["properties"], "geometry_type": (geometry or {}).get("type", ""),
                "geometry": json.dumps(geometry, ensure_ascii=False) if geometry else ""}
    return item


def open_table(path: Path, layout: Layout, limits: Limits | None = None) -> tabular.Table:
    limits = limits or Limits.current()
    counts: Counter = Counter()
    handle = None
    if layout.shape == "document":
        data = _load_document(path, layout.encoding, limits)
        records: Iterator = iter(api_extract.extract_items(data, layout.item_path))
        del data
    else:
        handle = text.open_text(path, layout.encoding)
        records = stream_array(handle) if layout.shape == "array" else stream_lines(handle, counts)
    deferred: FileProblem | None = None
    try:
        head, columns = [], {}
        try:
            for record in records:
                flat = flatten(_feature(record))
                head.append(flat)
                for name in flat:
                    if name not in columns and len(columns) < MAX_COLUMNS:
                        columns[name] = None
                if len(head) >= SAMPLE_RECORDS:
                    break
        except FileProblem as problem:
            if not head:
                raise
            deferred = problem  # the file breaks after some good records: they are delivered, then this is raised
        if not head:
            if layout.chosen:
                offers = [entry["path"] for entry in layout.candidates[:5]]
                raise FileProblem(f"Nothing was found at the item path '{layout.item_path}'. " +
                                  (f"Lists of records in this file: {', '.join(offers)}. " if offers else "") +
                                  "Change the path, or clear it to let ScrapeDesk look.", "option")
            raise FileProblem("No records were found in this file: it doesn't seem to hold a list of records.", "missing")
    except BaseException:
        if handle:
            handle.close()
        raise
    names = list(columns)
    shown = tabular.unique_names(names)

    def rows():
        try:
            for flat in head:
                yield [tabular.limit_cell(flat.get(name, ""), limits.cell_chars, counts) for name in names]
            if deferred:
                raise deferred
            for record in records:
                flat = flatten(_feature(record))
                for name in flat:
                    if name not in columns:
                        counts["unseen_columns"] += 1
                        break
                yield [tabular.limit_cell(flat.get(name, ""), limits.cell_chars, counts) for name in names]
        finally:
            if handle:
                handle.close()

    info = {"shape": layout.shape, "item_path": layout.item_path, "candidates": layout.candidates,
            "encoding": layout.encoding.name, "encoding_label": layout.encoding.label,
            "source_names": dict(zip(shown, names))}
    return tabular.Table(shown, rows(), info, counts, close=handle.close if handle else None)
