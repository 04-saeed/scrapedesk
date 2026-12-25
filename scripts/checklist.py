"""Keep CHECKLIST.md up to date without editing 850 lines by hand.

    python scripts/checklist.py summary                     counts per status and per milestone
    python scripts/checklist.py next                        the first milestone that is not Completed, and its open rows
    python scripts/checklist.py set 2E-07 Tested "tests/test_api_e2e.py"
    python scripts/checklist.py set 2E-01..2E-29 Tested "local fixtures"     a range of rows of one milestone
    python scripts/checklist.py milestone 2E Completed       the status line under a milestone heading
    python scripts/checklist.py check                        exits with an error if the file is damaged

Only the standard library is used. The file is plain Markdown; this tool only rewrites the status and note cells of a
row, and the "Status:" line of a milestone, and leaves everything else as it is.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "CHECKLIST.md"
STATUSES = ["Not started", "In progress", "Implemented", "Tested", "Blocked", "Completed"]
ROW = re.compile(r"^\| (?P<id>[0-9A-Z]+-\d{2,3}) \| (?P<text>.*?) \| (?P<status>" + "|".join(STATUSES) + r") \| (?P<note>.*?) \|$")
HEADING = re.compile(r"^## (?:Milestone |Phase )?(?P<id>[0-9A-Z]+)\b")
STATUS_LINE = re.compile(r"^Status: \*\*(?P<status>[^*]+)\*\*")


class ChecklistError(Exception):
    pass


def read() -> list[str]:
    if not FILE.exists():
        raise ChecklistError(f"{FILE} does not exist")
    return FILE.read_text(encoding="utf-8").splitlines()


def write(lines: list[str]) -> None:
    FILE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def parse(lines: list[str]):
    """(rows, milestones): rows are dicts with line number; milestones maps id -> (status, heading line, status line)."""
    rows, milestones, current = [], {}, None
    for number, line in enumerate(lines):
        heading = HEADING.match(line)
        if heading:
            current = heading.group("id")
            milestones[current] = {"status": "", "heading": number, "status_line": None}
            continue
        status = STATUS_LINE.match(line)
        if status and current and milestones[current]["status_line"] is None:
            milestones[current]["status"] = status.group("status")
            milestones[current]["status_line"] = number
            continue
        row = ROW.match(line)
        if row:
            rows.append({"line": number, "milestone": current, **row.groupdict()})
    return rows, milestones


def clean(text: str) -> str:
    return " ".join(text.replace("|", "/").split())


def expand(selector: str, rows: list[dict]) -> list[dict]:
    """`2E-07` or `2E-01..2E-29` (rows in file order)."""
    ids = [row["id"] for row in rows]
    first, _, last = selector.partition("..")
    for wanted in (first, last or first):
        if wanted not in ids:
            raise ChecklistError(f"There is no row {wanted}")
    start, stop = ids.index(first), ids.index(last or first)
    if stop < start:
        raise ChecklistError(f"{selector}: the range runs backwards")
    return rows[start:stop + 1]


def set_rows(selector: str, status: str, note: str | None) -> int:
    if status not in STATUSES:
        raise ChecklistError(f"Status must be one of: {', '.join(STATUSES)}")
    lines = read()
    rows, _ = parse(lines)
    chosen = expand(selector, rows)
    for row in chosen:
        text = row["text"]
        new_note = clean(note) if note is not None else row["note"]
        lines[row["line"]] = f"| {row['id']} | {text} | {status} | {new_note} |"
    write(lines)
    return len(chosen)


def set_milestone(identifier: str, status: str) -> None:
    if status not in STATUSES:
        raise ChecklistError(f"Status must be one of: {', '.join(STATUSES)}")
    lines = read()
    _, milestones = parse(lines)
    if identifier not in milestones or milestones[identifier]["status_line"] is None:
        raise ChecklistError(f"There is no milestone {identifier}")
    number = milestones[identifier]["status_line"]
    lines[number] = STATUS_LINE.sub(f"Status: **{status}**", lines[number], count=1)
    write(lines)


def counts(rows: list[dict]) -> dict[str, int]:
    found = {status: 0 for status in STATUSES}
    for row in rows:
        found[row["status"]] += 1
    return found


def summary() -> str:
    rows, milestones = parse(read())
    out = [f"{len(rows)} requirements: " + ", ".join(f"{count} {status}" for status, count in counts(rows).items())]
    for identifier, info in milestones.items():
        mine = [row for row in rows if row["milestone"] == identifier]
        if not mine:
            continue
        figures = counts(mine)
        done = figures["Completed"] + figures["Tested"]
        out.append(f"  {identifier:<4} {info['status']:<12} {done:>3}/{len(mine):<3} tested or completed"
                   + (f", {figures['In progress']} in progress" if figures["In progress"] else "")
                   + (f", {figures['Blocked']} blocked" if figures["Blocked"] else ""))
    return "\n".join(out)


def next_up() -> str:
    rows, milestones = parse(read())
    for wanted in ("In progress", "Not started"):  # unfinished work first, then the next milestone in plan order
        for identifier, info in milestones.items():
            mine = [row for row in rows if row["milestone"] == identifier]
            open_rows = [row for row in mine if row["status"] not in ("Tested", "Completed")]
            if mine and info["status"] == wanted and open_rows:
                lines = [f"Next: {identifier} ({info['status']}), {len(open_rows)} of {len(mine)} rows still open:"]
                lines += [f"  {row['id']} [{row['status']}] {row['text'][:90]}" for row in open_rows[:25]]
                if len(open_rows) > 25:
                    lines.append(f"  ... and {len(open_rows) - 25} more")
                return "\n".join(lines)
    return "Every milestone is Completed, Tested, Implemented or Blocked."


def check() -> str:
    lines = read()
    rows, milestones = parse(lines)
    problems = []
    seen = set()
    for row in rows:
        if row["id"] in seen:
            problems.append(f"{row['id']} appears twice")
        seen.add(row["id"])
    for identifier, info in milestones.items():
        mine = [row for row in rows if row["milestone"] == identifier]
        if mine and info["status_line"] is None:
            problems.append(f"Milestone {identifier} has no 'Status:' line")
        if info["status"] and info["status"] not in STATUSES:
            problems.append(f"Milestone {identifier} has an unknown status '{info['status']}'")
        if info["status"] == "Completed" and any(row["status"] in ("Not started", "In progress", "Implemented", "Blocked")
                                                 for row in mine):
            problems.append(f"Milestone {identifier} is Completed but has rows that are not Tested or Completed")
    for number, line in enumerate(lines):
        if line.startswith("| ") and re.match(r"^\| [0-9A-Z]+-\d{2,3} \|", line) and not ROW.match(line):
            problems.append(f"Line {number + 1} is not a valid row")
    if problems:
        raise ChecklistError("\n".join(problems))
    return f"{len(rows)} rows in {len(milestones)} sections: fine"


def main(argv: list[str]) -> int:
    try:
        command = argv[1] if len(argv) > 1 else "summary"
        if command == "summary":
            print(summary())
        elif command == "next":
            print(next_up())
        elif command == "check":
            print(check())
        elif command == "set" and len(argv) >= 4:
            print(f"{set_rows(argv[2], argv[3], argv[4] if len(argv) > 4 else None)} row(s) set to {argv[3]}")
        elif command == "milestone" and len(argv) == 4:
            set_milestone(argv[2], argv[3])
            print(f"Milestone {argv[2]} is now {argv[3]}")
        else:
            print(__doc__)
            return 2
    except ChecklistError as problem:
        print(f"Problem: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
