"""Explicit one-time transfers. Credentials and recipient URLs are never saved."""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import db, explorer, netguard, redact, vault


class Transfer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["webhook", "rest", "sheets"]
    action: Literal["test", "send"]
    destination: str = Field(max_length=2048, pattern=r"^[!-~]+$", repr=False)
    token: str = Field(default="", max_length=4096, pattern=r"^[A-Za-z0-9._~+/-]*=*$", repr=False)
    columns: list[str] = Field(default_factory=list, max_length=100)
    q: str = Field(default="", max_length=500)
    expected_rows: int = Field(default=0, ge=0)
    view: explorer.View = Field(default_factory=explorer.View)
    confirmed: bool = False


def endpoint(request):
    if request.kind == "sheets":
        import re
        if not request.token or not re.fullmatch(r"[a-zA-Z0-9_-]{1,200}", request.destination):
            raise HTTPException(422, "Enter a spreadsheet ID and OAuth access token.")
        base = "https://sheets.googleapis.com/v4/spreadsheets/" + request.destination
        return base + ("?fields=spreadsheetId" if request.action == "test" else
                       "/values/A1:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS")
    if not request.destination.startswith("https://") or any(c in request.destination for c in "#\\"):
        raise HTTPException(422, "Enter a public HTTPS endpoint without fragments.")
    return request.destination


def payload(run, request, available):
    columns = request.columns
    if not columns or len(set(columns)) != len(columns) or set(columns) - set(available):
        raise HTTPException(422, "Choose distinct columns from this run.")
    if run["status"] != "completed" or not 1 <= request.expected_rows <= 1000:
        raise HTTPException(422, "Choose 1 to 1,000 rows from a completed run.")
    secrets = [request.token, request.destination]
    for encrypted in db.secret_rows(run["scraper_id"]).values():
        secrets.extend(redact.secret_parts(vault.decrypt(encrypted)))
    rows = []
    size = 0
    for row in request.view.stream(run["id"], request.q, available):
        selected = redact.redact_data({key: row.get(key, "") for key in columns}, extra=secrets)
        size += len(json.dumps(selected).encode())
        if size > 1_000_000 or len(rows) >= 1000:
            raise HTTPException(422, "Transfer too large. Narrow your search or choose fewer columns.")
        rows.append(selected)
    if len(rows) != request.expected_rows:
        raise HTTPException(409, "Row count changed. Refresh and review your selection.")
    if request.kind == "sheets":
        data = {"values": [columns] + [[str(row.get(k, "")) for k in columns] for row in rows]}
    elif request.kind == "webhook":
        data = {"event": "export", "rows": rows}
    else:
        data = rows
    body = json.dumps(data, allow_nan=False).encode()
    if len(body) > 1_000_000:
        raise HTTPException(422, "Transfer exceeds one megabyte.")
    return body


def deliver(run, request, available):
    if not request.confirmed:
        raise HTTPException(409, "Confirm permission for this transfer.")
    url = endpoint(request)
    sending = request.action == "send"
    try:
        body = payload(run, request, available) if sending else None
        method = "POST" if sending else "GET" if request.kind == "sheets" else "HEAD"
        status = netguard.deliver_once(url, method, request.token, body)
    except vault.VaultError:
        raise HTTPException(409, "Unlock saved credentials before exporting.") from None
    except netguard.BlockedDestination:
        raise HTTPException(422, "Only public HTTPS destinations on port 443 are allowed.") from None
    except (OSError, ValueError):
        raise HTTPException(502, "Delivery unconfirmed. Check the recipient before retrying.") from None
    if not 200 <= status < 300:
        raise HTTPException(502, f"Recipient returned HTTP {status}. Check access and delivery before retrying.")
    return {"status": status, "submitted": request.expected_rows if sending else 0}
