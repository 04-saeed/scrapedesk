"""Guard-specific lifecycle hooks for the pinned scrapy-playwright handler."""

import asyncio

from scrapy_playwright.handler import ScrapyPlaywrightDownloadHandler

from app.engine import browsercap, guard, rendered


class GuardedHandler(ScrapyPlaywrightDownloadHandler):
    async def _apply_page_methods(self, page, request, spider):
        await super()._apply_page_methods(page, request, spider)
        request.meta["_component_html"] = await rendered.snapshot(page)

    async def _download_request_with_retry(self, request, spider):
        # The parent retries TargetClosedError, including deliberate guard closures.
        # Check both paths because a navigation may finish while close is pending.
        try:
            response = await super()._download_request_with_retry(request, spider)
        except Exception:
            if message := request.meta.get("_scrapedesk_cap_error"):
                raise guard.BlockedRequest(message) from None
            raise
        if message := request.meta.get("_scrapedesk_cap_error"):
            raise guard.BlockedRequest(message)
        html = request.meta.pop("_component_html", None)
        if html and hasattr(response, "encoding"):
            return response.replace(body=html.encode("utf8"), encoding="utf-8")
        return response

    async def _close(self):
        contexts = [wrapper.context for wrapper in self.context_wrappers.values()]
        try:
            await asyncio.gather(*(browsercap.drain(context) for context in contexts))
        finally:
            await super()._close()
