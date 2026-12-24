"""From a file the person chose (an upload or a web address) to a table, whatever the kind of file.

`open_file` is the one door: it finds the file, unwraps .gz and ZIP safely, finds out what the file really is from its
contents (never from its name), and hands it to the reader for that kind. `inspect` uses it to show a preview and the
choices a file offers (sheets, ZIP members, encoding, columns ...); the importer uses it to read every row.
"""

from __future__ import annotations

import shutil
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app.files import (csvfile, discover, fetch, jsonfile, pdffile, safezip, sniff, store, tabular, text, xlsxfile,
                       xmlfile)
from app.files.errors import FileProblem
from app.files.limits import Limits

MAX_UNWRAP = 2  # a .gz holding a ZIP, a ZIP holding a .gz: more layers than that is refused
PREVIEW_SAMPLE = 200  # rows looked at to tell numbers from text and to show example values
NOISE = ("__macosx/", "thumbs.db", ".ds_store", "desktop.ini")


@dataclass
class Options:
    """What the person chose about the file and how to read it. Empty values mean "work it out"."""

    file_id: str = ""
    url: str = ""
    headers: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    auth_type: str = "none"
    obey_robots: bool = True
    member: str = ""
    sheet: str = ""
    encoding: str = ""
    delimiter: str = ""
    header: str = "auto"
    skip_rows: int | None = None
    item_path: str = ""
    pdf_mode: str = ""
    pdf_strategy: str = "lines"
    pages: str = ""
    ocr: bool = False
    ocr_language: str = "eng"
    cache_token: str = ""

    @classmethod
    def from_settings(cls, settings, cache_token: str = "") -> "Options":
        return cls(file_id=settings.file_id, url=settings.start_url, headers=dict(settings.api_headers),
                   params=dict(settings.api_params), auth_type=settings.api_auth_type, obey_robots=settings.obey_robots,
                   member=settings.file_member, sheet=settings.file_sheet, encoding=settings.file_encoding,
                   delimiter=settings.file_delimiter, header=settings.file_header, skip_rows=settings.file_skip_rows,
                   item_path=settings.file_item_path, pdf_mode=settings.file_pdf_mode,
                   pdf_strategy=settings.file_pdf_strategy, pages=settings.file_pages, ocr=settings.file_ocr,
                   ocr_language=settings.file_ocr_language, cache_token=cache_token)

    def without_secrets(self) -> dict:
        return {name: value for name, value in self.__dict__.items() if name not in ("headers", "params")}


class PageNotData(FileProblem):
    """The address gave a web page. `links` are the data files that page offers."""

    def __init__(self, links: list[dict]):
        super().__init__("This address gives a web page, not a data file." +
                         (" Choose one of the files it offers." if links else
                          " Open the page in your browser, find the download link and use that address."), "page")
        self.links = links


class NeedsMember(Exception):
    """A ZIP that holds several files and none was chosen."""

    def __init__(self, members: list[safezip.Member]):
        super().__init__("This ZIP holds several files. Choose which one to read.")
        self.members = members


@dataclass
class Acquired:
    path: Path
    name: str
    content_type: str
    url: str
    size: int
    label: str  # what rows are stamped with as their source: upload:<name> or the address


@dataclass
class Opened:
    table: tabular.Table
    kind: str
    name: str
    chain: list[str] = field(default_factory=list)  # how the file was unwrapped: gzip, zip:<member>
    members: list[safezip.Member] | None = None
    member: str = ""
    sheets: list[xlsxfile.Sheet] | None = None
    sheet: str = ""
    layout: dict = field(default_factory=dict)
    estimated_rows: int | None = None


# ---------------------------------------------------------------- finding the file

def acquire(options: Options, work: Path, limits: Limits) -> Acquired:
    if options.file_id:
        path, record = store.locate(options.file_id)
        return Acquired(path, record["name"], "", "", record["size"], f"upload:{record['name']}")
    if not options.url:
        raise FileProblem("Upload a file, or enter the address of a data file.", "missing")
    if options.cache_token:
        cached = store.cache_get(options.cache_token)
        if cached:
            path, meta = cached
            return Acquired(path, meta["name"], meta["content_type"], meta["url"], path.stat().st_size, options.url)
    got = fetch.download(options.url, work, options.headers, options.params, options.obey_robots, limits,
                         options.auth_type)
    path = got.path
    if options.cache_token:
        path = store.cache_put(options.cache_token, got.path, {"name": got.name, "content_type": got.content_type,
                                                               "url": got.url})
    return Acquired(path, got.name, got.content_type, got.url, got.size, options.url)


# ---------------------------------------------------------------- unwrapping

def _noise(name: str) -> bool:
    lowered = name.lower()
    base = lowered.rsplit("/", 1)[-1]
    return lowered.startswith(NOISE[0]) or base in NOISE[1:] or base.startswith(("~$", "._"))


