"""What happens when a website says "too many requests": wait as asked, slow down, give up politely.

app/engine/ratelimit.py, tested directly with stand-ins for Scrapy's objects (no network, no real waiting);
the same behaviour against a real server is in test_api_e2e.py."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from scrapy import Request
from scrapy.http import Response

from app import config
from app.engine import ratelimit
from app.engine.spider import Outcome


def make(monkeypatch, retries=3, longest=120):
    monkeypatch.setattr(config, "RATE_LIMIT_RETRIES", retries)
    monkeypatch.setattr(config, "RATE_LIMIT_MAX_WAIT_SECONDS", longest)
    slot = SimpleNamespace(delay=0.5, concurrency=8)
    downloader = SimpleNamespace(slots={"site": slot}, get_slot_key=lambda request: "site")
    spider = SimpleNamespace(outcome=Outcome())
    crawler = SimpleNamespace(engine=SimpleNamespace(downloader=downloader), spider=spider)
    middleware = ratelimit.RateLimitMiddleware(crawler)
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    middleware.sleep = sleep
    return middleware, slot, spider, waits


def respond(middleware, status, headers=None, meta=None):
    request = Request("https://api.example.com/items", meta=meta or {})
    response = Response("https://api.example.com/items", status=status, headers=headers or {}, request=request)
    return request, asyncio.run(middleware.process_response(request, response))


# ---------------------------------------------------------------- reading Retry-After

@pytest.mark.parametrize("value, expected", [("7", 7), (b"30", 30), (" 12 ", 12), ("0", 0), ("", None), (None, None),
                                             ("soon", None), ("-5", None)])
def test_retry_after_in_seconds(value, expected):
    assert ratelimit.parse_retry_after(value) == expected


def test_extreme_retry_after_stops_without_retry(monkeypatch):
    middleware, _, spider, waits = make(monkeypatch)
    request, response = respond(middleware, 429, {"Retry-After": b"9" * 500})
    assert response.status == 429 and request.meta["dont_retry"]
    assert not waits and "more than a year" in spider.outcome.rate_limited


def test_malformed_delay_preserves_longer_slot_delay(monkeypatch):
    middleware, slot, _, waits = make(monkeypatch)
    slot.delay = 90
    respond(middleware, 429, {"Retry-After": bytes([178])})
    assert waits == [5] and slot.delay == 90


def test_retry_after_as_a_date():
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    later = (now + timedelta(seconds=90)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    earlier = (now - timedelta(seconds=90)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    assert ratelimit.parse_retry_after(later, now) == 90
    assert ratelimit.parse_retry_after(earlier, now) == 0


def test_the_wait_without_a_header_grows_but_has_a_ceiling(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_MAX_WAIT_SECONDS", 120)
    assert [ratelimit.backoff_seconds(n) for n in (1, 2, 3, 4, 5, 6)] == [5, 10, 20, 40, 80, 120]


# ---------------------------------------------------------------- waiting and trying again

def test_a_429_with_retry_after_waits_that_long_and_asks_again(monkeypatch):
    middleware, slot, _, waits = make(monkeypatch)
    request, result = respond(middleware, 429, {"Retry-After": "7"})
    assert waits == [7]
    assert isinstance(result, Request) and result.url == request.url and result.dont_filter
    assert result.meta["rate_limit_attempt"] == 1


def test_a_429_without_a_header_backs_off_a_little_more_each_time(monkeypatch):
    middleware, _, _, waits = make(monkeypatch)
    meta = {}
    for attempt in range(3):
        _, result = respond(middleware, 429, meta=meta)
        meta = result.meta
    assert waits == [5, 10, 20]


def test_the_site_is_asked_for_less_from_then_on(monkeypatch):
    middleware, slot, _, _ = make(monkeypatch)
    respond(middleware, 429, {"Retry-After": "1"})
    assert slot.delay == 1.0 and slot.concurrency == 1
    respond(middleware, 429, {"Retry-After": "1"})
    assert slot.delay == 2.0
    for _ in range(20):
        respond(middleware, 429, {"Retry-After": "1"})
    assert slot.delay == ratelimit.MAX_DELAY_SECONDS


def test_after_the_allowed_number_of_tries_the_response_is_passed_on_with_a_clear_reason(monkeypatch):
    middleware, _, spider, waits = make(monkeypatch, retries=2)
    request, result = respond(middleware, 429, {"Retry-After": "1"}, meta={"rate_limit_attempt": 2})
    assert isinstance(result, Response) and result.status == 429 and waits == []
    assert "kept asking ScrapeDesk to slow down" in spider.outcome.rate_limited and "2 waits" in spider.outcome.rate_limited
    assert request.meta["dont_retry"] is True


def test_no_retries_allowed_means_no_waiting_at_all(monkeypatch):
    middleware, _, spider, waits = make(monkeypatch, retries=0)
    _, result = respond(middleware, 429, {"Retry-After": "1"})
    assert isinstance(result, Response) and waits == [] and "0 waits" in spider.outcome.rate_limited


def test_a_site_that_asks_for_more_than_the_longest_wait_is_not_waited_for(monkeypatch):
    middleware, _, spider, waits = make(monkeypatch, longest=120)
    _, result = respond(middleware, 429, {"Retry-After": "3600"})
    assert isinstance(result, Response) and waits == []
    assert "1 hour" in spider.outcome.rate_limited and "RATE_LIMIT_MAX_WAIT_SECONDS" in spider.outcome.rate_limited


def test_a_503_with_retry_after_is_handled_here_and_a_plain_503_is_left_to_the_normal_retry(monkeypatch):
    middleware, _, _, waits = make(monkeypatch)
    _, result = respond(middleware, 503, {"Retry-After": "3"})
    assert isinstance(result, Request) and waits == [3]
    _, plain = respond(middleware, 503)
    assert isinstance(plain, Response) and waits == [3]


@pytest.mark.parametrize("status", [200, 301, 401, 403, 404, 500])
def test_other_answers_are_not_touched(monkeypatch, status):
    middleware, slot, spider, waits = make(monkeypatch)
    _, result = respond(middleware, status, {"Retry-After": "5"})
    assert isinstance(result, Response) and waits == [] and slot.delay == 0.5 and not spider.outcome.rate_limited


def test_the_wait_is_described_in_plain_words():
    assert [ratelimit.describe_wait(n) for n in (1, 5, 89, 120, 3600, 7200)] == [
        "1 second", "5 seconds", "89 seconds", "2 minutes", "1 hour", "2 hours"]


def test_429_is_not_left_to_scrapys_own_retry_and_the_middleware_runs_before_it():
    from app.engine import guard

    settings = guard.settings()
    assert 429 not in settings["RETRY_HTTP_CODES"]
    assert settings["DOWNLOADER_MIDDLEWARES"]["app.engine.ratelimit.RateLimitMiddleware"] > 550  # sees responses first
