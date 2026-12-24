"""Running a file scraper: read the file, keep the chosen columns, apply the filters, save the rows.

Rows are read one at a time and saved in batches, so a file of a million rows needs no more memory than a small one.
What the person chose in the dashboard (which columns, what they are called, which rows to keep, how to treat
duplicates, how many rows at most) is a `Plan`; the file's own layout is found by app/files/prepare.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app import db, itemquery
from app.files import prepare, store
from app.files.errors import FileProblem
from app.files.limits import Limits

BATCH = 1000


@dataclass
class Plan:
    pairs: list[tuple[int, str]]  # (position in the file's row, name in the results)
    matches: object  # a function: does this row pass the filters?
    dedupe: str
    keys: tuple[str, ...]
    limit: int
    label: str  # what source_url says


@dataclass
class ImportResult:
    read: int = 0
    saved: int = 0
    filtered: int = 0
    duplicates: int = 0
    at_limit: bool = False
    notes: list[str] = field(default_factory=list)
    error: str = ""
    opened: bool = False
    stopped: bool = False  # the run was paused, stopped or recovered while the import was reading: it did not finish

    def summary(self, name: str = "") -> str:
        parts = [f"Read {self.read:,} rows" + (f" from {name}" if name else "") + f"; saved {self.saved:,}."]
        if self.duplicates:
            parts.append(f"{self.duplicates:,} duplicate(s) skipped.")
        if self.filtered:
            parts.append(f"{self.filtered:,} removed by your filters.")
        if self.at_limit:
            parts.append("Stopped at the row limit.")
        return " ".join(parts)


def make_plan(columns: list[str], settings, label: str, limits: Limits) -> Plan:
    wanted = [column for column in settings.file_columns if column.include]
    if settings.file_columns:
        missing = [column.source for column in wanted if column.source not in columns]
        if missing:
            shown = ", ".join(f"'{name}'" for name in missing[:5])
            raise FileProblem(f"The file no longer has the column(s) {shown}. Open the scraper, preview the file again "
                              "and choose its columns.", "option")
        positions = {name: position for position, name in enumerate(columns)}
        pairs = [(positions[column.source], column.name) for column in wanted]
        if not pairs:
            raise FileProblem("No columns are chosen. Tick at least one column to keep.", "option")
    else:
        pairs = [(position, name) for position, name in enumerate(columns)]
    names = [name for _, name in pairs]
    conditions = itemquery.parse([{"column": f.column, "op": f.op, "value": f.value} for f in settings.file_filters], names)
    return Plan(pairs, itemquery.matcher(conditions), settings.file_dedupe, tuple(settings.file_dedupe_keys),
                min(settings.file_row_limit, limits.rows), label)


def run_import(run_id: int, settings, options: prepare.Options, limits: Limits | None = None) -> ImportResult:
    """Import the file into the run. Never raises for a problem with the file: the problem is in the result."""
    limits = limits or Limits.current()
    result = ImportResult()
    work = store.work_folder(f"run{run_id}")
    opened = None
    try:
        opened, got = prepare.open_file(options, work, limits)
        result.opened = True
        db.set_pages(run_id, 1)
        plan = make_plan(opened.table.columns, settings, got.label, limits)
        stamp = db.now()
        pending: list[dict] = []
        ordinal = 0

        def flush() -> None:
            nonlocal pending, ordinal
            while pending and result.saved < plan.limit:
                chunk = pending[: plan.limit - result.saved]
                added = db.add_items(run_id, chunk, plan.dedupe, plan.keys, ordinal)
                ordinal += len(chunk)
                result.saved += added
                result.duplicates += len(chunk) - added
                pending = pending[len(chunk):]
            if pending:
                result.at_limit = True
                pending = []

        try:
            for row in opened.table.rows():
                if result.saved >= plan.limit:  # the limit is full and the file goes on
                    result.at_limit = True
                    break
                result.read += 1
                record = {name: row[position] for position, name in plan.pairs}
                if not plan.matches(record):
                    result.filtered += 1
                    continue
                record["source_url"] = plan.label
                record["scraped_at"] = stamp
                pending.append(record)
                if len(pending) >= min(BATCH, plan.limit - result.saved):  # as soon as the row limit could be reached
                    flush()
            flush()
        except FileProblem as problem:  # the file breaks part-way: what was saved stays
            flush()
            result.error = problem.message
        result.notes = [*opened.table.notes, *prepare.count_notes(opened.table.counts)]
        if not result.saved and not result.error:
            if result.filtered and result.filtered == result.read:
                result.error = "The file was read, but your filters removed every row."
            elif result.duplicates:
                result.error = "The file was read, but every row was a duplicate."
            else:
                result.error = "The file has no data rows."
    except FileProblem as problem:
        result.error = problem.message
    except db.RunNotRunning:  # the run was paused, stopped or recovered meanwhile: what became of it is already decided
        result.stopped = True
    finally:
        if opened and opened.table.close:
            opened.table.close()
        prepare.clean_up(work)
    return result
