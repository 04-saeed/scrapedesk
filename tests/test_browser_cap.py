"""Chromium: one response bigger than MAX_RESPONSE_MB stops the page - for HTTPS as well as HTTP.

Real Chromium, real servers on this computer. The engine itself refuses a certificate it does not trust,
so the HTTPS tests open their own browser page that accepts the test certificate and then use the very same
`browsercap.attach` that the engine uses: what is tested is the size watcher, not the certificate check
(that is tests/test_tls.py).
"""

import asyncio
import time

import pytest
from certs import self_signed
from netsupport import Site, probe, reply, streaming
from playwright.async_api import async_playwright

from app import config
from app.engine import browsercap, guard

LIMIT_MB = 2


@pytest.fixture(autouse=True)
def small_limit(monkeypatch):
    monkeypatch.setattr(config, "MAX_RESPONSE_MB", LIMIT_MB)
    monkeypatch.setattr(config, "MAX_RESPONSE_BYTES", LIMIT_MB * 1024 * 1024)
    guard.new_budget()


def run_page(site: Site, path: str, *, wait: float = 3.0) -> dict:
    """Open one page of `site` in Chromium with the size watcher attached and report what happened."""

    async def main() -> dict:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(ignore_https_errors=True)  # the test certificate is self-signed
            page = await context.new_page()
            await browsercap.attach(page)
            started = time.monotonic()
            outcome = "loaded"
            try:
                await page.goto(site.url + path, wait_until="commit", timeout=20000)
                await asyncio.sleep(wait)
            except Exception as problem:
                outcome = f"error: {str(problem).splitlines()[0]}"
            await asyncio.sleep(0.7)  # closing the page takes a moment; the failed goto can be reported first
            closed = page.is_closed()
            await browser.close()
            return {"closed": closed, "outcome": outcome, "seconds": time.monotonic() - started}

    return asyncio.run(main())


@pytest.fixture
def https_site(tmp_path):
    sent: list[int] = []
    routes = {"/big": streaming(40, sent), "/declared": streaming(40, sent, declared=True),
              "/small": lambda handler: reply(handler, 200, b"<p>small</p>")}
    site = Site(routes, certificate=self_signed("localhost", tmp_path), host="localhost")
    site.sent = sent
    yield site
    site.stop()


@pytest.fixture
def http_site():
    sent: list[int] = []
    routes = {"/big": streaming(40, sent), "/declared": streaming(40, sent, declared=True),
              "/small": lambda handler: reply(handler, 200, b"<p>small</p>")}
    site = Site(routes)
    site.sent = sent
    yield site
    site.stop()


@pytest.mark.parametrize("kind", ["https_site", "http_site"])
def test_a_response_that_keeps_growing_past_the_limit_stops_the_page(kind, request):
    site = request.getfixturevalue(kind)
    result = run_page(site, "/big")
    assert result["closed"], result
    assert "larger than the limit" in guard.BUDGET.oversize and "MAX_RESPONSE_MB" in guard.BUDGET.oversize
    assert sum(site.sent) < 40 * 1024 * 1024  # it was cut off, not read to the end


@pytest.mark.parametrize("kind", ["https_site", "http_site"])
def test_a_response_that_announces_a_size_over_the_limit_is_stopped_before_its_body(kind, request):
    site = request.getfixturevalue(kind)
    result = run_page(site, "/declared")
    assert result["closed"], result
    assert "larger than the limit" in guard.BUDGET.oversize
    # the page was closed as soon as the headers arrived: far less than the whole 40 MB was taken
    assert sum(site.sent) < 24 * 1024 * 1024


@pytest.mark.parametrize("kind", ["https_site", "http_site"])
def test_a_small_response_is_left_alone(kind, request):
    site = request.getfixturevalue(kind)
    result = run_page(site, "/small", wait=1.0)
    assert not result["closed"], result
    assert guard.BUDGET.oversize == ""


def test_the_message_names_the_site_but_not_the_address(https_site):
    run_page(https_site, "/big?token=do-not-show-this")
    assert "localhost" in guard.BUDGET.oversize
    assert "do-not-show-this" not in guard.BUDGET.oversize and "/big" not in guard.BUDGET.oversize


def test_a_window_opened_by_the_page_is_watched_too(https_site):
    opener = (b"<a id=go target=_blank href='/big'>x</a><script>"
              b"window.open('/big', '_blank')</script>")
    https_site.routes["/open"] = lambda handler: reply(handler, 200, opener)

    async def main() -> bool:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(ignore_https_errors=True)
            page = await context.new_page()
            await browsercap.attach(page)
            await page.goto(https_site.url + "/open", wait_until="load", timeout=20000)
            await asyncio.sleep(4)
            popups = [other for other in context.pages if other is not page]
            alive = [popup for popup in popups if not popup.is_closed()]
            await browser.close()
            return not alive

    assert asyncio.run(main()), "the window the page opened was left loading"
    assert "larger than the limit" in guard.BUDGET.oversize


def test_the_watcher_fails_closed(monkeypatch, https_site):
    """If the watcher cannot start, nothing is loaded unwatched."""

    async def broken(page, report):
        raise RuntimeError("DevTools is not available")

    monkeypatch.setattr(browsercap, "watch", broken)

    async def main():
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(ignore_https_errors=True)
            page = await context.new_page()
            with pytest.raises(RuntimeError):
                await browsercap.attach(page)
            closed = page.is_closed()
            await browser.close()
            return closed

    assert asyncio.run(main())
    assert "monitor could not be started" in guard.BUDGET.oversize


def test_the_engine_reports_an_oversize_page_in_browser_mode(http_site):
    """The whole path: the spider opens the page, the watcher closes it, the person is told why."""
    result = probe({"start_url": http_site.url + "/declared", "mode": "browser"}, allow=[http_site.allow],
                   env={"MAX_RESPONSE_MB": str(LIMIT_MB)}, timeout=120)
    assert result["page"] is None
    assert "larger than the limit" in result["error"], result["error"]
