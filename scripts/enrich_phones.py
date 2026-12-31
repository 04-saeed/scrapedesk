import argparse
import json
import tempfile
import os
import re
from pathlib import Path

import pandas as pd
import phonenumbers
import requests

CACHE_PATH = Path("data/phone_cache.json")
QUEUE_PATH = Path("data/skip_trace_queue.csv")
SRC_PATH = Path("data/zillow_fsbo.xlsx")
OUT_PATH = Path("data/zillow_fsbo_enriched.xlsx")

# Filtering controls (edit before burning credits)
ALLOWED_HOME_TYPES = {"MULTI_FAMILY"}  # set to None to allow all types
MIN_PRICE = 150_000
MAX_PRICE = 1_500_000
MAX_NEW_LOOKUPS = 10  # cap paid calls per run while testing


def normalize_address(addr: str) -> str:
    cleaned = re.sub(r"\b(apt|unit|ste|suite|#)\s*\w+", "", addr.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", cleaned).split())


def parse_price(val) -> int | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip().upper().replace(",", "").replace("$", "")
    mult = 1_000 if s.endswith("K") else (1_000_000 if s.endswith("M") else 1)
    if mult > 1:
        s = s[:-1]
    try:
        return int(float(s) * mult)
    except ValueError:
        return None


def split_us_address(addr: str) -> dict:
    # Require a complete address. Never infer missing location fields.
    parts = [p.strip() for p in str(addr).split(",")]
    street = parts[0] if len(parts) >= 1 else ""
    city = parts[1] if len(parts) >= 2 else ""
    state, zip_code = "", ""
    if len(parts) >= 3:
        m = re.search(r"\b([A-Z]{2})\s*(\d{5})?\b", parts[2].upper())
        if m:
            state = m.group(1)
            zip_code = m.group(2) or ""
    return {"street": street, "city": city, "state": state, "zip": zip_code}


def should_enrich(row: pd.Series) -> bool:
    home_type = str(row.get("home_type") or "").strip().upper()
    if ALLOWED_HOME_TYPES and home_type not in ALLOWED_HOME_TYPES:
        return False

    price_num = parse_price(row.get("price"))
    if price_num is not None:
        if MIN_PRICE is not None and price_num < MIN_PRICE:
            return False
        if MAX_PRICE is not None and price_num > MAX_PRICE:
            return False
    return True


def actor_input(address: str) -> dict:
    parts = split_us_address(address)
    if not all(parts.values()) or any(c in address for c in ";|\r\n"):
        raise ValueError("Expected street, city, state and five-digit ZIP.")
    query = "{street}; {city} {state} {zip}".format(**parts)
    return {"street_citystatezip": [query]}


def valid_phone(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[+()0-9 .-]+", value):
        return ""
    try:
        number = phonenumbers.parse(value, "US")
    except phonenumbers.NumberParseException:
        return ""
    if not phonenumbers.is_valid_number_for_region(number, "US"):
        return ""
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def lookup_phone_api(row: dict) -> str:
    """Check one address. An address-history match alone cannot identify an owner."""
    token = os.getenv("SKIPTRACE_API_KEY", "").strip()
    actor = os.getenv("APIFY_ACTOR_ID", "").strip().replace("/", "~")
    if not token or actor not in ("thermostatic~skiptrace", "batchdata"):
        print("Missing SKIPTRACE_API_KEY or unsupported APIFY_ACTOR_ID. No request sent.")
        return ""
    try:
        payload = actor_input(row.get("address", ""))
    except ValueError as exc:
        print(exc)
        return ""
    try:
        if actor == "batchdata":
            url = "https://api.batchdata.com/api/v3/property/skip-trace"
            payload = {"requests": [{"propertyAddress": split_us_address(row["address"])}]}
        else:
            url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            json=payload, timeout=120, allow_redirects=False,
        )
    except requests.RequestException as exc:
        print(f"API transport error ({type(exc).__name__}). Check run history before retrying.")
        return ""

    status = f"HTTP {resp.status_code}"
    if not 200 <= resp.status_code < 300:
        print(f"{status}: API request failed. Check permissions, credits and run history.")
        return ""
    if "json" not in resp.headers.get("Content-Type", "").lower():
        print(f"{status}: non-JSON response ({len(resp.content)} bytes).")
        return ""
    try:
        items = resp.json()
    except ValueError:
        print(f"{status}: invalid JSON.")
        return ""
    if actor == "batchdata" and isinstance(items, dict) and isinstance(items.get("results"), dict):
        items = items["results"].get("persons")
    if items == []:
        print(f"{status}: empty dataset []. Check Actor input, run log and coverage.")
        return ""
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        print(f"{status}: unexpected dataset shape ({type(items).__name__}).")
        return ""

    candidates = set()
    for item in items:
        phones = item.get("phoneNumbers" if actor == "batchdata" else "phones")
        if not isinstance(phones, list):
            continue
        for entry in phones:
            value = entry.get("number") if isinstance(entry, dict) else entry
            if number := valid_phone(value):
                candidates.add(number)
    if not candidates:
        keys = sorted({key for item in items for key in item
                       if re.fullmatch("[A-Za-z_]{1,40}", key) and token not in key})
        print(f"{status}: no valid US phones. Dataset keys: {keys[:15]}")
        return ""
    # Do not attach a resident's number to an owner. Use an independently
    # verified public business contact, never the first person in a dataset.
    confirmed = valid_phone(row.get("verified_business_phone"))
    if confirmed and confirmed in candidates:
        print(f"{status}: confirmed business phone matched.")
        return confirmed
    print(f"{status}: {len(items)} records, {len(candidates)} candidate numbers. "
          "No verified business phone match. Nothing cached.")
    return ""


def enrich(queue, cache):
    calls = 0
    for _, row in queue.iterrows():
        key = row["norm_addr"]
        if not key or valid_phone(cache.get(key)):
            continue
        if calls >= MAX_NEW_LOOKUPS:
            break
        calls += 1
        number = valid_phone(lookup_phone_api(row.to_dict()))
        if number:
            cache[key] = number
    return calls


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--test-address", help="One lookup only, without writing any files")
    group.add_argument("--queue", action="store_true", help="Process only the existing queue")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs offline")
    args = parser.parse_args()

    queue = pd.read_csv(QUEUE_PATH, dtype=str, keep_default_na=False)
    queue = queue[queue.apply(should_enrich, axis=1)].copy()
    queue["norm_addr"] = queue["address"].map(normalize_address)
    queue = queue.drop_duplicates("norm_addr")
    if args.test_address:
        queue = queue[queue.norm_addr == normalize_address(args.test_address)]
        if len(queue) != 1:
            raise SystemExit("Expected one matching eligible address in the queue.")
    for address in queue.address:
        actor_input(address)
    if args.dry_run:
        print(f"Validated {len(queue)} queued inputs offline. No API calls or file changes.")
        return
    if args.test_address:
        if not lookup_phone_api(queue.iloc[0].to_dict()):
            raise SystemExit(1)
        return

    if "verified_business_phone" not in queue:
        raise SystemExit("No independently verified business contacts. No batch requests sent.")
    queue = queue[queue["verified_business_phone"].map(valid_phone).ne("")]
    df = pd.read_excel(OUT_PATH if OUT_PATH.exists() else SRC_PATH)
    df["norm_addr"] = df["address"].fillna("").map(normalize_address)
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    if not isinstance(cache, dict):
        raise ValueError("Unexpected cache format. Files unchanged.")
    before = cache.copy()
    calls = enrich(queue, cache)
    if cache == before:
        raise SystemExit("No new confirmed numbers. Cache and workbook unchanged.")
    eligible = df["norm_addr"].isin(queue.norm_addr) & df.apply(should_enrich, axis=1)
    phones = df["norm_addr"].map(cache).map(valid_phone)
    matched = eligible & phones.ne("")
    df["phone_number"] = df["phone_number"].astype(object)
    df.loc[matched, "phone_number"] = phones[matched]
    df.loc[matched, "enrichment_status"] = "enriched"
    with tempfile.TemporaryDirectory(dir=OUT_PATH.parent) as folder:
        book = Path(folder) / OUT_PATH.name
        df.drop(columns=["norm_addr"]).to_excel(book, index=False)
        if cache != before:
            temp = Path(folder) / CACHE_PATH.name
            temp.write_text(json.dumps({k: v for k, v in cache.items() if v}, indent=2), encoding="utf-8")
            temp.replace(CACHE_PATH)
        book.replace(OUT_PATH)
    print(f"Lookups attempted: {calls}. Confirmed rows: {matched.sum()}.")


if __name__ == "__main__":
    main()
