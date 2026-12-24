"""Keeps one import or preview inside a memory and time budget.

A file can be built to make a reader use all the memory of the computer, or to take forever. The import runs in its own
process (never inside the dashboard), and this watchdog stops that process when it goes over the limits in app/config.py
(MAX_IMPORT_MEMORY_MB, MAX_IMPORT_SECONDS), saying why.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable

import psutil

from app.files.limits import Limits, megabytes


def how_long(seconds: int) -> str:
    """A time limit in words: '90 seconds', '1 minute', '60 minutes'."""
    if seconds < 120 and seconds % 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes = seconds // 60
    return f"{minutes} minute{'s' if minutes != 1 else ''}" if seconds >= 60 else f"{seconds} seconds"


class Watchdog(threading.Thread):
    def __init__(self, limits: Limits, on_trip: Callable[[str], None], interval: float = 1.0):
        super().__init__(daemon=True, name="import-watchdog")
        self.limits = limits
        self.on_trip = on_trip
        self.interval = interval
        self.finished = threading.Event()
        self.started_at = time.monotonic()
        self.process = psutil.Process()
        self.peak = 0

    def problem(self) -> str:
        used = self.process.memory_info().rss
        self.peak = max(self.peak, used)
        if used > self.limits.memory_bytes:
            return (f"The import used more than {megabytes(self.limits.memory_bytes)} of memory (MAX_IMPORT_MEMORY_MB in the "
                    ".env file) and was stopped. The file may be damaged or built to use all of the computer's memory.")
        if time.monotonic() - self.started_at > self.limits.seconds:
            return (f"The import ran for more than {how_long(self.limits.seconds)} (MAX_IMPORT_SECONDS in the .env "
                    "file) and was stopped.")
        return ""

    def run(self) -> None:
        while not self.finished.wait(self.interval):
            reason = self.problem()
            if reason:
                self.on_trip(reason)
                return

    def stop(self) -> None:
        self.finished.set()


def exit_now(code: int = 2) -> None:
    """Leave this process at once, without waiting for the thread that is stuck reading the file."""
    os._exit(code)
