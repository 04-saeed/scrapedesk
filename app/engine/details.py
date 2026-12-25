"""Shared scope and merging rules for detail previews and saved runs."""

from urllib.parse import urldefrag, urlsplit

from parsel import Selector

from app import netguard
from app.engine.extract import base_of, extract_value, first_link


def external_origins(value: str) -> set[tuple[str, str, int]]:
    origins = set()
    for entry in value.split(","):
        entry = entry.strip()
        if not entry:
            continue
        try:
            target = netguard.check_url(entry)
        except netguard.BlockedDestination:
            raise ValueError("Enter authorized public HTTPS origins, separated by commas") from None
        if target.scheme != "https" or urlsplit(entry).path not in ("", "/") or any(c in entry for c in "?#*"):
            raise ValueError("Use exact HTTPS origins without paths or wildcards, for example https://shop.example")
        origins.add(target.origin)
    return origins


def permitted(url: str, listing: str, origins: set) -> bool:
    try:
        destination = netguard.parse_url(url).origin
        return destination == netguard.parse_url(listing).origin or destination in origins
    except netguard.BlockedDestination:
        return False


def clean_link(url: str) -> str:
    try:
        return urldefrag(url).url
    except ValueError:
        return ""


def merge(html, url, row, settings, level):
    """Keep earlier values when a later page omits a field."""
    page = Selector(text=html)
    base = base_of(page, url)
    values = {field.name: extract_value(page, field, base) for field in settings.detail_fields}
    merged = {**row, **{name: value for name, value in values.items() if value}}
    link = ""
    if level < settings.detail_depth:
        link = clean_link(first_link(page, settings.detail_next_selector, base))
    return merged, link
