"""The Scrapy spider. It loads pages (plain HTTP or a real browser) and yields rows."""

import hashlib
import json
import logging
from dataclasses import dataclass
from functools import partial
from urllib.parse import urlsplit

import scrapy
from scrapy.exceptions import CannotResolveHostError, DownloadCancelledError, DownloadTimeoutError, IgnoreRequest
from scrapy.spidermiddlewares.httperror import HttpError
from scrapy_playwright.page import PageMethod

from app import config, db, netguard, processes, profiles, redact, tls, vault
from app.engine.browsercap import check_session
from app.engine import button_pages, details, guard, proxy, rendered, snapshot, workflow
from app.engine.extract import (NOT_FOUND, keep_property_card, extract_rows_with_links, find_next_url,
                                increment_page, is_xpath, looks_like_challenge)

# Shared by both page scripts below: wait for content to settle after it changes.
PAGE_HELPERS = rendered.ROOTS + """
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const hasComponents = () => [...document.querySelectorAll('*')].some(e => e.shadowRoot);
  const composed = """ + rendered.COMPOSE + """;
  const find = selector => { try {
    if (/[ >+~]/.test(selector) && hasComponents()) {
      return composed(""" + str(config.MAX_RESPONSE_BYTES) + """, selector);
    }
    for (const root of roots()) {
      const match = root.querySelector(selector);
      if (match) return match;
    }
  } catch (e) { return null; } };
  // A control inside a component is unavailable when the component holding it is (the host is outside its shadow tree).
  const unavailable = node => {
    for (; node; node = node.getRootNode().host) {
      if (node.closest(':disabled, [disabled], [inert], [aria-disabled="true" i], .disabled, .is-disabled')) return true;
    }
    return false;
  };
  const settle = async () => {
    let last = 0, stable = 0;
    const components = [...document.querySelectorAll('*')].some(e => e.localName.includes('-'));
    for (let i = 0; i < 40 && stable < (components ? 10 : 5); i++) {
      await sleep(250);
      const count = countNodes();
      stable = count === last ? stable + 1 : 0;
      last = count;
    }
  };
"""

# Runs inside the browser page: wait for content to settle, then scroll or click "load more".
PAGE_SCRIPT = """
async ({waitFor, scrolls, loadMore, clicks}) => {
""" + PAGE_HELPERS + """
  if (waitFor) for (let i = 0; i < 50 && !find(waitFor); i++) await sleep(200);
  await settle();
  for (let i = 0; i < scrolls; i++) {
    window.scrollTo(0, document.body.scrollHeight);
    await settle();
  }
  for (let i = 0; loadMore && i < clicks; i++) {
    const button = find(loadMore);
    if (!button || button.disabled || button.offsetParent === null || unavailable(button)) break;
    button.click();
    await settle();
  }
}
"""

# A lighter variant for detail pages reached by deep scraping: just wait, no
# scrolling or clicking - those options belong to the listing page, not to
# whatever a detail page happens to contain.
DETAIL_PAGE_SCRIPT = """
async ({waitFor}) => {
""" + PAGE_HELPERS + """
  if (waitFor) for (let i = 0; i < 50 && !find(waitFor); i++) await sleep(200);
  await settle();
}
"""


# Every browser page is watched for responses bigger than MAX_RESPONSE_MB (HTTPS included): app/engine/browsercap.py
WATCH_PAGE = "app.engine.browsercap.attach"


def browser_wait_target(selector: str) -> str:
    """document.querySelector only understands plain CSS."""
    return "" if not selector or is_xpath(selector) or "::" in selector else selector


@dataclass
class Outcome:
    """What happened during a crawl."""

    run_id: int = 0
    pages: int = 0
    rows: int = 0
    blocked: bool = False
    error: str = ""
    page: dict | None = None  # filled in "fetch one page" mode
    rate_limited: str = ""  # set when a site kept asking ScrapeDesk to slow down (see app/engine/ratelimit.py)
    blocked_message: str = ""  # a more specific reason for "blocked" (an API that refused the login)
    persist_pages: bool = False
    resume: dict | None = None
    waiting: str = ""
    collect_failures: bool = False
    # Set by the worker when the process is told to exit (SIGTERM, Ctrl+C) while it is crawling. Scrapy then shuts down
    # politely and returns as if the crawl had ended. What was scraped so far is real, but the run did not finish, so it
    # must not be recorded as a result.
    terminated: bool = False
    note: str = ""  # what a completed run tells the person (file imports: how many rows were read, skipped...)

    def verdict(self) -> tuple[str, str]:
        if self.blocked:
            return "blocked", self.blocked_message or (
                "The site refused the request or showed a CAPTCHA. ScrapeDesk doesn't get around these. "
                "Check whether the site offers an API or a data export."
            )
        if self.rows:
            return "completed", f"Stopped early: {self.error}" if self.error else self.note
        if self.error:
            return "failed", self.error
        if self.pages:
            return "failed", ("The page loaded but nothing matched your selectors. "
                              "Use Test to check the item selector, or try Browser mode.")
        return "failed", "No page was loaded. Open the log for details."


