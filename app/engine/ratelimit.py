"""What to do when a website says "too many requests": wait, slow down, try again - a few times, then stop.

A site that answers HTTP 429 (or 503 with a Retry-After header) is asking for fewer requests. ScrapeDesk
does what was asked:

* it waits as long as the site says (the Retry-After header, in seconds or as a date), or, when the site
  does not say, for a bounded exponential back-off (5, 10, 20 ... seconds);
* it never waits longer than RATE_LIMIT_MAX_WAIT_SECONDS: a site that asks for an hour is not waited for,
  the run stops and says so;
* it asks for less from then on: the delay between requests to that site doubles and only one request at a
  time is made;
* it tries a request again at most RATE_LIMIT_RETRIES times. Then the run stops with a plain explanation.

It does not rotate addresses, change its identity or do anything else to get around the limit.
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from app import config

log = logging.getLogger(__name__)

BACKOFF_START_SECONDS = 5
MAX_DELAY_SECONDS = 60


def parse_retry_after(value, now: datetime | None = None) -> float | None:
    """Seconds to wait from a Retry-After header (a number of seconds or an HTTP date), or None if there is none."""
    if value is None:
        return None
    if isinstance(value, bytes):
        value = value.decode("latin-1", "replace")
    text = str(value).strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        return float(text)
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return max((moment - (now or datetime.now(UTC))).total_seconds(), 0.0)


def backoff_seconds(attempt: int) -> float:
    """5, 10, 20, 40 ... seconds, never more than the longest wait allowed."""
    return min(BACKOFF_START_SECONDS * 2 ** (attempt - 1), config.RATE_LIMIT_MAX_WAIT_SECONDS)


def describe_wait(seconds: float) -> str:
    if not math.isfinite(seconds) or seconds > 365 * 86400:
        return "more than a year"
    seconds = round(seconds)
    if seconds < 90:
        return f"{seconds} second{'' if seconds == 1 else 's'}"
    if seconds < 3600:
        return f"{round(seconds / 60)} minutes"
    hours = f"{seconds / 3600:.1f}".removesuffix(".0")
    return f"{hours} hour" if hours == "1" else f"{hours} hours"


def give_up_message(status: int, attempts: int, asked_for: float | None) -> str:
    if asked_for is not None and asked_for > config.RATE_LIMIT_MAX_WAIT_SECONDS:
        return (f"The server asked ScrapeDesk to wait {describe_wait(asked_for)} before the next request "
                f"(HTTP {status}, Retry-After), which is longer than the {describe_wait(config.RATE_LIMIT_MAX_WAIT_SECONDS)} "
                "ScrapeDesk will wait (RATE_LIMIT_MAX_WAIT_SECONDS in the .env file). The run stopped; try again later, "
                "use fewer pages, or ask the site for an official API or data export.")
    return (f"The server kept asking ScrapeDesk to slow down (HTTP {status}, too many requests) even after "
            f"{attempts} {'wait' if attempts == 1 else 'waits'}, so the run stopped. Try again later, lower the "
            "number of pages, or raise the delay between requests.")


class RateLimitMiddleware:
    """Sits above Scrapy's own retry middleware (priority 560 > 550) so a 429 is handled here first."""

    def __init__(self, crawler):
        self.crawler = crawler
        self.sleep = asyncio.sleep  # replaced in tests

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def slow_down(self, request) -> None:
        """Ask for less from this site from now on: double the delay, one request at a time."""
        try:
            downloader = self.crawler.engine.downloader
            key = downloader.get_slot_key(request)
            slot = downloader.slots.get(key)
            if slot is not None:
                # Never shorten a delay already imposed by the site or the user.
                slot.delay = max(slot.delay, min(max(slot.delay, 0.5) * 2, MAX_DELAY_SECONDS))
                slot.concurrency = 1
        except (AttributeError, KeyError, TypeError) as problem:  # internals of Scrapy: never worth failing a run for
            log.debug("Could not slow down the downloader slot: %s", problem)

    def remember(self, text: str) -> None:
        spider = getattr(self.crawler, "spider", None)
        outcome = getattr(spider, "outcome", None)
        if outcome is not None:
            outcome.rate_limited = text

    async def process_response(self, request, response):
        status = response.status
        if status not in (429, 503):
            return response
        asked_for = parse_retry_after(response.headers.get("Retry-After"))
        if status == 503 and asked_for is None:
            return response  # an ordinary 503: Scrapy's retry middleware deals with it
        attempt = request.meta.get("rate_limit_attempt", 0) + 1
        too_long = asked_for is not None and asked_for > config.RATE_LIMIT_MAX_WAIT_SECONDS
        if attempt > config.RATE_LIMIT_RETRIES or too_long:
            self.remember(give_up_message(status, attempt - 1, asked_for))
            request.meta["dont_retry"] = True  # Scrapy's own retry must not try again at once
            return response
        wait = asked_for if asked_for is not None else backoff_seconds(attempt)
        log.warning("The server answered HTTP %s (slow down). Waiting %s, then trying again (%s of %s).",
                    status, describe_wait(wait), attempt, config.RATE_LIMIT_RETRIES)
        self.slow_down(request)
        await self.sleep(wait)
        return request.replace(dont_filter=True, meta={**request.meta, "rate_limit_attempt": attempt})
