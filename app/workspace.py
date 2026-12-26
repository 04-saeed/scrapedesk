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
from app.engine.extract import owner_label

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

# Local listing overview. Only fixed files and allowlisted property fields are read.
LISTING_FIELDS = ["Address", "FSBO status", "Price", "Home type", "Evidence", "Reviewed UTC",
                  "MLS", "MLS number", "Review", "Listing", "Listing label", "Beds", "Baths", "Area"]
STATUS = Literal["Confirmed FSBO", "Possible FSBO", "Agent-listed", "Unknown"]
SIGNALS = ("agent_present", "office_present", "mls_name", "mls_number", "listing_label", "beds", "baths", "area")


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    authorized: Literal[True]
    run_id: int | None = Field(default=None, ge=1, le=2**63-1)
    record: str = Field(pattern="^[a-f0-9]{64}$")
    decision: Literal["Confirmed FSBO", "Agent-listed", "Unknown", "Reset"]
    source: str = Field(default="", max_length=150)


def review_key(run_id, record):
    return f"listing-review:{run_id or 0}:{record}"


def reviews(run_id):
    prefix = review_key(run_id, "")
    with db.connect() as conn:
        return {key[len(prefix):]: json.loads(value) for key, value in
                conn.execute("SELECT key,value FROM meta WHERE key GLOB ?", (prefix + "*",)) if value}


def classify(row, manual=None):
    flags = [str(row.get(k, "")).lower() for k in SIGNALS[:2]]
    agent = "true" in flags
    if manual:
        if agent and manual["decision"] == "Confirmed FSBO":
            return "Unknown", "Conflict with reported agent or office", manual["date"]
        return manual["decision"], manual["source"], manual["date"]
    if agent:
        return "Agent-listed", "Agent or office reported", ""
    if owner_label(row.get("listing_label", "")):
        return "Possible FSBO", "Owner label on card - verify source", ""
    if flags == ["false", "false"]:
        return "Possible FSBO", "Neither agent nor office reported", ""
    return "Unknown", "Missing representation data", ""



class ListingQuery(BaseModel):
    run_id: int | None = Field(default=None, ge=1, le=2**63-1)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    authorized: bool = False
    search: str = Field(default="", max_length=120)
    home: str = Field(default="", max_length=80)
    minimum: int | None = Field(default=None, ge=0, le=10**12)
    maximum: int | None = Field(default=None, ge=0, le=10**12)
    queued: bool = False
    fsbo: STATUS | None = None
    exclude_agents: bool = False
    order: Literal["low", "high", "address"] = "low"


def listing_price(value):
    from decimal import Decimal

    match = re.fullmatch(r"\$?([0-9]{1,12}(?:\.\d{1,4})?)\s*([KM]?)", value.upper().replace(",", "").strip())
    if match:
        return int(Decimal(match[1]) * {"": 1, "K": 1000, "M": 1000000}[match[2]])


