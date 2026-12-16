"""The Scrapy spider for API/JSON-mode scrapers: a REST endpoint or a page's
JSON-LD block, read with JMESPath instead of CSS/XPath selectors.
"""

import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import jmespath
import scrapy
from jmespath.exceptions import JMESPathError

from app import db, netguard, redact
from app.engine.api_extract import extract_rows, find_json_ld
from app.engine.extract import looks_like_challenge
from app.engine.spider import BaseSpider

# A hard ceiling on top of the configured page limit, so a misbehaving cursor
# (one that never runs out) cannot turn into an unbounded crawl.
MAX_API_PAGES_SAFETY = 500


def set_query_param(url: str, name: str, value: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query[name] = value
    return urlunsplit(parts._replace(query=urlencode(query)))


class ApiSpider(BaseSpider):
    name = "api"

    async def start(self):
        url = self.source.start_url
        if self.source.api_params:
            parts = urlsplit(url)
            query = dict(parse_qsl(parts.query))
            query.update(self.source.api_params)
            url = urlunsplit(parts._replace(query=urlencode(query)))
        yield self._request(url, page_number=1)

    def headers_for(self, url: str) -> dict:
        """The user's own headers (an API key, usually) go only to the site they were set up for.
        A "next page" address that the API's reply points at another site gets none of them."""
        try:
            same = netguard.same_site(netguard.parse_url(self.source.start_url), netguard.parse_url(url))
        except netguard.BlockedDestination:
            same = False
        return dict(self.source.api_headers) if same else {}

    def recorded_url(self, url: str) -> str:
        """The address saved with each row: the configured parameters (an API key, usually) are left out,
        and so is anything else in it that looks like a key."""
        return redact.redact(redact.strip_query_parameters(url, self.source.api_params))

    def _request(self, url: str, page_number: int) -> scrapy.Request:
        return scrapy.Request(url, headers=self.headers_for(url), callback=self.parse,
                              errback=self.on_error, meta={"page_number": page_number})

    def parse(self, response):
        self.visited.add(response.url)
        content_type = response.headers.get("Content-Type", b"").decode("latin-1", "replace")
        text = response.text if hasattr(response, "text") else ""
        if self.fetch_only:
            self.outcome.page = {"url": response.url, "status": response.status, "html": text,
                                  "content_type": content_type}
            return
        if response.status >= 400:
            self.report_status(response.status, text)
            return

        if self.source.api_source == "json_ld":
            data = find_json_ld(text)
        else:
            try:
                data = json.loads(text)
            except ValueError:
                self.outcome.error = ("The response wasn't valid JSON. Check the address, or try Fast/Browser "
                                      "mode instead.")
                return

        rows = extract_rows(data, self.source.api_item_path, self.source.api_fields)
        self.outcome.pages += 1
        db.set_pages(self.outcome.run_id, self.outcome.pages)
        if not rows:
            if looks_like_challenge(text) and not self.outcome.rows:
                self.outcome.blocked = True
            return

        for row in rows:
            if self.outcome.rows >= self.source.max_items:
                return
            self.outcome.rows += 1
            yield {**row, "source_url": self.recorded_url(response.url), "scraped_at": db.now()}

        page_number = response.meta["page_number"]
        at_a_limit = (self.source.api_pagination == "none" or self.outcome.pages >= self.source.max_pages
                     or page_number >= MAX_API_PAGES_SAFETY)
        if at_a_limit:
            return
        next_url = self._next_url(response.url, data, page_number)
        if next_url and next_url not in self.visited:
            yield self._request(next_url, page_number + 1)

    def _next_url(self, url: str, data, page_number: int) -> str:
        if self.source.api_pagination == "page_param":
            return set_query_param(url, self.source.api_page_param, str(page_number + 1))
        if self.source.api_pagination == "offset_param":
            return set_query_param(url, self.source.api_page_param, str(page_number * self.source.api_page_size))
        if self.source.api_pagination == "cursor_path":
            try:
                cursor = jmespath.search(self.source.api_cursor_path, data)
            except JMESPathError:
                return ""
            if not cursor:
                return ""
            cursor = str(cursor)
            if cursor.startswith(("http://", "https://")):
                return cursor
            return set_query_param(url, self.source.api_page_param, cursor)
        return ""
