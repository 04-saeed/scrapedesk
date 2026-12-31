import json
import os
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import pandas as pd
import requests
from bs4 import BeautifulSoup

API_TOKEN = os.getenv("SCRAPEDO_TOKEN", "")

SEARCH_URLS = [
    "https://www.zillow.com/homes/6915_rid/",
]



def fetch_html(
    url: str,
    render_js: bool = True,
    super_proxy: bool = True,
    retries: int = 3,
) -> str:
    if not API_TOKEN:
        raise RuntimeError("Set SCRAPEDO_TOKEN in Command Prompt or PowerShell first.")

    params = {
        "token": API_TOKEN,
        "url": url,
        "geoCode": "us",
    }
    if super_proxy:
        params["super"] = "true"
    if render_js:
        params["render"] = "true"

    for attempt in range(1, retries + 1):
        resp = requests.get("https://api.scrape.do", params=params, timeout=120)
        if resp.ok:
            return resp.text

        # Retry transient Scrape.do rotation/gateway errors
        if resp.status_code in (500, 502, 503, 504) and attempt < retries:
            wait = attempt * 5
            print(f"Scrape.do {resp.status_code} on attempt {attempt}/{retries}; retrying in {wait}s...")
            time.sleep(wait)
            continue

        raise RuntimeError(f"Scrape.do {resp.status_code}: {resp.text[:300]}")



def extract_next_data(html: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    return json.loads(tag.string)


def is_fsbo_listing(item: dict, home_info: dict) -> bool:
    sub_type = item.get("listingSubType") or {}
    if sub_type.get("is_FSBO") or sub_type.get("isForSaleByOwner"):
        return True

    status_type = str(item.get("statusType") or home_info.get("homeStatus") or "").upper()
    if "FSBO" in status_type or "BY_OWNER" in status_type:
        return True

    blob = json.dumps(
        {"sub_type": sub_type, "status": status_type, "badge": item.get("badgeInfo")}
    ).lower()
    return "for sale by owner" in blob or "by owner" in blob or '"is_fsbo": true' in blob


def parse_search_results(html: str) -> list[dict]:
    data = extract_next_data(html)
    if not data:
        return []

    list_results = (
        data.get("props", {})
        .get("pageProps", {})
        .get("searchPageState", {})
        .get("cat1", {})
        .get("searchResults", {})
        .get("listResults", [])
    )

    all_rows = []
    fsbo_rows = []

    for item in list_results:
        home_info = (item.get("hdpData") or {}).get("homeInfo") or {}
        detail_url = item.get("detailUrl") or ""
        if detail_url.startswith("/"):
            detail_url = f"https://www.zillow.com{detail_url}"

        row = {
            "zpid": str(item.get("zpid") or ""),
            "address": item.get("address") or home_info.get("streetAddress", ""),
            "home_type": home_info.get("homeType") or item.get("homeType", ""),
            "price": item.get("price") or home_info.get("price", ""),
            "detail_url": detail_url,
            "phone_number": "",
            "enrichment_status": "pending",
        }
        all_rows.append(row)
        if is_fsbo_listing(item, home_info):
            fsbo_rows.append(row)

    print(f"Filtered FSBO: {len(fsbo_rows)} of {len(all_rows)} listings.")
    return fsbo_rows or all_rows


def build_page_url(base_url: str, page: int) -> str:
    parts = urlsplit(base_url)
    if "searchQueryState=" not in parts.query:
        return base_url if page <= 1 else f"{base_url.rstrip('/')}/{page}_p/"

    qs = parse_qs(parts.query, keep_blank_values=True)
    raw_state = qs.get("searchQueryState", ["{}"])[0]

    try:
        state = json.loads(raw_state)
    except json.JSONDecodeError:
        # Fallback: don't crash on a malformed searchQueryState URL
        return base_url if page <= 1 else f"{base_url}&page={page}"

    pagination = state.setdefault("pagination", {})
    if page <= 1:
        pagination.pop("currentPage", None)
    else:
        pagination["currentPage"] = page

    qs["searchQueryState"] = [json.dumps(state, separators=(",", ":"))]
    new_query = urlencode(qs, doseq=True)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))



def collect_all_pages(base_url: str, max_pages: int = 2, delay_seconds: float = 2.5) -> list[dict]:
    by_key: dict[str, dict] = {}

    for page in range(1, max_pages + 1):
        page_url = build_page_url(base_url, page)
        print(f"[page {page}] Fetching search results...")
        html = fetch_html(page_url, render_js=True, super_proxy=True)
        rows = parse_search_results(html)
        if not rows:
            print(f"[page {page}] Empty results — stopping.")
            break

        new_count = 0
        for row in rows:
            key = row["zpid"] or row["detail_url"]
            if key and key not in by_key:
                by_key[key] = row
                new_count += 1

        print(f"[page {page}] {len(rows)} cards ({new_count} new, {len(by_key)} total).")
        if new_count == 0:
            break
        time.sleep(delay_seconds)

    return list(by_key.values())


def main(max_pages: int = 2, delay_seconds: float = 2.5) -> None:
    merged: dict[str, dict] = {}

    for base_url in SEARCH_URLS:
        rows = collect_all_pages(base_url, max_pages=max_pages, delay_seconds=delay_seconds)
        for row in rows:
            key = row["zpid"] or row["detail_url"]
            if key and key not in merged:
                merged[key] = row

    out_path = Path("data/zillow_fsbo.xlsx")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["zpid", "address", "home_type", "price", "phone_number", "enrichment_status", "detail_url"]
    df = pd.DataFrame(list(merged.values()))
    if df.empty:
        df = pd.DataFrame(columns=cols)
    else:
        df = df[cols]

    df.to_excel(out_path, index=False)
    print(f"Saved {len(df)} rows to {out_path.resolve()}")


if __name__ == "__main__":
    main()