def listing_report(folder, query, run_table=None, decisions=None):
    import csv
    from app.files import xlsxfile

    if query.minimum is not None and query.maximum is not None and query.minimum > query.maximum:
        raise ValueError("Minimum price exceeds maximum price.")
    book = folder / "zillow_fsbo.xlsx"
    queue = folder / "skip_trace_queue.csv"
    local_ids = run_table is None or "zpid" in run_table.columns
    paths = (book, queue) if run_table is None else ((queue,) if local_ids else ())
    for path in paths:
        if path.is_symlink() or (path.exists() and path.resolve().parent != folder.resolve()):
            raise ValueError("Use regular files in the data folder.")
    if run_table is None and not book.is_file():
        raise ValueError("No saved FSBO workbook found. Use Data imports to add an authorized property dataset.")
    queued = set()
    if local_ids and queue.is_file():
        if queue.stat().st_size > 5_000_000:
            raise ValueError("Review queue exceeds 5 MB.")
        with queue.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if "zpid" not in (reader.fieldnames or []):
                raise ValueError("The review queue needs a zpid column.")
            queued = {r["zpid"].strip() for r in reader if r.get("zpid")}
    table = run_table if run_table is not None else xlsxfile.open_table(book)
    seen, types, matches = set(), set(), []
    count = duplicates = pending = 0
    try:
        id_field = "zpid" if local_ids else "listing_id"
        if not {"address", "home_type", "price", id_field} <= set(table.columns):
            raise ValueError("Expected address, home_type, price and zpid in the listing workbook.")
        for cells in table.rows():
            count += 1
            if count > 10000:
                raise ValueError("Use Data imports for workbooks over 10,000 rows.")
            row = dict(zip(table.columns, cells))
            address = row["address"].strip()[:300]
            identifier = row[id_field].strip()
            key = ("id", identifier) if identifier else ("address", normalize(address))
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            home = row["home_type"].replace("_", " ").replace("-", " ").strip().title()[:80] or "Unknown"
            types.add(home)
            price = listing_price(row["price"])
            review = bool(identifier and identifier in queued)
            pending += review
            if (query.home and home != query.home or query.queued and not review
                    or normalize(query.search) not in normalize(address)
                    or query.minimum is not None and (price is None or price < query.minimum)
                    or query.maximum is not None and (price is None or price > query.maximum)):
                continue
            record = hashlib.sha256(json.dumps([query.run_id, identifier, normalize(address)]).encode()).hexdigest()
            status, evidence, date = classify(row, (decisions or {}).get(record))
            if (query.fsbo and query.fsbo != status) or (query.exclude_agents and status == "Agent-listed"):
                continue
            link = row.get("detail_url", "").split("?")[0].split("#")[0]
            if not local_ids:
                try:
                    parsed = urlsplit(link)
                    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                        link = ""
                except ValueError:
                    link = ""
            elif not re.fullmatch(r"https://(?:www\.)?zillow\.com/homedetails/[A-Za-z0-9._%/-]{1,500}", link):
                link = ""
            matches.append({"record": record, "FSBO status": status, "Evidence": evidence, "Reviewed UTC": date,
                            "Listing label": row.get("listing_label", ""), "Beds": row.get("beds", ""),
                            "Baths": row.get("baths", ""), "Area": row.get("area", ""),
                            "MLS": row.get("mls_name", ""), "MLS number": row.get("mls_number", ""),
                            "Address": address, "Price": price, "Home type": home,
                            "Review": ("Queued" if review else "Not queued") if local_ids else "N/A", "Listing": link})
    finally:
        if table.close:
            table.close()
    if query.order == "address":
        matches.sort(key=lambda r: normalize(r["Address"]))
    else:
        sign = -1 if query.order == "high" else 1
        matches.sort(key=lambda r: (r["Price"] is None, sign * (r["Price"] or 0)))
    for match in matches:
        if match["Price"] is None:
            match["Price"] = ""
    return {"total": len(seen), "duplicates": duplicates, "queued": pending, "queue_available": local_ids and queue.is_file(),
            "types": sorted(types), "matched": len(matches), "rows": matches}


class Cards(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    authorized: Literal[True]
    url: str = Field(max_length=2000)
    mode: Literal["http", "browser", "snapshot"]
    html: str = Field(default="", max_length=3000000)
    selector: str = Field(default="", max_length=200)
    selectors: dict[str, str] = Field(default_factory=dict, max_length=10)
    pages: int = Field(default=1, ge=1, le=20)
    owner_only: bool = False


CARD_COLUMNS = {
    "address": "address, [itemprop=streetAddress], .address, .property-address, .listing-address",
    "price": "[itemprop=price], .price, .listing-price, .property-price",
    "home_type": ".home-type, .property-type, [data-field=property-type]",
    "listing_label": ".listing-type, .listing-label, .badge, .status, [data-field=listing-type]",
    "beds": ".beds, .bedrooms, [itemprop=numberOfBedrooms]",
    "baths": ".baths, .bathrooms, [itemprop=numberOfBathroomsTotal]",
    "area": ".sqft, .area, [itemprop=floorSize]",
    "detail_url": "h2 a[href], h3 a[href], a[href]",
}


def card_rules(request, html):
    from parsel import Selector
    from app.engine.detect import detect
    from app.models import FieldRule

    page = Selector(text=html)
    selectors = {**CARD_COLUMNS, **{k: v for k, v in request.selectors.items() if v.strip()}}
    if selectors.keys() != CARD_COLUMNS.keys():
        raise ValueError("Unexpected column.")
    rules = [FieldRule(name=name, selector=css, type="link" if name == "detail_url" else "text")
             for name, css in selectors.items()]
    rules.append(FieldRule(name="listing_id", selector=selectors["detail_url"], type="link"))
    selector = request.selector
    if not selector:
        candidates = ["[data-property-card]", ".property-card", ".listing-card", "article"]
        selector = next((c for c in candidates if any(node.css(selectors["address"]) for node in page.css(c))), "")
    if not selector:
        selector = next((r["item_selector"] for r in detect(html, request.url)
                         if any(node.css(selectors["address"]) for node in page.css(r["item_selector"])[:5])), "")
    if not selector:
        raise ValueError("No cards.")
    return selector, rules
