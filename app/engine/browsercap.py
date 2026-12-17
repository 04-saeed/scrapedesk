"""A size limit for every response Chromium receives - HTTPS included.

The browser guard (browserguard.py) sits between Chromium and the internet, but HTTPS passes through it
as one encrypted tunnel: it can count the bytes of the whole tunnel (that is what the per-run limit
MAX_RUN_MB uses) and it cannot tell where one response ends and the next begins. So it cannot enforce
"no single response may be bigger than MAX_RESPONSE_MB" for HTTPS, the way it does for plain HTTP.

Chromium itself can: through its DevTools protocol it reports every response as it arrives, already
decrypted and decompressed, request by request. This module listens to that report. When one response
passes the limit - or announces in its headers that it will - the page is closed, which cancels every
transfer that belongs to it, and the person is told why. Nothing is intercepted, changed or slowed down:
the browser is only watched.

What is and is not covered (the same for HTTP and HTTPS):

* Covered: the page itself, its scripts, style sheets, XHR / fetch calls and frames from the same site,
  and new windows the page opens.
* Not measured one by one: frames of other sites, and web workers. Chromium runs those in separate
  processes that report to separate DevTools connections. Their bytes still count towards the limit for
  the whole run (MAX_RUN_MB), which stops the crawl.
* The limit is "about": events arrive in chunks, so a response can overshoot by the chunks that were
  already on their way (a few megabytes at most), never by more.
"""

from __future__ import annotations

import asyncio
import logging

from app import config, netguard
from app.engine import guard

log = logging.getLogger(__name__)


def too_big_message(host: str) -> str:
    return (f"A response from {host or 'the website'} is larger than the limit of "
            f"{netguard.megabytes(config.MAX_RESPONSE_BYTES)} (MAX_RESPONSE_MB in the .env file), "
            "so the page was not loaded.")


class ResponseCap:
    """Watches one page. `report` is told the reason once, then the page is closed."""

    def __init__(self, page, limit: int, report):
        self.page = page
        self.limit = limit
        self.report = report
        self.urls: dict[str, str] = {}
        self.sizes: dict[str, int] = {}
        self.tripped = False

    # -- events from Chromium's DevTools protocol (Network domain)
    def started(self, event: dict) -> None:
        self.urls[event["requestId"]] = event.get("request", {}).get("url", "")

    def headers(self, event: dict) -> None:
        """A response that says it is too big is stopped before its body arrives."""
        headers = {name.lower(): value for name, value in (event.get("response", {}).get("headers") or {}).items()}
        try:
            declared = int(str(headers.get("content-length", "")).strip())
        except ValueError:
            return
        if declared > self.limit:
            self.stop(event["requestId"], event.get("response", {}).get("url") or self.urls.get(event["requestId"], ""))

    def data(self, event: dict) -> None:
        """`dataLength` is what the page gets after decompression, so a "compression bomb" is counted at its real size."""
        key = event["requestId"]
        self.sizes[key] = self.sizes.get(key, 0) + int(event.get("dataLength") or 0)
        if self.sizes[key] > self.limit:
            self.stop(key, self.urls.get(key, ""))

    def finished(self, event: dict) -> None:
        self.sizes.pop(event["requestId"], None)
        self.urls.pop(event["requestId"], None)

    # -- the reaction
    def stop(self, key: str, url: str) -> None:
        if self.tripped:
            return
        self.tripped = True
        host = guard.url_host(url)
        self.report(too_big_message(host))
        asyncio.ensure_future(self.close())

    async def close(self) -> None:
        try:
            await self.page.close(run_before_unload=False)
        except Exception as problem:  # already closed, or the browser is gone
            log.debug("Closing the page after an oversize response: %s", problem)


async def watch(page, report) -> None:
    """Start watching `page` (and any window it opens)."""
    cap = ResponseCap(page, config.MAX_RESPONSE_BYTES, report)
    session = await page.context.new_cdp_session(page)
    # Do not let this second watcher keep copies of response bodies: it only needs the sizes.
    await session.send("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0})
    session.on("Network.requestWillBeSent", cap.started)
    session.on("Network.responseReceived", cap.headers)
    session.on("Network.dataReceived", cap.data)
    session.on("Network.loadingFinished", cap.finished)
    session.on("Network.loadingFailed", cap.finished)


def watch_new_windows(context, report) -> None:
    """Pages a watched page opens itself (window.open, target=_blank) are watched too. A page that
    Scrapy opened has no opener and is watched by attach(); this is only for the ones it did not open."""
    if getattr(context, "_scrapedesk_windows", False):
        return
    context._scrapedesk_windows = True

    def opened(popup) -> None:
        async def start():
            try:
                if await popup.opener() is None:
                    return
                await watch(popup, report)
            except Exception as problem:
                log.warning("A new browser window could not be watched, so it was closed: %s", problem)
                await popup.close(run_before_unload=False)

        asyncio.ensure_future(start())

    context.on("page", opened)


async def attach(page, request=None) -> None:
    """Called by scrapy-playwright for every page it opens (meta "playwright_page_init_callback").

    Fails closed: if the watcher cannot start, the page is closed so nothing is loaded unwatched
    (scrapy-playwright itself would only log a warning and carry on).
    """
    budget = guard.BUDGET
    try:
        await watch(page, budget.note_oversize)
        watch_new_windows(page.context, budget.note_oversize)
    except Exception as problem:
        budget.note_oversize("The browser's download monitor could not be started, so the page was not loaded "
                             f"({str(problem).splitlines()[0][:150]}).")
        await page.close(run_before_unload=False)
        raise
