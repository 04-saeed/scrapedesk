"""The Scrapy spider for API/JSON-mode scrapers: a REST or GraphQL endpoint, a page's JSON-LD block or the JSON
inside a page's <script> tag, read with JMESPath instead of CSS/XPath selectors.

What it can send: GET, or an authorized POST with a JSON, form or (read-only) GraphQL body - see
apirequest.py for the rules. What it can follow: a page-number, an offset, a cursor (in the address or in the
body) or the `Link: <...>; rel="next"` header - until the page and item limits, an empty or repeated page, or
the end of the results.
"""

import hashlib
import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import jmespath
import scrapy
from jmespath.exceptions import JMESPathError

from app import db, netguard, redact
from app.engine import api_extract, apirequest
from app.engine.api_extract import extract_rows
from app.engine.extract import looks_like_challenge
from app.engine.spider import BaseSpider

# A hard ceiling on top of the configured page limit, so a misbehaving cursor
# (one that never runs out) cannot turn into an unbounded crawl.
MAX_API_PAGES_SAFETY = 500

# The response headers worth showing next to a test (they explain limits, paging and login problems).
# Nothing here can carry a secret that was not sent by the server itself, and the text is redacted anyway.
SHOWN_HEADERS = ("content-type", "content-length", "content-encoding", "retry-after", "link", "www-authenticate",
                 "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset", "ratelimit-limit",
                 "ratelimit-remaining", "ratelimit-reset", "x-total-count", "date")