class BaseSpider(scrapy.Spider):
    """Shared by ListingSpider (HTML) and ApiSpider (JSON): status/error handling
    that doesn't depend on what the response actually contains."""

    # Let these error pages reach parse() so we can report them clearly.
    handle_httpstatus_list = [400, 401, 403, 404, 410, 429, 500, 502, 503]

    def __init__(self, source, outcome: Outcome, fetch_only: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.source = source  # a ScraperConfig, or a PageSource in fetch mode
        self.outcome = outcome
        self.fetch_only = fetch_only
        self.visited: set[str] = set()

    def record_failure(self, url, reason):
        if not self.outcome.collect_failures or not url:
            return
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return
        host = parts.netloc.rsplit("@", 1)[-1]
        path = "/" if self.source.profile_id else parts.path
        db.record_failure(self.outcome.run_id, redact.redact(f"{parts.scheme}://{host}{path}"), reason)

    def parse(self, response):
        """For sequential runs persist records before scheduling the next request."""
        if response.status >= 400:
            self.record_failure(response.url, f"HTTP {response.status}")
        if not self.outcome.persist_pages:
            yield from self.parse_page(response)
            return
        rows, following = [], None
        for value in self.parse_page(response):
            if isinstance(value, scrapy.Request):
                following = value
            else:
                rows.append(value)
        if self.outcome.blocked or (self.outcome.error and not rows):
            return
        state = {"run": self.outcome.run_id, "mode": self.source.mode, "pages": self.outcome.pages,
                 "rows": self.outcome.rows, "url": following.url if following else "",
                 "signature": getattr(self, "last_signature", getattr(self, "last_page_signature", None))}
        if following and self.source.mode == "api":
            state.update(headers=self.source.api_headers, params=self.source.api_params)
            state.update({key: following.meta[key] for key in ("page_number", "api_body", "api_variables")})
        try:
            token = vault.seal_private(json.dumps(state))
            committed = db.save_page(self.outcome.run_id, rows, self.outcome.pages, token)
        except Exception:
            self.outcome.error = "Could not save this page. Check disk space and the credential store."
            self.outcome.waiting = "interrupted"
            return
        if committed and following:
            yield following

    def report_status(self, status: int, html: str) -> None:
        if status == 407:
            self.outcome.error = proxy.PROXY_REJECTED
        elif status == 429 or (status == 503 and self.outcome.rate_limited):
            # a site asking for fewer requests is not a block: whatever was collected so far is kept
            self.outcome.error = self.outcome.rate_limited or (
                "The server answered HTTP 429 (too many requests). Lower the number of pages, raise the delay "
                "between requests, or try again later.")
        elif status in (401, 403) or (status == 503 and looks_like_challenge(html)):
            self.outcome.blocked = True
        elif status == 404:
            self.outcome.error = NOT_FOUND
        elif 300 <= status < 400:  # Scrapy only hands over a redirect it would not (or could not) follow
            self.outcome.error = ("The site redirected somewhere ScrapeDesk won't go (not an http(s) address, "
                                  f"or more than {config.MAX_REDIRECTS} redirects in a row), so the page wasn't loaded.")
        else:
            self.outcome.error = f"The site returned error {status}."

    def blocked_reason(self, failure) -> str:
        """Why the guard refused this request, if it did. A refused name only shows up as a
        failed lookup, so the reason was written down when it was refused."""
        request = getattr(failure, "request", None)
        return netguard.explain_block(guard.url_host(request.url)) if request is not None else ""

    def on_error(self, failure):
        self.record_failure(getattr(getattr(failure, "request", None), "url", None), type(failure.value).__name__)
        proxy_message = proxy.explain_failure(failure.value, bool(self.source.use_proxy and config.PROXY_URL))
        description = str(failure.value)
        if failure.check(workflow.WorkflowError):
            self.outcome.error = description
        elif failure.check(HttpError):
            response = failure.value.response
            self.report_status(response.status, getattr(response, "text", ""))
        elif failure.check(guard.BlockedRequest):
            self.outcome.error = failure.value.message
        elif failure.check(DownloadCancelledError) or "DOWNLOAD_MAXSIZE" in description:
            self.outcome.error = (f"The response is larger than the limit of {netguard.megabytes(config.MAX_RESPONSE_BYTES)} "
                                  "(MAX_RESPONSE_MB in the .env file), so the download was stopped.")
        elif failure.check(IgnoreRequest):
            if "max redirections" in description:
                self.outcome.error = (f"The site redirected more than {config.MAX_REDIRECTS} times in a row "
                                      "(MAX_REDIRECTS in the .env file), so the page wasn't loaded.")
            elif "robots.txt" in description:
                self.outcome.error = ("This site's robots.txt asks scrapers not to load this page. "
                                      "Look for an official API or a download, or pick another page.")
            else:
                self.outcome.error = f"The request was skipped: {description.splitlines()[0][:200]}"
        elif proxy_message:
            self.outcome.error = proxy_message
        elif tls.explain_failure(description):  # the website's HTTPS certificate was not accepted
            self.outcome.error = tls.explain_failure(description)
        elif self.blocked_reason(failure):
            self.outcome.error = self.blocked_reason(failure)
        elif guard.BUDGET.oversize and ("closed" in description.lower() or "net::ERR_" in description):
            self.outcome.error = guard.BUDGET.oversize  # the browser was stopped because one response was too big
        elif "net::ERR_" in description and guard.BUDGET.exceeded:  # the browser only says "failed"
            self.outcome.error = guard.BUDGET.message()
        elif "net::ERR_" in description and netguard.last_block():  # ...so ask what the browser guard refused
            self.outcome.error = netguard.last_block()
        elif failure.check(CannotResolveHostError):
            self.outcome.error = "Couldn't find that address. Check the spelling and your connection."
        elif failure.check(DownloadTimeoutError) or "Timeout" in type(failure.value).__name__:
            self.outcome.error = "The page took too long to respond."
        elif "Executable doesn't exist" in description:
            self.outcome.error = "The browser isn't installed. Run: python -m playwright install chromium"
        else:
            self.outcome.error = f"Couldn't load the page: {description.splitlines()[0][:200]}"
        self.logger.warning("Request failed: %s", failure.value)


class ListingSpider(BaseSpider):
    name = "listing"

    def __init__(self, source, outcome: Outcome, fetch_only: bool = False, wait_for: str = "", **kwargs):
        super().__init__(source, outcome, fetch_only, **kwargs)
        self.wait_for = wait_for or getattr(source, "item_selector", "")
        self.last_page_signature: str | None = None
        self.detail_origins = details.external_origins(getattr(source, "detail_origins", ""))
        self.detail_count = 0
        self.pending_rows = 0

    async def start(self):
        state = self.outcome.resume
        if state:
            self.last_page_signature = state["signature"]
            if state["url"]:
                yield self.build_request(state["url"])
        else:
            yield self.build_request(self.source.start_url)

    def build_request(self, url: str) -> scrapy.Request:
        meta = {}
        if getattr(self.source, "restrict_redirects_to_origin", False):
            meta["detail_origin"] = netguard.parse_url(url).origin
        if self.source.mode == "browser":
            load_more = getattr(self.source, "load_more_selector", "")
            clicks = max(getattr(self.source, "max_pages", 1) - 1, 0)
            meta["playwright"] = True
            meta["playwright_page_init_callback"] = WATCH_PAGE
            meta["playwright_page_goto_kwargs"] = {"wait_until": "domcontentloaded"}
            meta["playwright_page_methods"] = [PageMethod("evaluate", PAGE_SCRIPT, {
                "waitFor": browser_wait_target(self.wait_for),
                "scrolls": self.source.scroll_times,
                "loadMore": "" if self.fetch_only else load_more,
                "clicks": clicks,
            })]
            if self.source.workflow and not self.outcome.pages:
                origin = netguard.parse_url(url).origin
                meta.update(detail_origin=origin, workflow=True, dont_retry=True)
                meta["playwright_page_methods"].insert(0, PageMethod(
                    workflow.prepare, self.source.workflow, origin, getattr(self.source, "delay", 0.5)))
            if not self.fetch_only and self.source.next_button_selector:
                meta["detail_origin"] = netguard.parse_url(url).origin
                meta["playwright_page_methods"].append(
                    PageMethod(button_pages.collect, self.source, self.outcome.run_id))
            if self.source.profile_id:
                meta["detail_origin"] = netguard.parse_url(self.source.start_url).origin
                meta["playwright_page_methods"].insert(0, PageMethod(check_session))
                meta["playwright_page_methods"].append(PageMethod(check_session))
            self.add_picture(meta)
        return scrapy.Request(url, callback=self.parse, errback=self.on_error, meta=meta)

    def add_picture(self, meta: dict) -> None:
        """Keep a picture of the loaded page for the live run screen (app/engine/snapshot.py). Not for a test of the
        page, and never for a run that uses a saved sign-in session, whose pages show account data."""
        if not self.fetch_only and not self.source.profile_id and self.outcome.run_id:
            meta["playwright_page_methods"].append(PageMethod(snapshot.capture, self.outcome.run_id))

    def build_detail_request(self, url: str, listing_row: dict, listing_url: str, level=1) -> scrapy.Request:
        self.detail_count += 1
        self.visited.add(url)
        meta = {"listing_row": listing_row, "listing_url": listing_url, "detail_level": level,
                "detail_origin": netguard.parse_url(url).origin, "referrer_policy": "no-referrer"}
        if self.source.mode == "browser":
            detail_fields = getattr(self.source, "detail_fields", [])
            wait_for = self.source.detail_next_selector if level < self.source.detail_depth else (
                detail_fields[0].selector if detail_fields else "")
            meta["playwright"] = True
            meta["playwright_page_init_callback"] = WATCH_PAGE
            meta["playwright_page_goto_kwargs"] = {"wait_until": "domcontentloaded"}
            meta["playwright_page_methods"] = [PageMethod("evaluate", DETAIL_PAGE_SCRIPT, {
                "waitFor": browser_wait_target(wait_for),
            })]
            if self.source.profile_id:
                meta["playwright_page_methods"].append(PageMethod(check_session))
            self.add_picture(meta)
        # Our visited set guards repeats. Scrapy silently dropping a duplicate
        # would lose the row reserved for this callback.
        return scrapy.Request(url, callback=self.parse_detail, errback=self.on_detail_error, meta=meta,
                              dont_filter=True)

    def emit_row(self, row: dict, source_url: str) -> dict | None:
        """Stamp a finished record with where it came from and when, and count it
        against max_items. Returns None once the limit is reached."""
        if self.outcome.rows >= self.source.max_items:
            return None
        self.outcome.rows += 1
        record = {**row, "source_url": source_url, "scraped_at": db.now()}
        return profiles.scrub(record, guard.BUDGET.session_values) if self.source.profile_id else record

    def wants_detail_page(self, detail_url: str, listing_url: str) -> bool:
        if not detail_url or detail_url in self.visited or detail_url == listing_url:
            return False
        limit = getattr(self.source, "max_detail_pages", 0)
        try:
            netguard.check_url(detail_url)
        except netguard.BlockedDestination as problem:
            self.logger.warning("Skipped a detail link: %s", problem.message)
            return False
        return (not limit or self.detail_count < limit) and details.permitted(
            detail_url, self.source.start_url, self.detail_origins)

    def repeats_previous_page(self, pairs) -> bool:
        """True if this page's rows are identical to the page before it - a sign
        that pagination has looped (an out-of-range page clamped back to an
        earlier one, a broken "next" link, and so on). Guards against looping
        forever rather than stopping cleanly at the real last page."""
        rows = [row for row, _ in pairs]
        signature = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        repeats = signature == self.last_page_signature
        self.last_page_signature = signature
        return repeats

    def parse_page(self, response):
        self.visited.add(response.url)
        if (not self.fetch_only and self.source.mode == "browser" and hasattr(response, "text")
                and response.status == 200 and looks_like_challenge(response.text)):
            self.outcome.blocked = True
            self.outcome.waiting = "waiting_verification"
            self.record_failure(response.url, "Verification required")
            self.outcome.blocked_message = "Verification required. Complete it manually if permitted, or stop this job."
            return
        content_type = response.headers.get("Content-Type", b"").decode("latin-1", "replace")
        if not hasattr(response, "text"):
            if self.fetch_only:  # a binary response (PDF, ZIP, spreadsheet...) is still a valid probe result
                self.outcome.page = {"url": response.url, "status": response.status, "html": "",
                                      "content_type": content_type}
                return
            self.outcome.error = "That address did not return a web page."
            return
        if self.fetch_only:
            self.outcome.page = {"url": response.url, "status": response.status, "html": response.text,
                                  "content_type": content_type}
            return
        if response.status >= 400:
            self.report_status(response.status, response.text)
            return

        if self.source.mode == "browser" and self.source.next_button_selector:
            batches = next(pm.result for pm in response.meta["playwright_page_methods"]
                           if pm.method is button_pages.collect)
            self.outcome.pages = len(batches.pages)
            self.outcome.blocked = batches.blocked
            if batches.blocked:
                self.outcome.blocked_message = batches.error
            elif batches.error:
                self.outcome.error = batches.error
            for url, pairs in batches.pages:
                yield from self.process_pairs(pairs, url, allow_details=not batches.blocked)
            return

        link_selector = self.source.detail_link_selector if getattr(self.source, "detail_depth", 0) else ""
        pairs = extract_rows_with_links(response.text, response.url, self.source.item_selector,
                                         self.source.fields, link_selector)
        self.outcome.pages += 1
        if not self.outcome.persist_pages:
            db.set_pages(self.outcome.run_id, self.outcome.pages)
        if not pairs:
            if looks_like_challenge(response.text) and not self.outcome.rows:
                self.outcome.blocked = True
            return
        repeated_page = self.repeats_previous_page(pairs)

        yield from self.process_pairs(pairs, response.url)

        if self.source.mode == "browser" and self.source.load_more_selector:
            return  # all the "pages" were loaded into this one by clicking
        if repeated_page:
            self.logger.info("The next page looks identical to this one - stopping pagination.")
            return
        if self.outcome.pages < self.source.max_pages and self.outcome.rows + self.pending_rows < self.source.max_items:
            if self.source.html_page_param:
                try:
                    next_url = increment_page(response.url, self.source.html_page_param, self.source.html_page_step)
                except ValueError as error:
                    self.outcome.error = str(error)
                    return
            else:
                next_url = find_next_url(response.text, response.url, self.source.next_selector)
            same_site = next_url and urlsplit(next_url).hostname == urlsplit(response.url).hostname
            if same_site and next_url not in self.visited:
                yield self.build_request(next_url)

    def process_pairs(self, pairs, url, allow_details=True):
        for row, detail_url in pairs:
            if not keep_property_card(row, getattr(self.source, "property_cards", "")):
                continue
            if self.outcome.rows + self.pending_rows >= self.source.max_items:
                return
            detail_url = details.clean_link(detail_url)
            if allow_details and self.wants_detail_page(detail_url, url):
                self.pending_rows += 1
                yield self.build_detail_request(detail_url, row, url)
                continue
            finished = self.emit_row(row, url)
            if finished:
                yield finished

    def parse_detail(self, response):
        self.pending_rows = max(0, self.pending_rows - 1)
        self.visited.add(response.url)
        listing_row, listing_url = response.meta["listing_row"], response.meta["listing_url"]
        if (not hasattr(response, "text") or response.status >= 400 or looks_like_challenge(response.text)
                or not details.permitted(response.url, self.source.start_url, self.detail_origins)):
            # The detail page didn't load, but the listing already had something -
            self.record_failure(response.url, f"HTTP {response.status}" if response.status >= 400 else "Detail unavailable")
            # keep that rather than losing the record entirely.
            finished = self.emit_row(listing_row, listing_url)
            if finished:
                yield finished
            return
        level = response.meta.get("detail_level", 1)
        merged, link = details.merge(response.text, response.url, listing_row, self.source, level)
        if self.wants_detail_page(link, response.url):
            self.pending_rows += 1
            yield self.build_detail_request(link, merged, response.url, level + 1)
            return
        finished = self.emit_row(merged, response.url)
        if finished:
            yield finished

    def on_detail_error(self, failure):
        """A single detail page failing (dead link, one-off block) shouldn't end the
        whole run - fall back to the listing's own data for that one record."""
        self.pending_rows = max(0, self.pending_rows - 1)
        self.logger.warning("Detail page failed (%s). Keeping collected fields.", type(failure.value).__name__)
        self.record_failure(getattr(failure.request, "url", None), type(failure.value).__name__)
        listing_row, listing_url = failure.request.meta["listing_row"], failure.request.meta["listing_url"]
        finished = self.emit_row(listing_row, listing_url)
        if finished:
            yield finished

class ProxyMiddleware:
    """Sends plain HTTP requests (robots.txt included) through the configured proxy.

    Browser requests get the proxy from the browser's launch options instead.
    """

    def process_request(self, request):
        local = urlsplit(request.url).hostname in ("127.0.0.1", "localhost", "::1")
        if not local and not request.meta.get("playwright"):
            request.meta["proxy"] = config.PROXY_URL


class StorePipeline:
    """Saves each row as soon as it is scraped, so the dashboard shows live progress."""

    def __init__(self, crawler):
        self.crawler = crawler

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def process_item(self, item):
        db.add_item(self.crawler.spider.outcome.run_id, item)
        return item


def skip_heavy_files(request, blocked=("image", "media", "font")) -> bool:
    """Skip configured resource types. Addresses the guard would refuse are dropped here first
    (the browser guard proxy checks again and also covers what this cannot see, such as redirects)."""
    if request.resource_type in blocked:
        return True
    if request.url.split(":", 1)[0].lower() in ("data", "blob", "about"):  # never leave the page
        return False
    try:
        netguard.check_url(request.url)
    except netguard.BlockedDestination as problem:
        netguard.note_block(problem.host or "browser", problem.message)
        logging.getLogger(__name__).warning("Refused a browser request: %s", problem.message)
        return True
    return False


def crawl_settings(source, fetch_only: bool, browser_guard=None) -> dict:
    """Scrapy settings for one crawl. Browser mode must be given the running browser guard."""
    delay = getattr(source, "delay", 0.5)
    settings = {
        "USER_AGENT": config.USER_AGENT,
        "ROBOTSTXT_OBEY": source.obey_robots,
        "DOWNLOAD_DELAY": delay,
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": max(delay, 0.25),
        "CONCURRENT_REQUESTS_PER_DOMAIN": 2,
        "RETRY_TIMES": 2,
        "TELNETCONSOLE_ENABLED": False,
        "LOG_LEVEL": "INFO",
        "EXTENSIONS": {} if fetch_only else {"app.engine.meter.RunMeter": 500},
        "ITEM_PIPELINES": {} if fetch_only else {"app.engine.spider.StorePipeline": 100},
    }
    # The network guard: address checks, redirect limit, size limits, request timeout.
    settings.update(guard.settings())
    if source.use_proxy and config.PROXY_URL:  # must run before Scrapy's own HttpProxyMiddleware (750)
        settings["DOWNLOADER_MIDDLEWARES"]["app.engine.spider.ProxyMiddleware"] = 740
    if source.mode == "browser":
        if browser_guard is None:  # never run Chromium without its guard
            raise RuntimeError("Browser mode must run behind the browser guard.")
        handler = "app.engine.browser_handler.GuardedHandler"
        browser = source.browser
        blocked = tuple(kind for kind, skip in (("image", browser.block_images), ("media", browser.block_media),
                                                ("font", browser.block_fonts)) if skip)
        timeout = min(browser.timeout_seconds or config.REQUEST_TIMEOUT, config.REQUEST_TIMEOUT)
        settings["DOWNLOAD_HANDLERS"].update({"http": handler, "https": handler})
        settings.update({
            "PLAYWRIGHT_CONTEXTS": {"default": {"service_workers": "block"}} if source.profile_id else {},
            "LOG_ENABLED": not source.profile_id,
            # Chromium's only way out is the guard proxy; it adds the proxy-service login itself,
            # so the browser never sees that password.
            "PLAYWRIGHT_LAUNCH_OPTIONS": {
                "headless": not browser.visible,
                "proxy": browser_guard.browser_settings,
                # no keys, passwords or proxy settings from this program's environment - but the worker's
                # cleanup token, so a browser that outlives its worker can be found and stopped
                "env": processes.browser_environment(),
                # keeps WebRTC from sending UDP straight to the internet, around the proxy
                "args": ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
            },
            "CONCURRENT_REQUESTS_PER_DOMAIN": browser.concurrency,
            "PLAYWRIGHT_MAX_PAGES_PER_CONTEXT": browser.concurrency,
            "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT": timeout * 1000,
            "PLAYWRIGHT_ABORT_REQUEST": partial(skip_heavy_files, blocked=blocked),
        })
    return settings
