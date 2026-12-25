"""Merge authorized snapshots locally with a separate field map for each source."""

import hashlib
import json
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app import clean, db, redact, vault

Kind = Literal["business", "property"]
FIELDS = {
    "business": ["business_name", "industry", "category", "phone", "email", "website", "address",
                 "city", "state", "zip_code", "country", "social_links"],
    "property": ["address", "property_type", "parcel_id", "county", "city", "state", "zip_code",
                 "country", "assessed_value", "classification"],
}
SCORES = ["contact_completeness", "data_quality"]

# Column names for a file to import into a CRM. Business data only, and only fields the person collected: nothing is guessed.
# "hubspot" uses the labels of HubSpot's default company properties
# (https://knowledge.hubspot.com/properties/hubspot-crm-default-company-properties), which its import tool matches by label;
# its import needs a Company name or a Company domain name. Industry and category are left out of it, because HubSpot accepts
# only values from its own industry list. "Source URL" has no HubSpot property: its import screen offers to create one or skip it. Other CRMs (Salesforce, Zoho...) let you map columns in their import wizard: use
# "generic" there. Neither profile claims that a CRM will accept every value without a check in its own import preview.
CRM_PROFILES = {
    "generic": [("business_name", "Company"), ("phone", "Phone"), ("email", "Email"), ("website", "Website"),
                ("address", "Street"), ("city", "City"), ("state", "State"), ("zip_code", "Postal code"),
                ("country", "Country"), ("industry", "Industry"), ("category", "Category"),
                ("social_links", "Social links"), ("source_url", "Source URL"), ("scraped_at", "Collected at")],
    "hubspot": [("business_name", "Company name"), ("website", "Website URL"), ("phone", "Phone number"),
                ("address", "Street address"), ("city", "City"), ("state", "State/Region"),
                ("zip_code", "Postal code"), ("country", "Country/Region"), ("source_url", "Source URL")],
}
CRM = Literal["generic", "hubspot"]


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: PositiveInt
    mapping: dict[str, str] = Field(min_length=1, max_length=16)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    authorized: bool = False
    sources: list[Source] = Field(min_length=1, max_length=20)
    filters: list[clean.Filter] = Field(default_factory=list, max_length=20)
    suppression: str = Field(default="", max_length=500000)
    distinct: bool = True


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def suppression_key(value):
    value = normalize(value)
    if re.fullmatch(r"[+()0-9. -]+", value):
        return re.sub(r"[^0-9]", "", value)
    if value.startswith(("http://", "https://")):
        try:
            return (urlsplit(value).hostname or value).removeprefix("www.")
        except ValueError:
            return value
    return value.removeprefix("www.")


def scores(row):
    present = sum(bool(row[k]) for k in ("phone", "email", "website", "address"))
    try:
        site = urlsplit(row["website"])
        web = site.scheme in ("https", "http") and bool(site.hostname) and site.username is None
    except ValueError:
        web = False
    digits = re.sub(r"\D", "", row["phone"])
    phone = bool(re.fullmatch(r"[+0-9(). -]+", row["phone"])) and 7 <= len(digits) <= 15
    checks = [bool(row["business_name"]), bool(row["address"]), bool(row["source_url"]),
              clean.valid_email(row["email"]), phone, web]
    return {"contact_completeness": present * 25, "data_quality": round(100 * sum(checks) / len(checks))}


def identity(kind, row):
    keys = FIELDS[kind]
    if kind == "business" and row["business_name"] and row["address"]:
        keys = ["business_name", "address", "city", "state", "zip_code", "country"]
    elif kind == "property" and row["parcel_id"] and row["county"] and row["state"]:
        keys = ["parcel_id", "county", "state", "country"]
    return hashlib.sha256(json.dumps([normalize(row[k]) for k in keys]).encode()).hexdigest()


def validate(kind, request, available):
    if not request.authorized:
        raise ValueError("Confirm permission to use these public records.")
    if len({s.run_id for s in request.sources}) != len(request.sources):
        raise ValueError("Select each run only once.")
    if kind == "property" and request.suppression:
        raise ValueError("Suppression lists apply to business data only.")
    columns = FIELDS[kind]
    for source in request.sources:
        if set(source.mapping) - set(columns) or set(source.mapping.values()) - set(available[source.run_id]):
            raise ValueError("Map only available data columns to supported fields.")
        if kind == "property" and any(re.search(r"phone|email|e.mail|owner|contact|mobile", name, re.I)
                                      for name in source.mapping.values()):
            raise ValueError("Exclude personal and contact fields from property data.")
    if any(f.name not in columns for f in request.filters):
        raise ValueError("Choose a workspace field for the filter.")
    return columns + (SCORES if kind == "business" else []) + ["run_id", *clean.STAMPS]


def prepare(connection, kind, request, runs):
    connection.execute("CREATE TABLE merged(data TEXT)")
    connection.execute("CREATE TABLE seen(digest TEXT PRIMARY KEY)")
    excluded = {suppression_key(line) for line in request.suppression.lstrip("\ufeff").splitlines() if line.strip()}
    excluded.discard("")
    stats = Counter(read=0, suppressed=0, duplicate=0, filtered=0, kept=0, empty=0)
    for source in request.sources:
        secrets = vault.values_for(runs[source.run_id]["scraper_id"])
        for original in db.iter_items(source.run_id):
            stats["read"] += 1
            raw = redact.redact_data(original, extra=secrets)
            if excluded and any(suppression_key(str(value)) in excluded for key, value in raw.items()
                                if key not in clean.STAMPS and value):
                stats["suppressed"] += 1
                continue
            row = {key: str(raw.get(source.mapping[key], "")).strip() if key in source.mapping else ""
                   for key in FIELDS[kind]}
            if not any(row.values()):
                stats["empty"] += 1
                continue
            if not all(f.matches(row) for f in request.filters):
                stats["filtered"] += 1
                continue
            if not connection.execute("INSERT OR IGNORE INTO seen VALUES (?)", (identity(kind, row),)).rowcount:
                stats["duplicate"] += 1
                if request.distinct:
                    continue
            row["run_id"] = source.run_id
            row.update({k: raw.get(k, "") for k in clean.STAMPS})
            if kind == "business":
                row.update(scores(row))
            connection.execute("INSERT INTO merged VALUES (?)", (json.dumps(row, ensure_ascii=False),))
            stats["kept"] += 1
    return dict(stats)


def crm_headers(profile: str) -> list[str]:
    return [header for _, header in CRM_PROFILES[profile]]


def crm_rows(rows, profile: str):
    """The merged records under the CRM's own column names. Anything the profile has no column for is not exported."""
    fields = CRM_PROFILES[profile]
    for row in rows:
        yield {header: row.get(field, "") for field, header in fields}


def results(connection, limit=-1, offset=0):
    for row in connection.execute("SELECT data FROM merged ORDER BY rowid LIMIT ? OFFSET ?", (limit, offset)):
        yield json.loads(row[0])
