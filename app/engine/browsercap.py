"""A size limit for every response Chromium receives - HTTPS included.

The browser guard (browserguard.py) sits between Chromium and the internet, but HTTPS passes through it
as one encrypted tunnel: it can count the bytes of the whole tunnel (that is what the per-run limit
MAX_RUN_MB uses) and it cannot tell where one response ends and the next begins. So it cannot enforce
"no single response may be bigger than MAX_RESPONSE_MB" for HTTPS, the way it does for plain HTTP.

Chromium itself can: through its DevTools protocol it reports every response as it arrives, already
decrypted and decompressed, request by request. This module listens to that report. When one response
passes the limit - or announces in its headers that it will - the page is closed, which cancels every
transfer that belongs to it, and the person is told why. A separate detail-page
check intercepts document navigation to enforce the selected origin.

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
import re
from urllib.parse import urlsplit

from app import config, netguard
from app.engine import guard

log = logging.getLogger(__name__)
CLOSE_TIMEOUT = 2.0


def track(context, coroutine):
    """Own cleanup and popup tasks until completion on the context's Playwright loop."""
    tasks = getattr(context, "_scrapedesk_tasks", None)
    if tasks is None:
        tasks = context._scrapedesk_tasks = set()
    task = asyncio.create_task(coroutine)
    tasks.add(task)

    def completed(done):
        tasks.discard(done)
        if not done.cancelled() and done.exception() is not None:
            log.warning("Browser cleanup task failed (%s)", type(done.exception()).__name__)

    task.add_done_callback(completed)
    return task


async def drain(context):
    """Finish pending guard work before the browser owner disconnects Playwright."""
    tasks = set(getattr(context, "_scrapedesk_tasks", ()))
    if tasks:
        _, pending = await asyncio.wait(tasks, timeout=3 * CLOSE_TIMEOUT + 0.5)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


async def close_guarded(page, session=None):
    """Preserve sibling tabs normally. Escalate only when a blocked tab cannot be closed."""
    context = page.context
    closed = asyncio.Event()

    def confirmed(*_):
        closed.set()

    page.on("close", confirmed)
    try:
        if session is not None and not page.is_closed():
            # Interrupt streaming HTML parsing before asking the renderer to
            # close. A busy renderer can otherwise defer closure for seconds.
            try:
                async with asyncio.timeout(0.3):
                    await session.send("Page.stopLoading")
            except Exception:
                pass  # detached or unresponsive target; close it below
        await _close_targets(page, context, closed)
    finally:
        page.remove_listener("close", confirmed)


async def _close_targets(page, context, closed):
    for target in (page, context, context.browser):
        if page.is_closed() or closed.is_set():
            return
        if target is None:
            continue
        try:
            async with asyncio.timeout(CLOSE_TIMEOUT):
                if target is page:
                    await page.close(run_before_unload=False)
                else:
                    await target.close()
                # The protocol acknowledgement can precede delivery of the close
                # event. Do not tear down healthy pages during that interval.
                if not page.is_closed():
                    await closed.wait()
        except Exception as error:
            log.warning("Guard shutdown of %s failed (%s)", type(target).__name__, type(error).__name__)
    if not page.is_closed():
        log.warning("Browser guard could not confirm page closure. Worker cleanup required.")


def too_big_message(host: str) -> str:
    return (f"A response from {host or 'the website'} is larger than the limit of "
            f"{netguard.megabytes(config.MAX_RESPONSE_BYTES)} (MAX_RESPONSE_MB in the .env file), "
            "so the page was not loaded.")


class ResponseCap:
    """Watches one page. `report` is told the reason once, then the page is closed."""

    def __init__(self, page, limit: int, report, session=None):
        self.page = page
        self.session = session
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
        track(self.page.context, close_guarded(self.page, self.session))
        self.report(too_big_message(host))


