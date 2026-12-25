"""A small picture of the page the browser has just loaded, for the live run screen.

Only the visible part of the page is kept, as a JPEG, one file per run: each new picture replaces the last one. The file stays
on this computer (data/screens), is sent to nobody and is removed when the scraper is deleted. A run that uses a saved sign-in
session is never photographed, because such pages show account data (the spider does not even ask for a picture then), and
the picture is not part of any export or diagnostic report. Taking the picture is best effort: any problem is ignored, so a
picture can never stop or slow down a run for more than a few seconds."""

import os
import time
from pathlib import Path

from app import config

MAX_BYTES = 400_000  # a picture over this size is retried once with a lower quality, then dropped
MIN_GAP_SECONDS = 2.0  # at most one picture every two seconds, however many pages load
TIMEOUT_MS = 4000

_taken: dict[int, float] = {}  # run id -> when the last picture was taken (monotonic clock)


def _clock() -> float:
    return time.monotonic()


def path_for(run_id: int) -> Path:
    return config.SCREEN_DIR / f"run_{int(run_id)}.jpg"


def taken_at(run_id: int) -> str | None:
    """When the kept picture of this run was made (ISO 8601, UTC), or None if there is none."""
    try:
        stamp = path_for(run_id).stat().st_mtime
    except OSError:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(stamp))


def read(run_id: int) -> bytes | None:
    try:
        path = path_for(run_id)
        if path.stat().st_size > MAX_BYTES:
            return None
        return path.read_bytes()
    except OSError:
        return None


def forget(run_id: int) -> None:
    for path in (path_for(run_id), path_for(run_id).with_suffix(".tmp")):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # Windows keeps a file open while it is being read; the next clean-up gets it


def _write(run_id: int, data: bytes) -> None:
    path = path_for(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(data)
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass  # not every file system has these permissions
    os.replace(temporary, path)


async def capture(page, run_id: int) -> None:
    """A Playwright page method: keep a picture of what the page shows now. Never raises."""
    try:
        if not run_id:
            return
        now = _clock()
        if now - _taken.get(run_id, -MIN_GAP_SECONDS) < MIN_GAP_SECONDS:
            return
        _taken[run_id] = now
        for quality in (60, 35):
            data = await page.screenshot(type="jpeg", quality=quality, timeout=TIMEOUT_MS, animations="disabled",
                                         caret="hide")
            if data and len(data) <= MAX_BYTES:
                _write(run_id, data)
                return
    except Exception:  # noqa: BLE001 - a picture is a convenience; nothing about it may stop a crawl
        return
