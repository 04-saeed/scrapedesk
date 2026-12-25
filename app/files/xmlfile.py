"""XML files: the repeating element becomes the rows.

The file is parsed with defusedxml, which refuses entity definitions and references to other files (the billion-laughs
and "XXE" attacks), and it is read as a stream: each record is turned into a row and thrown away, so the size of the
file doesn't matter. Columns are named after the element: <book id="7"><title>X</title></book> gives the columns
@id and title; a nested <author><name>Y</name></author> gives author.name; an attribute of a child is price@currency.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from app.files import tabular
from app.files.errors import FileProblem
from app.files.limits import Limits

ANALYZE_ELEMENTS = 200_000  # how much of the file is looked at to find the repeating element
SAMPLE_RECORDS = 1000
MAX_DEPTH = 200
MAX_FLAT_DEPTH = 4
MAX_COLUMNS = 300


@dataclass
class Layout:
    record_path: str
    root: str = ""
    candidates: list[dict] = field(default_factory=list)


def local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _refuse(error: BaseException) -> FileProblem:
    name = type(error).__name__
    if name in ("EntitiesForbidden", "DTDForbidden", "ExternalReferenceForbidden"):
        return FileProblem("This XML file defines entities or refers to other files, which is how programs that read "
                           "XML are attacked. ScrapeDesk did not read it.", "unsafe")
    if isinstance(error, ParseError):
        return FileProblem(f"This isn't well-formed XML ({error}).", "damaged")
    return FileProblem(f"This XML file can't be read ({name}: {error}).", "damaged")


def _events(path: Path, events: tuple[str, ...]):
    from defusedxml.ElementTree import iterparse

    handle = open(path, "rb")
    try:
        yield from iterparse(handle, events=events, forbid_dtd=False, forbid_entities=True, forbid_external=True)
    finally:
        handle.close()


def analyze(path: Path, record_path: str = "") -> Layout:
    counts: Counter = Counter()
    child_names: dict[str, set[str]] = defaultdict(set)
    with_attributes: set[str] = set()
    stack: list[str] = []
    root = ""
    seen = 0
    try:
        for event, element in _events(path, ("start", "end")):
            if event == "start":
                stack.append(local(element.tag))
                if len(stack) > MAX_DEPTH:
                    raise FileProblem("This XML is nested too deeply to read.", "damaged")
                where = "/".join(stack)
                root = root or stack[0]
                counts[where] += 1
                if len(stack) > 1:
                    child_names["/".join(stack[:-1])].add(stack[-1])
                if element.attrib:
                    with_attributes.add(where)
                seen += 1
                if seen >= ANALYZE_ELEMENTS:
                    break
            else:
                stack.pop()
                element.clear()
    except FileProblem:
        raise
    except Exception as error:
        if seen == 0 or not isinstance(error, ParseError):
            raise _refuse(error) from error
    if not counts:
        raise FileProblem("The XML file has no elements in it.", "missing")
    candidates = _candidates(counts, child_names, with_attributes)
    if record_path:
        return Layout(record_path.strip("/"), root, candidates)
    return Layout(candidates[0]["path"] if candidates else root, root, candidates)


def _candidates(counts: Counter, child_names: dict[str, set[str]], with_attributes: set[str]) -> list[dict]:
    """The elements that repeat, best guess first.

    A record is an element that repeats and is made of several different fields (<book> with <title>, <price>...). An
    element whose children all have the same name is only a container (<page> holding <item>s). Among records the
    outermost one wins unless it is far rarer than a deeper one (a handful of <section>s around thousands of <row>s).
    """
    repeated = {where: number for where, number in counts.items() if number >= 2}
    if not repeated:
        return []
    strong = {w: n for w, n in repeated.items() if len(child_names.get(w, ())) >= 2}
    weak = {w: n for w, n in repeated.items() if w in child_names or w in with_attributes}
    pool = strong or weak or repeated
    biggest = max(pool.values())
    eligible = [w for w, n in pool.items() if n * 4 >= biggest]
    best = min(eligible, key=lambda w: (w.count("/"), -pool[w], w))
    others = sorted((w for w in repeated if w != best), key=lambda w: (-int(w in strong), -repeated[w], w.count("/"), w))
    return [{"path": w, "count": repeated[w]} for w in [best, *others][:8]]


# ---------------------------------------------------------------- one element into columns

def _text(element: Element) -> str:
    return " ".join((element.text or "").split())


def _add(out: dict, prefix: str, element: Element, depth: int) -> None:
    children = list(element)
    if not children:
        out[prefix] = _text(element)  # the element's own text first, then its attributes: price, price@currency
    elif depth >= MAX_FLAT_DEPTH:
        out[prefix] = _text(element) or json.dumps(_simple(element), ensure_ascii=False)
    for key, value in element.attrib.items():
        out[f"{prefix}@{local(key)}"] = value
    if not children or depth >= MAX_FLAT_DEPTH:
        return
    if _text(element):
        out[f"{prefix}#text"] = _text(element)
    _children(out, f"{prefix}.", children, depth + 1)


def _simple(element: Element):
    children = list(element)
    if not children and not element.attrib:
        return _text(element)
    result: dict = {f"@{local(k)}": v for k, v in element.attrib.items()}
    if not children:
        result["#text"] = _text(element)
        return result
    for child in children:
        result.setdefault(local(child.tag), []).append(_simple(child))
    return {key: value[0] if isinstance(value, list) and len(value) == 1 else value for key, value in result.items()}


def _children(out: dict, prefix: str, children: list[Element], depth: int) -> None:
    groups: dict[str, list[Element]] = defaultdict(list)
    for child in children:
        groups[local(child.tag)].append(child)
    for name, group in groups.items():
        if len(group) == 1:
            _add(out, f"{prefix}{name}", group[0], depth)
        elif all(not list(child) and not child.attrib for child in group):
            out[f"{prefix}{name}"] = "; ".join(_text(child) for child in group)
        else:
            out[f"{prefix}{name}"] = json.dumps([_simple(child) for child in group], ensure_ascii=False)


def flatten(record: Element) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in record.attrib.items():
        out[f"@{local(key)}"] = value
    children = list(record)
    if not children:
        out[local(record.tag)] = _text(record)
        return out
    if _text(record):
        out["#text"] = _text(record)
    _children(out, "", children, 1)
    return out


# ---------------------------------------------------------------- the rows

def records(path: Path, record_path: str) -> Iterator[dict[str, str]]:
    """The matching elements of the file, one at a time, each as {column: text}."""
    wanted = record_path.strip("/")
    exact = "/" in wanted
    stack: list[str] = []
    elements: list[Element] = []
    record_depth = 0  # how deep the record we are inside starts; 0 when we are not inside one
    try:
        for event, element in _events(path, ("start", "end")):
            if event == "start":
                stack.append(local(element.tag))
                elements.append(element)
                if len(stack) > MAX_DEPTH:
                    raise FileProblem("This XML is nested too deeply to read.", "damaged")
                if not record_depth:
                    where = "/".join(stack)
                    if where == wanted or (not exact and stack[-1] == wanted) or (exact and where.endswith("/" + wanted)):
                        record_depth = len(stack)
                continue
            depth = len(stack)
            stack.pop()
            elements.pop()
            if record_depth and depth > record_depth:
                continue  # part of the record being read: released together with it
            if record_depth == depth:
                record_depth = 0
                yield flatten(element)
            element.clear()
            if elements:
                elements[-1].remove(element)  # nothing outside a record is needed: do not let it pile up
    except FileProblem:
        raise
    except Exception as error:
        raise _refuse(error) from error


def open_table(path: Path, layout: Layout, limits: Limits | None = None) -> tabular.Table:
    limits = limits or Limits.current()
    counts: Counter = Counter()
    source = records(path, layout.record_path)
    head: list[dict[str, str]] = []
    columns: dict[str, None] = {}
    deferred: FileProblem | None = None
    try:
        for flat in source:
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
        raise FileProblem(f"No '{layout.record_path}' elements were found in this XML file. Check the record name.",
                          "missing")
    names = list(columns)
    shown = tabular.unique_names(names)

    def rows():
        for flat in head:
            yield [tabular.limit_cell(flat.get(name, ""), limits.cell_chars, counts) for name in names]
        if deferred:
            raise deferred
        for flat in source:
            if any(name not in columns for name in flat):
                counts["unseen_columns"] += 1
            yield [tabular.limit_cell(flat.get(name, ""), limits.cell_chars, counts) for name in names]

    info = {"record_path": layout.record_path, "root": layout.root, "candidates": layout.candidates,
            "source_names": dict(zip(shown, names))}
    return tabular.Table(shown, rows(), info, counts, close=source.close)
