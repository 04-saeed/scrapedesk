"""Filtering and sorting the rows of a run by column.

The same rules are needed in two places: when a file is imported (rows are in Python, and a filter drops them before
they are saved) and when results are shown or exported (rows are in SQLite, and the database does the work so a million
rows never have to be loaded). So every rule is written twice, `holds` for Python and `where` for SQL, and the tests run
both on the same data to make sure they give the same answer.

Text is compared without regard to capital letters or spaces at either end. Numbers are read the way a spreadsheet
shows them (1,234.50  $12  45%); a cell that is not a number never satisfies "greater than" or "less than", and sorts
after the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.files import tabular

OPS = ("contains", "not_contains", "equals", "not_equals", "starts_with", "ends_with", "empty", "not_empty",
       "gt", "ge", "lt", "le")
NEEDS_NUMBER = {"gt", "ge", "lt", "le"}
NEEDS_VALUE = set(OPS) - {"empty", "not_empty"}
MAX_CONDITIONS = 10
MAX_VALUE_CHARS = 500
MAX_COLUMN_CHARS = 100


class BadCondition(ValueError):
    """A filter that makes no sense. The message is shown to the person."""


@dataclass(frozen=True)
class Condition:
    column: str
    op: str
    value: str = ""


def fold(value) -> str:
    """Text as it is compared: no spaces at either end, no difference between capital and small letters."""
    return "" if value is None else str(value).strip().casefold()


def number(value) -> float | None:
    return None if value is None else tabular.parse_number(str(value))


def parse(raw, known_columns: list[str] | None = None) -> list[Condition]:
    """Conditions from what a request or a saved scraper holds: a list of {column, op, value}."""
    if not raw:
        return []
    if not isinstance(raw, list):
        raise BadCondition("The filters must be a list.")
    if len(raw) > MAX_CONDITIONS:
        raise BadCondition(f"Use at most {MAX_CONDITIONS} filters.")
    found = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise BadCondition("Each filter needs a column, a test and a value.")
        column, op, value = str(entry.get("column", "")), str(entry.get("op", "")), str(entry.get("value", "") or "")
        if not column or len(column) > MAX_COLUMN_CHARS:
            raise BadCondition("Choose the column each filter applies to.")
        if known_columns is not None and column not in known_columns:
            raise BadCondition(f"There is no column called '{column}'.")
        if op not in OPS:
            raise BadCondition(f"'{op}' isn't a filter test.")
        if len(value) > MAX_VALUE_CHARS:
            raise BadCondition("A filter value can be at most 500 characters.")
        if op in NEEDS_VALUE and not value.strip():
            raise BadCondition(f"Enter a value for the filter on '{column}'.")
        if op in NEEDS_NUMBER and number(value) is None:
            raise BadCondition(f"'{value}' isn't a number, so the filter on '{column}' can't compare with it.")
        found.append(Condition(column, op, value))
    return found


# ---------------------------------------------------------------- in Python

def holds(condition: Condition, cell) -> bool:
    text = fold(cell)
    op = condition.op
    if op == "empty":
        return text == ""
    if op == "not_empty":
        return text != ""
    if op in NEEDS_NUMBER:
        found = number(cell)
        if found is None:
            return False
        wanted = number(condition.value)
        return {"gt": found > wanted, "ge": found >= wanted, "lt": found < wanted, "le": found <= wanted}[op]
    needle = fold(condition.value)
    return {"contains": needle in text, "not_contains": needle not in text, "equals": text == needle,
            "not_equals": text != needle, "starts_with": text.startswith(needle),
            "ends_with": text.endswith(needle)}[op]


def matcher(conditions: list[Condition]):
    """A function that says whether a row (a dict) passes every condition."""
    if not conditions:
        return lambda row: True
    return lambda row: all(holds(condition, row.get(condition.column, "")) for condition in conditions)


# ---------------------------------------------------------------- in SQL

def simple_name(name: str) -> bool:
    """A column name that can sit inside a quoted JSON path as it is (no quote, no backslash, no control character)."""
    return not any(character in '"\\' or ord(character) < 32 or ord(character) == 127 for character in name)


def cell_sql(column: str) -> tuple[str, list]:
    """SQL that gives the text of one column of a row of the `items` table, and the values it needs."""
    if simple_name(column):
        return "CAST(COALESCE(json_extract(items.data, ?), '') AS TEXT)", [f'$."{column}"']
    return ("CAST(COALESCE((SELECT j.value FROM json_each(items.data) AS j WHERE j.key = ?), '') AS TEXT)", [column])


def where(conditions: list[Condition]) -> tuple[str, list]:
    """SQL (to put after AND) and its values, for rows that pass every condition. Empty if there are none."""
    parts: list[str] = []
    values: list = []
    for condition in conditions:
        cell, own = cell_sql(condition.column)
        op = condition.op
        needle = fold(condition.value)
        if op == "empty":
            parts.append(f"fold({cell}) = ''")
            values += own
        elif op == "not_empty":
            parts.append(f"fold({cell}) != ''")
            values += own
        elif op in NEEDS_NUMBER:
            symbol = {"gt": ">", "ge": ">=", "lt": "<", "le": "<="}[op]
            parts.append(f"numval({cell}) {symbol} ?")
            values += [*own, number(condition.value)]
        elif op == "contains":
            parts.append(f"instr(fold({cell}), ?) > 0")
            values += [*own, needle]
        elif op == "not_contains":
            parts.append(f"instr(fold({cell}), ?) = 0")
            values += [*own, needle]
        elif op == "equals":
            parts.append(f"fold({cell}) = ?")
            values += [*own, needle]
        elif op == "not_equals":
            parts.append(f"fold({cell}) != ?")
            values += [*own, needle]
        elif op == "starts_with":
            parts.append(f"substr(fold({cell}), 1, ?) = ?")
            values += [*own, len(needle), needle]
        else:  # ends_with
            parts.append(f"substr(fold({cell}), ?) = ?")
            values += [*own, -len(needle), needle]
    return " AND ".join(parts), values


def order_by(column: str | None, direction: str = "asc", numeric: bool = False) -> tuple[str, list]:
    """SQL for ORDER BY, and its values. Without a column, rows come in the order they were saved."""
    if not column:
        return "items.id", []
    way = "DESC" if direction == "desc" else "ASC"
    cell, own = cell_sql(column)
    if numeric:  # numbers first (in the chosen direction), then whatever is not a number
        return f"numval({cell}) IS NULL, numval({cell}) {way}, items.id", [*own, *own]
    return f"fold({cell}) {way}, items.id", own


def register(connection) -> None:
    """Teach a SQLite connection the two small functions the SQL above uses."""
    connection.create_function("fold", 1, fold, deterministic=True)
    connection.create_function("numval", 1, number, deterministic=True)