def set_query_param(url: str, name: str, value: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query[name] = value
    return urlunsplit(parts._replace(query=urlencode(query)))


class ApiSpider(BaseSpider):
    name = "api"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.seen_requests: set[str] = set()
        self.last_signature: str | None = None
        self.last_headers = None

    # ------------------------------------------------------------ building requests

    async def start(self):
        try:  # the same rules as when the request was typed in: a saved setting can have been changed by hand
            apirequest.check_request(self.source.api_method, self.source.api_body_type, self.source.api_body,
                                     self.source.api_variables, self.source.api_operation,
                                     self.source.api_post_authorized)
        except apirequest.RequestProblem as problem:
            self.outcome.error = f"The request was not sent. {problem}"
            return
        if self.outcome.resume:
            state = self.outcome.resume
            self.last_signature = state["signature"]
            if state["url"]:
                yield self._request(state["url"], state["page_number"], state["api_body"], state["api_variables"])
            return
        yield self._request(self.with_params(self.source.start_url, override=True), 1,
                            self.source.api_body, self.source.api_variables)

    def same_site(self, url: str) -> bool:
        try:
            return netguard.same_site(netguard.parse_url(self.source.start_url), netguard.parse_url(url))
        except netguard.BlockedDestination:
            return False

    def with_params(self, url: str, override: bool = False) -> str:
        """The address with the person's own query parameters (an API key, usually) added - only for the site
        they were set up for. The first request lets them replace what the address says; an address the API
        sent (the next page) keeps what it already has."""
        if not self.source.api_params or not self.same_site(url):
            return url
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        for name, value in self.source.api_params.items():
            if override:
                query[name] = value
            else:
                query.setdefault(name, value)
        return urlunsplit(parts._replace(query=urlencode(query)))

    def headers_for(self, url: str) -> dict:
        """The user's own headers (an API key, usually) go only to the site they were set up for.
        A "next page" address that the API's reply points at another site gets none of them."""
        return dict(self.source.api_headers) if self.same_site(url) else {}

    def recorded_url(self, url: str) -> str:
        """The address saved with each row: the configured parameters (an API key, usually) are left out,
        and so is anything else in it that looks like a key."""
        return redact.redact(redact.strip_query_parameters(url, self.source.api_params))

    def _request(self, url: str, page_number: int, body: str = "", variables: str = "") -> scrapy.Request:
        headers = self.headers_for(url)
        names = {name.lower() for name in headers}
        payload = b""
        if self.source.api_method == "POST":
            built, content_type = apirequest.build_body(self.source.api_body_type, body, variables, self.source.api_operation)
            payload = built or b""
            if built is not None and "content-type" not in names:
                headers["Content-Type"] = content_type
        if "accept" not in names:
            headers["Accept"] = "application/json, text/plain;q=0.9, */*;q=0.5"
        key = f"{self.source.api_method} {url} {hashlib.sha256(payload).hexdigest()}"
        self.seen_requests.add(key)
        return scrapy.Request(url, method=self.source.api_method, body=payload, headers=headers, callback=self.parse,
                              errback=self.on_error,
                              meta={"api_attempt": True, "page_number": page_number,
                                    "api_body": body, "api_variables": variables})

    # ------------------------------------------------------------ reading responses

    def report_status(self, status: int, html: str) -> None:
        if status in (401, 403):  # the run is "blocked", but the reason for an API is its login: say what to check
            challenge = (self.last_headers.get("WWW-Authenticate", b"") if self.last_headers is not None else b"")
            self.outcome.blocked = True
            self.outcome.blocked_message = apirequest.credentials_message(
                status, self.source.api_auth_type, challenge.decode("latin-1", "replace") if challenge else "")
            return
        super().report_status(status, html)

    def shown_headers(self, response) -> dict:
        found = {}
        for name in SHOWN_HEADERS:
            values = [value.decode("latin-1", "replace") for value in response.headers.getlist(name)]
            if values:
                found[name] = redact.redact(", ".join(values))[:300]
        return found

    def read_data(self, text: str):
        """The JSON to read fields from, or None (with the reason in outcome.error)."""
        try:
            return api_extract.load_data(text, self.source.api_source, self.source.api_embedded_selector)
        except api_extract.NoJson as problem:
            self.outcome.error = str(problem)
            return None

    def parse_page(self, response):
        self.visited.add(response.url)
        self.last_headers = response.headers
        content_type = response.headers.get("Content-Type", b"").decode("latin-1", "replace")
        text = response.text if hasattr(response, "text") else ""
        elapsed_ms = int(float(response.meta.get("download_latency", 0)) * 1000)
        self.logger.info("%s %s -> HTTP %s in %d ms, %s", self.source.api_method, self.recorded_url(response.url),
                         response.status, elapsed_ms, apirequest.human_size(len(response.body)))
        if self.fetch_only:
            self.outcome.page = {"url": self.recorded_url(response.url), "status": response.status, "html": text,
                                  "content_type": content_type, "elapsed_ms": elapsed_ms, "size": len(response.body),
                                  "headers": self.shown_headers(response)}
            return
        if response.status >= 400:
            self.report_status(response.status, text)
            return

        data = self.read_data(text)
        if data is None:
            return
        rows = extract_rows(data, self.source.api_item_path, self.source.api_fields)
        self.outcome.pages += 1
        if not self.outcome.persist_pages:
            db.set_pages(self.outcome.run_id, self.outcome.pages)
        if not rows:
            if looks_like_challenge(text) and not self.outcome.rows:
                self.outcome.blocked = True
            return
        signature = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        repeated = signature == self.last_signature
        self.last_signature = signature
        if repeated:
            self.logger.info("The next page is identical to this one - stopping.")
            return

        for row in rows:
            if self.outcome.rows >= self.source.max_items:
                return
            self.outcome.rows += 1
            yield {**redact.hide_known(row), "source_url": self.recorded_url(response.url), "scraped_at": db.now()}

        page_number = response.meta["page_number"]
        at_a_limit = (self.source.api_pagination == "none" or self.outcome.pages >= self.source.max_pages
                      or page_number >= MAX_API_PAGES_SAFETY or self.outcome.rows >= self.source.max_items)
        if at_a_limit:
            return
        following = self.next_request(response, data, page_number)
        if following is not None:
            url, body, variables = following
            request = self._request(url, page_number + 1, body, variables)
            yield request

    # ------------------------------------------------------------ the next page

    def says_there_is_more(self, data) -> bool:
        """The answer of the "is there a next page" path: false, 0, null, "false" and empty all mean no."""
        try:
            more = jmespath.search(self.source.api_continue_path, data)
        except JMESPathError:
            return False
        if isinstance(more, str):
            return more.strip().lower() not in ("", "false", "0", "no", "null", "none")
        return bool(more)

    def next_request(self, response, data, page_number: int) -> tuple[str, str, str] | None:
        """(address, body, GraphQL variables) of the next page, or None at the end of the results.
        Never a request that was already made."""
        if self.source.api_continue_path and not self.says_there_is_more(data):
            return None
        body, variables = response.meta["api_body"], response.meta["api_variables"]
        url = response.url
        mode, name, in_body = self.source.api_pagination, self.source.api_page_param, self.source.api_page_in == "body"
        if mode == "link_header":
            links = apirequest.parse_link_header([value.decode("latin-1", "replace")
                                                  for value in response.headers.getlist("Link")])
            url = links.get("next", "")
            if not url:
                return None
            url = self.with_params(response.urljoin(url))
        elif mode in ("page_param", "offset_param", "cursor_path"):
            if mode == "page_param":
                value = page_number + 1
            elif mode == "offset_param":
                value = page_number * self.source.api_page_size
            else:
                try:
                    value = jmespath.search(self.source.api_cursor_path, data)
                except JMESPathError:
                    return None
                if value in (None, "", [], {}):
                    return None
                if isinstance(value, str) and value.startswith(("http://", "https://")) and not in_body:
                    url, value = self.with_params(value), None
            if value is not None:
                if in_body:
                    try:
                        body, variables = apirequest.body_with(self.source.api_body_type, body, variables,
                                                               self.source.api_operation, name, value)
                    except (apirequest.RequestProblem, ValueError):
                        return None
                else:
                    url = set_query_param(url, name, str(value))
        else:
            return None
        payload = apirequest.build_body(self.source.api_body_type, body, variables, self.source.api_operation)[0] or b""
        key = f"{self.source.api_method} {url} {hashlib.sha256(payload).hexdigest()}"
        return None if key in self.seen_requests else (url, body, variables)
