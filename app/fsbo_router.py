"""Trigger Apify Zillow FSBO actor runs, deduplicate by address, and keep all columns."""
import csv
import io
import os
import re
import threading
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd
from apify_client import ApifyClient
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app import config

router = APIRouter(prefix="/api/fsbo")
_lock = threading.Lock()

_abbr = {
    "street": "st", "avenue": "ave", "boulevard": "blvd", "drive": "dr",
    "place": "pl", "road": "rd", "court": "ct", "lane": "ln", "view": "vw",
    "summit": "smt", "parkway": "pkwy", "circle": "cir", "way": "wy",
}
_entity = re.compile(
    r"\b(llc|inc|corp|lp|ltd|trust|revocable|living trust|holdings|properties|group|ventures)\b",
    re.I,
)


class Pull(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    location: str = Field(min_length=2, max_length=100)
    max_results: int = Field(strict=True, ge=1, le=500)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _initial():
    return dict(
        state="idle", started_at=None, finished_at=None, location=None,
        max_results=None, row_count=0, column_count=0, dedup_count=0,
        error=None, log_tail=[], csv_url=None,
    )


_status = _initial()


def _norm_address(addr: str) -> str:
    if not isinstance(addr, str):
        return ""
    s = re.sub(r"[.,#]", " ", addr.lower().strip())
    return " ".join(_abbr.get(t, t) for t in s.split())


def _prepare_df(items: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(items)
    if df.empty:
        return df

    candidates = ["address", "full_address", "inputAddress", "propertyAddress", "streetAddress", "street"]
    addr_col = next((c for c in candidates if c in df.columns), None)
    if addr_col:
        raw_addr = df[addr_col].fillna("").astype(str)
    else:
        parts = [c for c in ["street", "city", "state", "zip", "postalCode"] if c in df.columns]
        if not parts:
            df["norm_address"] = ""
            return df
        raw_addr = df[parts].fillna("").astype(str).agg(" ".join, axis=1)

    df["norm_address"] = raw_addr.apply(_norm_address)
    df = df[df["norm_address"] != ""].drop_duplicates(subset=["norm_address"], keep="first")

    if "owner_name" in df.columns:
        df["owner_type"] = (
            df["owner_name"]
            .fillna("")
            .astype(str)
            .map(lambda v: "entity_or_trust" if _entity.search(v) else "individual_or_unknown")
        )
    return df


def _run(request: Pull):
    try:
        token = (os.getenv("APIFY_TOKEN") or "").strip()
        actor_id = (os.getenv("APIFY_ACTOR_ID") or "scrapesage/zillow-scraper").strip()
        if not token:
            raise RuntimeError("Set APIFY_TOKEN in .env and restart ScrapeDesk.")

        run_input = {
            "deduplicateResults": True,
            "extractAgentLeads": False,
            "forSaleByOwnerOnly": True,
            "includePending": False,
            "includePropertyDetails": True,
            "listingType": "forSale",
            "locations": [request.location],
            "matchListingType": False,
            "maxResults": request.max_results,
            "monitorMode": False,
            "openHousesOnly": False,
            "priceCutsOnly": False,
            "saleTypes": [],
            "homeTypes": [],
            "daysOnZillow": "",
            "sort": "relevant",
            "maxPhotosPerListing": 10,
            "maxResultsPerSearch": 0,
            "maxRunSeconds": 240,
            "detailConcurrency": 8,
            "monitorStoreName": "zillow-scraper-monitor",
            "proxyConfiguration": {
                "useApifyProxy": True,
                "apifyProxyGroups": ["RESIDENTIAL"],
            },
        }

        with _lock:
            _status["log_tail"] = [f"Starting actor {actor_id} for {request.location}"]

        client = ApifyClient(token)
        run = client.actor(actor_id).call(run_input=run_input)
        if not run:
            raise RuntimeError("Apify actor returned no run metadata.")

        dataset_id = run.get("defaultDatasetId") if isinstance(run, dict) else getattr(run, "default_dataset_id", None)
        if not dataset_id:
            raise RuntimeError("Apify run did not return a dataset ID.")

        items = list(client.dataset(dataset_id).iterate_items())
        df = _prepare_df(items)

        buf = io.StringIO()
        df.to_csv(buf, index=False)
        csv_bytes = buf.getvalue().encode("utf-8-sig")

        folder = config.DATA_DIR / "fsbo" / uuid4().hex
        folder.mkdir(parents=True)
        out_path = folder / "fsbo_ready_for_filter.csv"
        out_path.write_bytes(csv_bytes)

        (config.ROOT / "fsbo_ready_for_filter.csv").write_bytes(csv_bytes)

        result = dict(
            state="succeeded",
            row_count=len(items),
            column_count=len(df.columns),
            dedup_count=len(df),
            csv_url=f"/api/fsbo/csv/{folder.name}",
            error=None,
            log_tail=[f"Actor finished ({dataset_id})", f"Saved {len(df)} rows, {len(df.columns)} columns"],
        )
    except Exception as exc:
        msg = str(exc) or "Apify FSBO pull failed."
        result = dict(state="failed", error=msg, log_tail=[msg])

    with _lock:
        _status.update(result, finished_at=_now())


@router.post("/pull", status_code=202)
def pull(request: Pull):
    with _lock:
        if _status["state"] == "running":
            raise HTTPException(409, "An import is already running.")
        _status.update(_initial())
        _status.update(request.model_dump(), state="running", started_at=_now(), log_tail=["Queued Apify actor run"])
        try:
            threading.Thread(target=_run, args=(request,), daemon=True).start()
        except RuntimeError:
            _status.update(state="failed", finished_at=_now(), error="Worker unavailable.")
        return _status.copy()


@router.get("/status")
def status():
    with _lock:
        result = _status.copy()
    result["prepared"] = prepared_info()
    return result


def prepared_path():
    return config.ROOT / "fsbo_ready_for_filter.csv"


def prepared_info():
    path = prepared_path()
    if path.is_symlink() or not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            columns = next(reader, [])
            if not columns or "norm_address" not in columns:
                return None
            count = sum(1 for row in reader if row)
    except (OSError, UnicodeError, csv.Error):
        return None
    return dict(row_count=count, column_count=len(columns), csv_url="/api/fsbo/prepared")


@router.get("/prepared")
def prepared_download():
    if not prepared_info():
        raise HTTPException(404, "No readable prepared CSV in the project folder.")
    path = prepared_path()
    return FileResponse(path, filename=path.name, media_type="text/csv",
                        headers={"Cache-Control": "no-store"})


@router.get("/csv/{key}")
def download(key: str):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise HTTPException(404)
    path = config.DATA_DIR / "fsbo" / key / "fsbo_ready_for_filter.csv"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, filename=path.name, headers={"Cache-Control": "no-store"})
