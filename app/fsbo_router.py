"""Read an authorized, completed Apify dataset. No Actor execution."""
import json
import os
import re
import threading
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app import config, netguard
from app.export import to_csv

router = APIRouter(prefix="/api/fsbo")
_lock = threading.Lock()
_columns = ["address", "norm_address", "price", "home_type", "zpid", "listing_id", "owner_type"]
_abbr = {
    "street": "st", "avenue": "ave", "boulevard": "blvd", "drive": "dr",
    "place": "pl", "road": "rd", "court": "ct", "lane": "ln", "view": "vw",
    "summit": "smt", "parkway": "pkwy", "circle": "cir", "way": "wy",
}
_entity = re.compile(r"\b(llc|inc|corp|lp|ltd|trust|revocable|holdings|properties|group|ventures)\b", re.I)


class Pull(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    location: str = Field(min_length=2, max_length=100, pattern=r"^[\p{L}0-9][\p{L}0-9 .,'-]+$")
    max_results: int = Field(strict=True, ge=1, le=500)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _initial():
    return dict(state="idle", started_at=None, finished_at=None, location=None,
                max_results=None, row_count=0, dedup_count=0, error=None, log_tail=[], csv_url=None)


_status = _initial()


def _key(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


def prepare(items, request):
    rows = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError

        def field(*names):
            for name in names:
                value = item.get(name)
                if type(value) in (str, int, float) and str(value).strip():
                    return str(value).strip()
            return ""

        address = field("address", "full_address", "inputAddress", "propertyAddress",
                        "streetAddress", "street")
        if not address:
            continue
        for part in (field("city"), field("state"), field("zip", "postalCode")):
            if part and f" {_key(part)} " not in f" {_key(address)} ":
                address += ", " + part
        if f" {_key(request.location)} " not in f" {_key(address)} ":
            continue
        norm = " ".join(_abbr.get(t, t) for t in re.sub(r"[.,#]", " ", address.lower()).split())
        owner = field("owner_name")
        category = ("entity_or_trust" if _entity.search(owner) else "individual_or_unknown") if owner else ""
        rows.setdefault(norm, dict(address=address, norm_address=norm, price=field("price"),
                                   home_type=field("home_type", "homeType", "propertyType"),
                                   zpid=field("zpid"), listing_id=field("listing_id", "id", "zpid"),
                                   owner_type=category))
        if len(rows) == request.max_results:
            break
    return list(rows.values())


def _run(request):
    failure = "Set APIFY_TOKEN and APIFY_DATASET_ID in .env and restart ScrapeDesk."
    try:
        token = os.getenv("APIFY_TOKEN")
        dataset = os.getenv("APIFY_DATASET_ID", "")
        if not token or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", dataset):
            raise ValueError
        failure = "Could not read Apify dataset. Check access, ID and response size."
        response = netguard.guarded_get(
            f"https://api.apify.com/v2/datasets/{dataset}/items?format=json&limit=500",
            headers={"Authorization": "Bearer " + token}, max_redirects=0,
            timeout=45, max_bytes=16 * 1024 * 1024)
        if response.status != 200:
            failure = f"Apify returned HTTP {response.status}."
            raise ValueError
        failure = "Invalid dataset response."
        items = json.loads(response.body)
        if not isinstance(items, list) or len(items) > 500:
            raise ValueError
        rows = prepare(items, request)
        failure = "Could not save the cleaned CSV."
        content = to_csv(rows, _columns)
        if token.encode() in content:
            raise ValueError
        folder = config.DATA_DIR / "fsbo" / uuid4().hex
        folder.mkdir(parents=True)
        (folder / "fsbo_ready_for_filter.csv").write_bytes(content)
        result = dict(state="succeeded", row_count=len(items), dedup_count=len(rows),
                      csv_url=f"/api/fsbo/csv/{folder.name}", log_tail=["Dataset read", "CSV saved"])
    except Exception:
        result = dict(state="failed", error=failure, log_tail=[failure])
    with _lock:
        _status.update(result, finished_at=_now())


@router.post("/pull", status_code=202)
def pull(request: Pull):
    with _lock:
        if _status["state"] == "running":
            raise HTTPException(409, "An import is already running.")
        _status.update(_initial())
        _status.update(request.model_dump(), state="running", started_at=_now(), log_tail=["Reading dataset"])
        try:
            threading.Thread(target=_run, args=(request,), daemon=True).start()
        except RuntimeError:
            _status.update(state="failed", finished_at=_now(), error="Worker unavailable.")
        return _status.copy()


@router.get("/status")
def status():
    with _lock:
        return _status.copy()


@router.get("/csv/{key}")
def download(key: str):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise HTTPException(404)
    path = config.DATA_DIR / "fsbo" / key / "fsbo_ready_for_filter.csv"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, filename=path.name, headers={"Cache-Control": "no-store"})
