"""Bounded browser preparation steps. Definitions never contain executable code."""

import asyncio
from typing import Literal

from playwright.async_api import Error
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import config, netguard
from app.engine.extract import check_selector, is_xpath, looks_like_challenge


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["wait", "wait_page", "fill", "select", "check", "uncheck", "click", "search", "scroll", "pause"]
    selector: str = Field(default="", max_length=300)
    value: str = Field(default="", max_length=300)
    seconds: int = Field(default=5, ge=1, le=30)

    @model_validator(mode="after")
    def valid_action(self):
        if self.action == "wait_page" and self.selector:
            raise ValueError("Wait for page does not take a selector")
        if self.action not in ("scroll", "pause", "wait_page"):
            if not self.selector or is_xpath(self.selector) or "::" in self.selector or ">>" in self.selector:
                raise ValueError("Choose an element using a CSS selector")
            check_selector(self.selector)
        if self.action in ("fill", "select") and not self.value:
            raise ValueError("Enter search text or an option value")
        if self.action not in ("fill", "select") and self.value:
            raise ValueError("This step does not take a value")
        return self


class WorkflowError(Exception):
    pass


async def settle(page, timeout_ms):
    """Wait, for a short and bounded time, until the page has stopped loading and has stopped growing."""
    try:
        await page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 5000))
    except Error:  # a page that never goes quiet (polling, a live feed) is not an error
        pass
    previous = None
    for _ in range(8):
        size = await page.evaluate("document.body ? document.body.getElementsByTagName('*').length : 0")
        if size == previous:
            return
        previous = size
        await asyncio.sleep(0.25)


async def apply(page, step):
    timeout = 1000 * min(step.seconds, config.REQUEST_TIMEOUT)
    if step.action == "wait_page":
        await page.wait_for_load_state("load", timeout=timeout)
        return
    if step.action == "pause":
        await asyncio.sleep(step.seconds)
        return
    if step.action == "scroll":
        await settle(page, timeout)  # a list that is still being drawn has no bottom to scroll to yet
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await settle(page, timeout)  # and what the scroll loads has to be there before the next step or the extraction
        return
    target = page.locator("css=" + step.selector)
    await target.wait_for(state="visible", timeout=timeout)
    if step.action == "wait":
        return
    # Work with the same DOM node we checked. Do not re-resolve a selector
    # to a different form control between validation and interaction.
    element = await target.element_handle(timeout=timeout)
    allowed = await element.evaluate("""(el, action) => {
      const form = el.form;
      if (el.closest('[inert], [aria-disabled=true], [disabled], [contenteditable]')) return false;
      if (form && (form.method !== 'get' || Array.from(form.elements).some(control =>
          control.matches('input[type=password], [formaction], [formmethod], [formtarget]')) ||
          (form.target && form.target !== '_self') ||
          new URL(form.action, location.href).origin !== location.origin)) return false;
      const text = el.matches('input') && ['text','search'].includes(el.type) &&
          !/password|username|one-time-code|cc-/.test(el.autocomplete);
      if (action === 'fill') return text;
      if (action === 'search') return text && (el.type === 'search' || form?.getAttribute('role') === 'search');
      if (action === 'select') return el.matches('select');
      if (action === 'check') return el.matches('input[type=checkbox],input[type=radio]');
      if (action === 'uncheck') return el.matches('input[type=checkbox]');
      const label = [el.textContent, el.title, el.getAttribute('aria-label')].join(' ');
      return action === 'click' && el.matches('button') && !form && !el.closest('a[href]') &&
        !/delete|remove|purchase|checkout|pay now|place order|subscribe|sign in|log in|verify|captcha/i.test(label);
    }""", step.action)
    if not allowed:
        raise WorkflowError("This control is unavailable for a read-only search or filter.")
    if step.action == "fill":
        await element.fill(step.value, timeout=timeout)
    elif step.action == "search":
        await element.press("Enter", timeout=timeout)
    elif step.action == "select":
        await element.select_option(value=step.value, timeout=timeout)
    elif step.action == "check":
        await element.check(timeout=timeout)
    elif step.action == "uncheck":
        await element.uncheck(timeout=timeout)
    elif step.action == "click":
        await element.click(timeout=timeout)


async def prepare(page, steps, origin, delay):
    async def ensure_access():
        if (getattr(page, "_scrapedesk_restricted", False) or netguard.parse_url(page.url).origin != origin
                or looks_like_challenge(await page.content())):
            raise WorkflowError("Access restricted. Verify your permissions before trying again.")

    for index, step in enumerate(steps, 1):
        try:
            if step.action not in ("wait", "pause", "wait_page"):
                await asyncio.sleep(delay)
            await ensure_access()
            await apply(page, step)
            await ensure_access()
        except WorkflowError as error:
            raise WorkflowError(f"Step {index} ({step.action}): {error}") from None
        except (Error, netguard.BlockedDestination):
            raise WorkflowError(f"Step {index} ({step.action}) failed. Check the selector and timeout.") from None