def choose_member(members: list[safezip.Member], wanted: str) -> safezip.Member:
    if wanted:
        for member in members:
            if member.name == wanted:
                return member
        raise FileProblem(f"The ZIP has no file called '{wanted}'.", "option")
    usable = [member for member in members if member.usable and not _noise(member.name)]
    readable = [member for member in usable if member.kind in sniff.READABLE]
    if len(readable) == 1:
        return readable[0]
    if len(readable) > 1:
        raise NeedsMember(members)
    # Nothing has a known data ending. A file whose name says nothing (no ending) may still turn out to be data when
    # its contents are looked at; a picture, a Word file or an old .xls never will.
    maybe = [member for member in usable if not safezip.never_data(member.name)]
    if len(maybe) == 1:
        return maybe[0]
    if not maybe:
        problems = {member.problem for member in members if member.problem}
        held = [member.name for member in members if not _noise(member.name)][:5]
        raise FileProblem("This ZIP has no data file ScrapeDesk can read" +
                          (f" (it holds: {', '.join(held)})" if held else "") +
                          (f". Problems: {'; '.join(sorted(problems))}" if problems else "") + ".",
                          "unsupported" if not problems else "unsafe")
    raise NeedsMember(members)


def unwrap(path: Path, name: str, content_type: str, options: Options, work: Path,
           limits: Limits) -> tuple[Path, str, str, list[str], list[safezip.Member] | None, str]:
    """Take a file out of .gz and ZIP wrappers. Returns the inner file, its kind, its name, the layers it came out of,
    the ZIP's member list (if there was one) and the member that was used."""
    chain: list[str] = []
    members = None
    chosen = ""
    first_zip = True
    kind = sniff.sniff(path, name, content_type, limits)
    current = path
    for _ in range(MAX_UNWRAP + 1):
        if kind == "gzip":
            if len(chain) >= MAX_UNWRAP:
                raise FileProblem("This file is packed inside too many layers (compressed files inside compressed files).",
                                  "unsafe")
            current = safezip.gunzip(current, work, limits)
            chain.append("gzip")
            name = name[:-3] if name.lower().endswith(".gz") else name
            kind = sniff.sniff(current, name, "", limits)
        elif kind == "zip":
            if len(chain) >= MAX_UNWRAP:
                raise FileProblem("This file is packed inside too many layers (archives inside archives).", "unsafe")
            members = safezip.list_members(current, limits)
            if not members:
                raise FileProblem("This ZIP has no files in it.", "missing")
            picked = choose_member(members, options.member if first_zip else "")
            first_zip = False
            current = safezip.extract_member(current, picked.index, work, limits)
            chain.append(f"zip:{picked.name}")
            chosen = picked.name
            name = picked.name
            kind = sniff.sniff(current, name, "", limits)
        else:
            return current, kind, name, chain, members, chosen
    raise FileProblem("This file is packed inside too many layers.", "unsafe")


# ---------------------------------------------------------------- reading

def read_table(path: Path, kind: str, name: str, options: Options, limits: Limits, base_url: str = "") -> Opened:
    if kind == "html":
        encoding = text.detect(path)
        raise PageNotData(discover.find_data_links(text.read_sample(path, encoding, discover.MAX_HTML), base_url))
    if kind in sniff.UNSUPPORTED:
        raise FileProblem(sniff.UNSUPPORTED[kind], "unsupported")
    layout: dict = {}
    sheets = None
    sheet = ""
    estimated = None
    try:
        if kind == "csv":
            found = csvfile.analyze(path, options.encoding, options.delimiter, options.header, options.skip_rows)
            table = csvfile.open_table(path, found, limits)
            estimated = csvfile.estimate_rows(path, found)
        elif kind == "xlsx":
            sheets = xlsxfile.list_sheets(path, limits)
            sheet = options.sheet or xlsxfile.default_sheet(sheets)
            table = xlsxfile.open_table(path, sheet, options.header, options.skip_rows, limits)
            current = next((entry for entry in sheets if entry.name == sheet), None)
            estimated = current.rows_hint if current else None
        elif kind in ("json", "jsonl"):
            try:
                found = jsonfile.analyze(path, kind, options.item_path, options.encoding, limits)
            except ValueError as error:
                if isinstance(error, FileProblem):
                    raise
                raise FileProblem(f"The item path doesn't fit: {error}", "option") from error
            table = jsonfile.open_table(path, found, limits)
        elif kind == "xml":
            found = xmlfile.analyze(path, options.item_path)
            table = xmlfile.open_table(path, found, limits)
        elif kind == "pdf":
            found = pdffile.analyze(path, options.pdf_mode, options.pdf_strategy, options.pages, options.header,
                                    options.ocr, options.ocr_language, limits)
            table = pdffile.open_table(path, found, limits)
        else:
            raise FileProblem(sniff.UNSUPPORTED.get(kind, sniff.UNSUPPORTED["unknown"]), "unsupported")
    except ValueError as error:
        if isinstance(error, FileProblem):
            raise
        raise FileProblem(f"A setting doesn't fit this file: {error}", "option") from error
    layout.update({key: value for key, value in table.info.items() if key != "source_names"})
    if kind == "xml":
        layout["item_path"] = layout.get("record_path", "")  # JSON and XML name "where the records are" the same way
    return Opened(table, kind, name, sheets=sheets, sheet=sheet, layout=layout, estimated_rows=estimated)