async def watch(page, report) -> None:
    """Start watching `page` (and any window it opens)."""
    session = await page.context.new_cdp_session(page)
    cap = ResponseCap(page, config.MAX_RESPONSE_BYTES, report, session)
    session.on("Network.requestWillBeSent", cap.started)
    session.on("Network.responseReceived", cap.headers)
    session.on("Network.dataReceived", cap.data)
    session.on("Network.loadingFinished", cap.finished)
    session.on("Network.loadingFailed", cap.finished)
    # Install listeners first, especially for popups already navigating.
    await session.send("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0})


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
                if not popup.is_closed():
                    log.warning("Closing unmonitored popup (%s)", type(problem).__name__)
                    await close_guarded(popup)

        track(context, start())

    context.on("page", opened)


async def restrict_documents(page, origin) -> None:
    """Check document requests including Chromium's internal redirects before sending."""
    session = await page.context.new_cdp_session(page)

    async def paused(event):
        try:
            allowed = netguard.parse_url(event["request"]["url"]).origin == origin
        except netguard.BlockedDestination:
            allowed = False
        params = {"requestId": event["requestId"]}
        if not allowed:
            params["errorReason"] = "BlockedByClient"
        try:
            await session.send("Fetch.continueRequest" if allowed else "Fetch.failRequest", params)
        except Exception:
            if not page.is_closed():
                await close_guarded(page)

    # Intercepting documents also takes over Chromium's proxy challenge.
    # Only the worker's ephemeral local proxy may receive that login.
    attempted = set()

    async def authenticate(event):
        challenge = event["authChallenge"]
        login = guard.BUDGET.local_guard.browser_settings
        key = event["requestId"]
        answer = {"response": "CancelAuth"}
        if (challenge.get("source") == "Proxy" and challenge["origin"].rstrip("/") == login["server"]
                and challenge.get("realm") == "ScrapeDesk guard" and key not in attempted):
            attempted.add(key)
            answer = {"response": "ProvideCredentials", "username": login["username"], "password": login["password"]}
        await session.send("Fetch.continueWithAuth", {"requestId": key, "authChallengeResponse": answer})

    session.on("Fetch.requestPaused", paused)
    session.on("Fetch.authRequired", authenticate)
    await session.send("Fetch.enable", {"handleAuthRequests": True,
                                        "patterns": [{"resourceType": "Document", "requestStage": "Request"}]})


async def check_session(page):
    """Check before interactions and again before extracting any content."""
    budget = guard.BUDGET
    budget.session_values.update(cookie["value"] for cookie in await page.context.cookies())
    if not budget.session_status and (re.search(r"/(login|sign[-_]?in|signin)(/|$)", urlsplit(page.url).path, re.I)
                                      or await page.locator('input[type="password"]:visible').count()):
        budget.session_status = "expired"
    if budget.session_status:
        raise guard.BlockedRequest("This browser session requires attention.")


async def attach(page, request=None) -> None:
    """Called by scrapy-playwright for every page it opens (meta "playwright_page_init_callback").

    Fails closed: if the watcher cannot start, the page is closed so nothing is loaded unwatched
    (scrapy-playwright itself would only log a warning and carry on).
    """
    budget = guard.BUDGET
    def refuse(message):
        if request is not None:
            request.meta["_scrapedesk_cap_error"] = message
        budget.note_oversize(message)

    try:
        await watch(page, refuse)
        if budget.session_cookies:
            if not getattr(page.context, "_profile_loaded", False):
                await page.context.add_cookies(budget.session_cookies)
                page.context._profile_loaded = True

            def session_response(response):
                if response.request.resource_type == "document" and response.status in (401, 403):
                    budget.session_status = "denied" if response.status == 403 else "expired"
            page.on("response", session_response)
        if request is not None and request.meta.get("workflow"):
            def restriction(response):
                if (response.request.resource_type in ("document", "xhr", "fetch")
                        and response.status in (401, 403, 429, 503)):
                    page._scrapedesk_restricted = True
            page.on("response", restriction)
        if request is not None and request.meta.get("detail_origin"):
            await restrict_documents(page, request.meta["detail_origin"])
        watch_new_windows(page.context, budget.note_oversize)
    except Exception as problem:
        refuse("The browser's download monitor could not be started, so the page was not loaded "
               f"({type(problem).__name__}).")
        await close_guarded(page)
        raise
