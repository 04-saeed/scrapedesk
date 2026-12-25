"""Read successive in-place result sets while Playwright still owns the page."""

import asyncio
import hashlib
import json
from dataclasses import dataclass, field

from playwright.async_api import Error

from app import config, db
from app.engine import rendered
from app.engine.extract import extract_rows_with_links, looks_like_challenge


@dataclass
class Batches:
    pages: list = field(default_factory=list)
    blocked: bool = False
    error: str = ""


async def collect(page, source, run_id):
    """Retain extracted values only. Stop before another click once a limit is reached."""
    batches = Batches()
    seen = set()
    remaining = source.max_items
    size = 0
    link_selector = source.detail_link_selector if source.detail_depth else ""

    def check_response(response):
        if response.request.resource_type in ("document", "xhr", "fetch") and response.status in (401, 403, 429, 503):
            batches.blocked = True
            batches.error = f"Pagination stopped after HTTP {response.status}. Check permissions or try again later."

    page.on("response", check_response)
    try:
        for number in range(1, source.max_pages + 1):
            html = await rendered.content(page)
            if batches.blocked or looks_like_challenge(html):
                batches.blocked = True
                break
            pairs = extract_rows_with_links(html, page.url, source.item_selector, source.fields, link_selector)
            if not pairs:
                break
            encoded = json.dumps(pairs, ensure_ascii=False).encode()
            signature = hashlib.sha256(encoded).digest()
            if signature in seen:
                break
            seen.add(signature)
            pairs = pairs[:remaining]
            size += len(encoded)
            if size > config.MAX_RESPONSE_BYTES:
                batches.error = "The collected page values reached the response size limit. Lower the page limit."
                break
            batches.pages.append((page.url, pairs))
            if run_id:
                db.set_pages(run_id, number)
            remaining -= len(pairs)
            if not remaining or number == source.max_pages:
                break
            button = page.locator("css=" + source.next_button_selector)
            count = await button.count()
            if count != 1:
                if count > 1 or number == 1:
                    batches.error = "The Next selector must match one button."
                break
            if not await button.is_visible() or not await button.is_enabled():
                break
            await asyncio.sleep(source.delay)
            if batches.blocked or looks_like_challenge(await rendered.content(page)):
                batches.blocked = True
                break
            clicked = await button.evaluate("""el => {
                if (!el.matches('button, [role="button"]') || el.closest('form, a[href], [inert], [disabled], '
                    + '[aria-disabled="true" i], .disabled, .is-disabled') || el.form) return false;
                el.click();
                return true;
            }""", timeout=3000)
            if not clicked:
                break
            # Wait for the selected rows to change even when the DOM node count stays constant.
            previous = html
            for _ in range(20):
                await asyncio.sleep(0.25)
                if batches.blocked:
                    break
                updated = await rendered.content(page)
                if updated == previous:
                    continue
                previous = updated
                if looks_like_challenge(updated):
                    batches.blocked = True
                    break
                values = extract_rows_with_links(updated, page.url, source.item_selector, source.fields, link_selector)
                if values and values[:len(pairs)] != pairs:
                    await asyncio.sleep(0.5)
                    break
    except Error:
        batches.error = "Could not advance the results. Check the Next button and the page layout."
    finally:
        page.remove_listener("response", check_response)
    return batches
