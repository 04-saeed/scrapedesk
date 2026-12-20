"""Transform copies of run rows. Temporary SQLite storage bounds sort and dedup memory."""

import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import phonenumbers
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import redact

STAMPS = ("source_url", "scraped_at")
Operation = Literal["keep", "space", "normalize", "lower", "upper", "phone", "email", "url", "date",
                    "currency", "number", "split", "merge"]


class Column(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=60)
    operation: Operation = "keep"
    other: str = Field(default="", max_length=60)
    separator: str = Field(default=" ", max_length=32)
    part: int = Field(default=1, ge=1, le=50)
    fill: str = Field(default="", max_length=250)
    region: str = Field(default="", max_length=2)

    @model_validator(mode="after")
    def check(self):
        self.name = self.name.strip()
        if not self.name or self.name in STAMPS:
            raise ValueError("Choose a nonempty output name other than a metadata column")
        if self.operation == "split" and not self.separator:
            raise ValueError("Choose a separator for splitting")
        if self.operation == "merge" and not self.other:
            raise ValueError("Select a second column to merge")
        if self.operation == "phone" and self.region and self.region.upper() not in phonenumbers.SUPPORTED_REGIONS:
            raise ValueError("Choose a valid two-letter phone region or use international numbers")
        return self


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=60)
    test: Literal["contains", "equals", "empty", "present", "excludes"]
    value: str = Field(default="", max_length=300)

    def matches(self, row):
        value = str(row[self.name]).strip().casefold()
        wanted = self.value.strip().casefold()
        return {"equals": value == wanted, "contains": wanted in value, "excludes": wanted not in value,
                "empty": not value, "present": bool(value)}[self.test]


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    columns: list[Column] = Field(min_length=1, max_length=100)
    filters: list[Filter] = Field(default_factory=list, max_length=20)
    search: str = Field(default="", max_length=300)
    sort: str = Field(default="", max_length=60)
    descending: bool = False
    numeric: bool = False
    distinct: bool = False
    skip_empty: bool = False

    def validate_sources(self, available):
        names = [c.name for c in self.columns]
        if len(set(names)) != len(names):
            raise ValueError("Give each output column a unique name.")
        for c in self.columns:
            if c.source not in available or (c.operation == "merge" and c.other not in available):
                raise ValueError("Select source columns from this dataset.")
        if (self.sort and self.sort not in names) or any(f.name not in names for f in self.filters):
            raise ValueError("Select an output column for filtering and sorting.")
        return names + list(STAMPS)


def valid_email(value):
    local, _, domain = value.rpartition("@")
    return bool(len(value) <= 254 and 0 < len(local) <= 64 and not local.startswith(".")
                and not local.endswith(".") and ".." not in local
                and re.fullmatch(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+", local)
                and "." in domain and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                                          for label in domain.split(".")))


def decimal_value(text):
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?", text) or len(text) > 80:
        raise ValueError
    return Decimal(text.replace(",", ""))


def convert(rule, row):
    original = str(row.get(rule.source) if row.get(rule.source) is not None else "")
    op = rule.operation
    value = original.strip()
    if op == "merge":
        return rule.separator.join(filter(None, [value, str(row.get(rule.other, "")).strip()]))
    if not value:
        return ""
    if op == "keep":
        return original
    if op == "space":
        return " ".join(value.split())
    if op == "normalize":
        return " ".join(unicodedata.normalize("NFKC", value).split())
    if op == "lower":
        return value.lower()
    if op == "upper":
        return value.upper()
    if op == "split":
        parts = value.split(rule.separator, rule.part)
        return parts[rule.part - 1].strip() if len(parts) >= rule.part else ""
    if op == "email":
        if not valid_email(value):
            raise ValueError
        local, domain = value.split("@")
        return local + "@" + domain.lower()
    if op == "phone":
        phone = phonenumbers.parse(value, rule.region.upper() or None)
        if not phonenumbers.is_valid_number(phone):
            raise ValueError
        return phonenumbers.format_number(phone, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    if op == "url":
        parts = urlsplit(value)
        if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
                or "\\" in value or any(c.isspace() for c in value)):
            raise ValueError
        host = parts.hostname
        if ":" in host:
            host = f"[{host}]"
        if parts.port is not None and parts.port != (443 if parts.scheme == "https" else 80):
            host += f":{parts.port}"
        return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))
    if op == "date":
        if re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", value):
            return datetime.strptime(value, "%Y/%m/%d").date().isoformat()
        return date.fromisoformat(value).isoformat()
    if op == "number":
        number = decimal_value(value)
        if len(number.as_tuple().digits) > 15:
            raise ValueError  # do not round long identifiers or high precision amounts
        return int(number) if number == number.to_integral() else float(number)
    if op == "currency":
        match = re.fullmatch(r"([A-Za-z]{3}|[$£€¥])?\s*([+-]?[0-9,.]+)\s*([A-Za-z]{3})?", value)
        if not match or (match[1] and match[3]):
            raise ValueError
        amount = decimal_value(match[2])
        unit = (match[1] or match[3] or "").upper()
        places = max(2, -amount.as_tuple().exponent)
        return f"{amount:,.{places}f} {unit}".strip()


def prepare(connection, rows, recipe, secrets):
    connection.execute("CREATE TABLE cleaned(data TEXT, rank TEXT, number REAL, digest TEXT UNIQUE)")
    stats = Counter(read=0, empty=0, duplicate=0, filtered=0, kept=0)
    invalid = Counter()
    search = recipe.search.strip().casefold()
    for raw in rows:
        raw = redact.redact_data(raw, extra=secrets)
        stats["read"] += 1
        row = {}
        for rule in recipe.columns:
            try:
                value = convert(rule, raw)
            except (ValueError, phonenumbers.NumberParseException):
                invalid[rule.name] += 1
                value = raw.get(rule.source, "")
            row[rule.name] = value
        if recipe.skip_empty and not any(str(v).strip() for v in row.values()):
            stats["empty"] += 1
            continue
        for rule in recipe.columns:
            if row[rule.name] == "":
                row[rule.name] = rule.fill
        row = redact.redact_data(row, extra=secrets)
        if ((search and not any(search in str(v).casefold() for v in row.values()))
                or not all(f.matches(row) for f in recipe.filters)):
            stats["filtered"] += 1
            continue
        digest = hashlib.sha256(json.dumps(row).encode()).hexdigest() if recipe.distinct else None
        rank = str(row.get(recipe.sort, "")).casefold()
        number = None
        if recipe.numeric:
            try:
                number = float(decimal_value(rank))
            except ValueError:
                pass
        row.update(redact.redact_data({k: raw.get(k, "") for k in STAMPS}, extra=secrets))
        added = connection.execute("INSERT OR IGNORE INTO cleaned VALUES (?,?,?,?)",
                                   (json.dumps(row, ensure_ascii=False), rank, number, digest)).rowcount
        stats["kept" if added else "duplicate"] += 1
    return {"counts": dict(stats), "invalid": dict(invalid)}


def results(connection, recipe, limit=-1, offset=0):
    order = "rowid"
    if recipe.sort:
        direction = "DESC" if recipe.descending else "ASC"
        order = ("number IS NULL, number " if recipe.numeric else "rank='', rank ") + direction + ", rowid"
    for row in connection.execute(f"SELECT data FROM cleaned ORDER BY {order} LIMIT ? OFFSET ?", (limit, offset)):
        yield json.loads(row[0])
