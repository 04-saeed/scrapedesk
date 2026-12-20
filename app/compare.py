"""What changed between two runs of the same scraper: added, removed and changed rows."""

import json
from collections import Counter

# Metadata ScrapeDesk stamps on every row (mirrors db.STAMPED_FIELDS). Excluded
# from "what changed": the scrape timestamp always differs between two runs, and
# that alone must not make every row look changed.
STAMPED_FIELDS = {"source_url", "scraped_at"}


def _keyed(rows: list[dict], key_field: str) -> dict:
    seen: Counter[str] = Counter()
    result = {}
    for row in rows:
        stable = {k: v for k, v in row.items() if k not in STAMPED_FIELDS}
        key = row.get(key_field) or json.dumps(stable, sort_keys=True, ensure_ascii=False)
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
