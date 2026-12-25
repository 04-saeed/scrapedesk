"""Read open component trees into inert HTML for all browser extraction paths."""

from playwright.async_api import Error

from app import config
from app.engine.extract import looks_like_challenge
from app.engine.guard import BlockedRequest

ROOTS = """
  function* roots(root = document) {
    yield root;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) yield* roots(el.shadowRoot);
    }
  }
  const countNodes = () => {
    let size = 0;
    for (const root of roots()) size += root.querySelectorAll('*').length;
    return size;
  };
"""

COMPOSE = """(limit, selector) => {
  if (![...document.querySelectorAll('*')].some(el => el.shadowRoot)) return null;
  // importNode into an inert document avoids calling custom-element constructors.
  const inert = document.implementation.createHTMLDocument('');
  const originals = selector && new WeakMap();
  let remaining = limit, nodes = 0;
  function copy(node, parent, depth) {
    if (depth > 250 || ++nodes > 250000) throw new RangeError();
    if (node.nodeType === Node.TEXT_NODE) remaining -= node.length;
    if (node.nodeType === Node.ELEMENT_NODE) {
      for (const attr of node.attributes) remaining -= attr.name.length + attr.value.length;
    }
    if (remaining < 0) throw new RangeError();
    if (node instanceof HTMLSlotElement && node.getRootNode() instanceof ShadowRoot) {
      for (const child of node.assignedNodes({flatten:true})) copy(child, parent, depth+1);
      return;
    }
    const clone = inert.importNode(node, false);
    if (originals) originals.set(clone, node);
    parent.appendChild(clone);
    for (const child of (node.shadowRoot || node).childNodes) copy(child, clone, depth+1);
  }
  const holder = inert.createDocumentFragment();
  try {
    copy(document.documentElement, holder, 0);
    if (selector) return originals.get(holder.querySelector(selector));
    const html = holder.firstChild.outerHTML;
    return html.length > limit ? false : html;
  } catch (error) {
    if (error instanceof RangeError) return false;
    throw error;
  }
}"""


SNAPSHOT = "limit => (" + COMPOSE + ")(limit)"


async def snapshot(page):
    """The page with every open component tree written into it, or None when the page has no component tree
    (or could not be read this moment); the caller then uses page.content(), exactly as before."""
    try:
        html = await page.evaluate(SNAPSHOT, config.MAX_RESPONSE_BYTES)
    except Error:  # the page is navigating or closing: nothing to read yet, and nothing is lost by asking again later
        return None
    if html is False or (html and len(html.encode("utf8")) > config.MAX_RESPONSE_BYTES):
        raise BlockedRequest("Rendered component tree exceeds the extraction limit.")
    if html:
        # Preserve challenge markers that a component may hide by omitting a slot.
        original = await page.content()
        if looks_like_challenge(original):
            return original
    return html


async def content(page):
    return await snapshot(page) or await page.content()
