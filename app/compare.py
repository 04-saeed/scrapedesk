"""What changed between two runs of the same scraper: added, removed and changed rows."""

import json
from collections import Counter

# Metadata ScrapeDesk stamps on every row (mirrors db.STAMPED_FIELDS). Excluded
# from "what changed": the scrape timestamp always differs between two runs, and
# that alone must not make every row look changed.
STAMPED_FIELDS = {"source_url", "scraped_at"}


def identity(row, key_field):
    return row.get(key_field) or json.dumps({k: v for k, v in row.items() if k not in STAMPED_FIELDS},
                                             sort_keys=True, ensure_ascii=False)


def differences(previous, current, key_field, fields):
    """Use a private temporary index for baseline rows, pairing repeated keys in input order."""
    import sqlite3
    index = sqlite3.connect("")
    try:
        index.execute("CREATE TABLE baseline(k TEXT, data TEXT)")
        index.executemany("INSERT INTO baseline VALUES (?, ?)",
                          ((identity(row, key_field), json.dumps(row)) for row in previous))
        index.execute("CREATE INDEX by_key ON baseline(k)")
        for row in current:
            match = index.execute("SELECT rowid,data FROM baseline WHERE k=? ORDER BY rowid LIMIT 1",
                                  (identity(row, key_field),)).fetchone()
            if match:
                index.execute("DELETE FROM baseline WHERE rowid=?", (match[0],))
                old = json.loads(match[1])
                names = fields or ((old.keys() | row.keys()) - STAMPED_FIELDS)
                changes = {name: {"old": old.get(name, ""), "new": row.get(name, "")}
                           for name in sorted(names) if old.get(name, "") != row.get(name, "")}
                if changes:
                    yield "changed", {"key": identity(row, key_field), "row": row, "changes": changes}
            else:
                yield "added", row
        for (data,) in index.execute("SELECT data FROM baseline ORDER BY rowid"):
            yield "removed", json.loads(data)
    finally:
        index.close()


def changed_rows(previous, current, key_field, fields):
    for kind, entry in differences(previous, current, key_field, fields):
        if kind == "changed":
            yield entry["row"]


def page(previous, current, key_field, fields, offset=0, limit=200):
    """Bound Python memory while counting all differences and paging each group."""
    import sqlite3
    from contextlib import closing

    groups = {"added": [], "removed": [], "changed": []}
    counts = dict.fromkeys(groups, 0)
    with closing(sqlite3.connect("")) as index:
        index.execute("CREATE TABLE changed(k TEXT, data TEXT)")
        for kind, entry in differences(previous, current, key_field, fields):
            if kind == "changed":
                index.execute("INSERT INTO changed VALUES (?, ?)", (entry["key"], json.dumps(entry)))
            elif offset <= counts[kind] < offset + limit:
                groups[kind].append(entry)
            counts[kind] += 1
        index.execute("CREATE INDEX ordered ON changed(k)")
        rows = index.execute("SELECT data FROM changed ORDER BY k,rowid LIMIT ? OFFSET ?", (limit, offset))
        groups["changed"] = [json.loads(row[0]) for row in rows]
    return {**groups, "counts": counts}


def _keyed(rows: list[dict], key_field: str) -> dict:
    seen: Counter[str] = Counter()
    result = {}
    for row in rows:
        key = identity(row, key_field)
        seen[key] += 1
        result[(key, seen[key])] = row  # the counter separates rows sharing a key
    return result


def default_key(field_rules: list[dict]) -> str:
    """Prefer a link (usually unique per item), otherwise the first field.
    field_rules may be HTML field rules (with a "type") or JSON ones (without)."""
    link = next((f["name"] for f in field_rules if f.get("type") == "link"), None)
    return link or field_rules[0]["name"]


def compare(previous: list[dict], current: list[dict], key_field: str, fields: set[str] | None = None) -> dict:
    before, after = _keyed(previous, key_field), _keyed(current, key_field)
    changed = []
    for key in before.keys() & after.keys():
        old, new = before[key], after[key]
        differences = {name: {"old": old.get(name, ""), "new": new.get(name, "")}
                       for name in sorted((old.keys() | new.keys()) - STAMPED_FIELDS)
                       if (not fields or name in fields) and old.get(name, "") != new.get(name, "")}
        if differences:
            changed.append({"key": key[0], "row": new, "changes": differences})
    return {
        "added": [row for key, row in after.items() if key not in before],
        "removed": [row for key, row in before.items() if key not in after],
        "changed": sorted(changed, key=lambda entry: entry["key"]),
    }
