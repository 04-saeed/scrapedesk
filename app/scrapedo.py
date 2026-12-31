"""Local encrypted Scrape.do credentials and explicit account checks only."""
import json
import logging
import time
from collections import deque
from contextvars import ContextVar
from threading import Lock
from typing import Literal
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, SecretStr

from app import db, netguard, vault

KEY = "scrapedo-token"
_recent = deque()
_lock = Lock()
_checking = ContextVar("scrapedo_account_check", default=False)


# HTTPX logs even successful requests with the full (IP-pinned) query URL.
# Suppress transport logging only in this check's context.
def _public_request(record):
    return not _checking.get()


for _logger in ("httpx", "httpcore.http11", "httpcore.http2", "httpcore.connection"):
    logging.getLogger(_logger).addFilter(_public_request)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["test", "save", "refresh", "remove"]
    token: SecretStr = SecretStr("")


def usage(token):
    with _lock:
        now = time.monotonic()
        while _recent and now - _recent[0] >= 60:
            _recent.popleft()
        if len(_recent) >= 10:
            raise HTTPException(429, "Account check limit reached. Wait one minute.")
        _recent.append(now)

    marker = _checking.set(True)
    try:
        result = netguard.guarded_get("https://api.scrape.do/info?" + urlencode({"token": token}),
                                      max_redirects=0, timeout=12, max_bytes=32768, policy=netguard.Policy())
        if result.status == 429:
            raise HTTPException(429, "Scrape.do rate limit reached. Wait one minute.")
        if result.status in (400, 401, 403):
            raise HTTPException(422, "Scrape.do rejected the request. Check the API token.")
        if result.status != 200:
            raise ValueError
        data = json.loads(result.body)
        if not isinstance(data, dict) or type(data.get("IsActive")) is not bool:
            raise ValueError
        stats = {"active": data["IsActive"]}
        for key, field in (("limit", "MaxMonthlyRequest"), ("remaining", "RemainingMonthlyRequest"),
                           ("concurrency", "ConcurrentRequest"), ("available", "RemainingConcurrentRequest")):
            if type(data.get(field)) is not int or data[field] < 0:
                raise ValueError
            stats[key] = data[field]
        return stats
    except (OSError, ValueError, RecursionError, httpx.HTTPError, netguard.BlockedDestination):
        raise HTTPException(502, "Could not verify Scrape.do usage. Check connectivity and retry.") from None
    finally:
        _checking.reset(marker)


def settings(request=None):
    stats = None
    saved = db.meta_get(KEY)
    try:
        if request and request.action == "remove":
            db.meta_set(KEY, "")
            saved = ""
        elif request:
            token = request.token.get_secret_value().strip()
            if request.action == "refresh":
                token = vault.decrypt(saved) if saved else ""
            if not token or len(token) > 512 or not token.isascii() or not token.isprintable() or " " in token:
                raise HTTPException(422, "Enter a valid Scrape.do API token.")
            stats = usage(token)
            if request.action == "save":
                saved = vault.seal_private(token)
                db.meta_set(KEY, saved)
    except vault.VaultError:
        raise HTTPException(409, "Could not access the local credential vault.") from None
    return JSONResponse({"configured": bool(saved), "usage": stats}, headers={"Cache-Control": "no-store"})