def open_file(options: Options, work: Path, limits: Limits | None = None) -> tuple[Opened, Acquired]:
    """Everything between "the person chose a file" and "here are its rows"."""
    limits = limits or Limits.current()
    got = acquire(options, work, limits)
    inner, kind, name, chain, members, member = unwrap(got.path, got.name, got.content_type, options, work, limits)
    opened = read_table(inner, kind, name, options, limits, got.url or options.url)
    opened.chain, opened.members, opened.member = chain, members, member
    return opened, got


# ---------------------------------------------------------------- what the person is told

COUNT_NOTES = {
    "padded": "{n:,} row(s) had fewer cells than the header, so they were filled out with empty cells.",
    "repaired": "{n:,} row(s) had extra cells (often a comma or separator typed inside a value); the extras were joined into the last column.",
    "blank": "{n:,} blank row(s) were skipped.",
    "cut_cells": "{n:,} cell(s) were longer than the limit and were cut.",
    "bad_lines": "{n:,} line(s) were not valid JSON and were skipped.",
    "unseen_columns": "{n:,} record(s) had fields that weren't in the first records, so those fields are not columns.",
}


def count_notes(counts: Counter) -> list[str]:
    notes = [message.format(n=counts[key]) for key, message in COUNT_NOTES.items() if counts.get(key)]
    if counts.get("formula_like"):
        notes.append(f"{counts['formula_like']:,} cell(s) start with = + - or @, which spreadsheets treat as a formula. "
                     "They are kept as plain text: a CSV export marks them with a leading ' and an Excel export stores "
                     "them as text, so no spreadsheet runs them.")
    return notes


def describe_kind(kind: str) -> str:
    return sniff.LABELS.get(kind, kind)


def column_summaries(columns: list[str], rows: list[list[str]]) -> list[dict]:
    summary = []
    for position, name in enumerate(columns):
        values = [row[position] for row in rows if position < len(row)]
        examples: list[str] = []
        for value in values:
            if value.strip() and value not in examples:
                examples.append(value[:80])
            if len(examples) >= 3:
                break
        summary.append({"name": name, "kind": tabular.column_kind(values), "examples": examples})
    return summary


def inspect(options: Options, work: Path, limits: Limits | None = None) -> dict:
    """The answer the dashboard needs to show a file: what it is, its choices, its columns and its first rows."""
    limits = limits or Limits.current()
    answer: dict = {"ok": True}
    opened = None
    try:
        opened, got = open_file(options, work, limits)
        answer["source"] = {"kind": "upload" if options.file_id else "url", "name": got.name, "size": got.size,
                            "url": got.url if options.url else "", "content_type": got.content_type}
        sample = opened.table.sample(PREVIEW_SAMPLE)
        answer.update({
            "kind": opened.kind, "kind_label": describe_kind(opened.kind), "chain": opened.chain,
            "columns": column_summaries(opened.table.columns, sample), "rows": sample[:limits.preview_rows],
            "estimated_rows": opened.estimated_rows, "layout": opened.layout, "sheet": opened.sheet,
            "sheets": [{"name": s.name, "state": s.state, "rows_hint": s.rows_hint, "columns_hint": s.columns_hint}
                       for s in opened.sheets or []],
            "notes": [*opened.table.notes, *count_notes(opened.table.counts)],
            "warning": (f"The file stops being readable after row {len(sample):,}: {opened.table.problem}"
                        if opened.table.problem else ""),
            "members": _members(opened.members, opened.member), "member": opened.member})
    except NeedsMember as choice:
        answer.update({"ok": False, "needs_member": True, "members": _members(choice.members, ""),
                       "error": {"message": str(choice), "code": "option"}})
    except PageNotData as page:
        answer.update({"ok": False, "page": True, "links": page.links,
                       "error": {"message": page.message, "code": page.code}})
    except FileProblem as problem:
        answer.update({"ok": False, "error": {"message": problem.message, "code": problem.code}})
        if problem.code == "ocr":
            answer["needs_ocr"] = True
    finally:
        if opened and opened.table.close:
            opened.table.close()  # let go of the file the preview was read from
    answer["ocr"] = pdffile.ocr_status() if answer.get("kind") == "pdf" or answer.get("needs_ocr") else None
    return answer


def _members(members: list[safezip.Member] | None, chosen: str) -> list[dict] | None:
    if members is None:
        return None
    return [{"name": m.name, "size": m.size, "kind": m.kind, "usable": m.usable, "problem": m.problem,
             "noise": _noise(m.name), "selected": m.name == chosen} for m in members]


def clean_up(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)
