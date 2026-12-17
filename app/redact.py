"""Hide secrets in anything that is logged, stored or shown.

Three layers, because no single one catches everything:

1. Exact values ScrapeDesk knows are secret - the proxy password, the AI key, and the API keys
   a scraper uses - are replaced wherever they appear, including their URL-encoded and
   JSON-escaped spellings. This is the strongest layer; it needs the value to be known.
2. Patterns for secrets ScrapeDesk does NOT know about (a key inside a link a website sent,
   a header in a copied error): "api_key=...", "Authorization: ...", "Bearer ...", passwords
   inside web addresses, and the shapes of well-known keys (AWS, OpenAI, Google, GitHub,
   Slack, JSON web tokens, private keys).
3. Structured data (`redact_data`) is walked: any value stored under a secret-looking name is
   hidden, and every text in it goes through the layers above.

The scraping worker redacts everything it prints before it reaches the log file; the run log,
run messages, error messages and exports are redacted again when they are written or shown.
Anything that writes a diagnostic report must go through `redact` / `redact_data` too.
"""

from __future__ import annotations

import base64
import binascii
import io
import re
import sys
import threading
from collections.abc import Iterable
from typing import Any
from urllib.parse import quote, quote_plus, unquote, urlsplit

HIDDEN = "[hidden]"
MIN_SECRET_LENGTH = 4  # shorter values would blank out ordinary words

_registered: set[str] = set()
_lock = threading.Lock()


def _spellings(value: str) -> set[str]:
    """A secret as it may appear in a URL, in JSON, or as typed."""
    import json

    forms = {value, quote(value, safe=""), quote_plus(value), unquote(value), json.dumps(value)[1:-1]}
    return {form for form in forms if len(form) >= MIN_SECRET_LENGTH}


_SCHEME = re.compile(r"^(?P<scheme>[A-Za-z][A-Za-z0-9_-]{1,20})[ \t]+(?P<token>\S.*)$", re.DOTALL)


def secret_parts(value: str) -> list[str]:
    """A saved header or parameter value, and the parts of it that are secret on their own: of `Bearer abc`
    the token `abc`, and of `Basic dXNlcjpwYXNz` the encoded text, `user:pass` and `pass`. An error message
    from a server often repeats just the token, so the parts are hidden too."""
    parts = [value]
    match = _SCHEME.match(value.strip())
    if match:
        token = match.group("token").strip()
        parts.append(token)
        if match.group("scheme").lower() == "basic":
            try:
                decoded = base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8")
            except (binascii.Error, ValueError):
                decoded = ""
            if ":" in decoded:
                parts += [decoded, decoded.partition(":")[2]]
    return [part for part in dict.fromkeys(parts) if part]


def register(*values: str) -> None:
    """Remember secret values for the rest of this process: they are hidden wherever they appear."""
    with _lock:
        for value in values:
            if value and len(value) >= MIN_SECRET_LENGTH:
                _registered.update(_spellings(value))


def forget_registered() -> None:
    with _lock:
        _registered.clear()


def _configured_secrets() -> set[str]:
    """The proxy login and AI key from the settings (read each time, so tests can change them)."""
    from app import config

    found: set[str] = set()
    if config.PROXY_URL:
        found.add(config.PROXY_URL)
        password = urlsplit(config.PROXY_URL).password or ""
        found.update({password, unquote(password)})
    if config.AI_API_KEY:
        found.add(config.AI_API_KEY)
    return {spelling for value in found if len(value) >= MIN_SECRET_LENGTH for spelling in _spellings(value)}


# ---------------------------------------------------------------- layer 2: patterns

# Names that mean "the value next to me is a secret".
_NAMES = (r"api[_-]?key|apikey|access[_-]?key|secret[_-]?key|private[_-]?key|access[_-]?token|refresh[_-]?token|"
          r"id[_-]?token|auth[_-]?token|session[_-]?token|token|client[_-]?secret|secret|password|passwd|pwd|"
          r"passphrase|signature|sig|session[_-]?id|sessionid|credentials?|authorization|auth")
SECRET_NAME = re.compile(rf"(?:{_NAMES}|cookie|set-cookie|x-api-key|proxy-authorization)", re.IGNORECASE)

_PATTERNS: list[tuple[re.Pattern, str]] = [
    # a user name and password (or a token) written into a web address
    (re.compile(r"(?P<scheme>\b[a-z][a-z0-9+.-]*://)[^/\s@?#]+@", re.IGNORECASE), rf"\g<scheme>{HIDDEN}@"),
    # header lines:  Authorization: Basic abc==
    (re.compile(r"(?im)^(?P<head>[ \t]*[\w-]*(?:authorization|api[-_]?key|auth[-_]?token|access[-_]?token|cookie|"
                r"set-cookie|proxy-authorization)[ \t]*:[ \t]*)(?P<value>[^\r\n]+)$"), rf"\g<head>{HIDDEN}"),
    # Bearer / Basic / Token credentials anywhere
    (re.compile(r"(?i)\b(?P<kind>bearer|basic|digest)\s+(?P<value>[A-Za-z0-9._~+/=-]{8,})"), rf"\g<kind> {HIDDEN}"),
    # name=value, name: value, "name": "value" - in queries, JSON, Python dicts, headers
    (re.compile(rf"(?i)(?<![A-Za-z0-9])(?P<name>{_NAMES})(?P<sep>[\"']?\s*[=:]\s*[\"']?)(?!\[hidden\])(?P<value>[^&\s\"'<>,;)}}\]]+)"),
     rf"\g<name>\g<sep>{HIDDEN}"),
    # a bare "key=" is only a secret inside a query string
    (re.compile(r"(?i)(?P<lead>[?&;])(?P<name>key)=(?P<value>[^&\s\"'<>]+)"), rf"\g<lead>\g<name>={HIDDEN}"),
    # the shapes of well-known keys
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), HIDDEN),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), HIDDEN),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"), HIDDEN),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), HIDDEN),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), HIDDEN),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), HIDDEN),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"), HIDDEN),
]


def _known_secrets(extra: Iterable[str]) -> list[str]:
    """Every exact secret value ScrapeDesk knows, longest first so that a part of a secret is not left behind."""
    with _lock:
        known = set(_registered)
    known |= _configured_secrets()
    for value in extra:
        if value and len(value) >= MIN_SECRET_LENGTH:
            known |= _spellings(value)
    return sorted(known, key=len, reverse=True)


def hide_known(data: Any, extra: Iterable[str] = ()) -> Any:
    """A copy of structured data (dicts, lists, text) with only the exact secrets ScrapeDesk knows hidden - layer 1
    above, with no guessing from names or patterns. This is for sample rows of data the person asked to see: a
    column called `token` in a list of coins stays readable, while a login that the website echoes back does not."""
    known = _known_secrets(list(extra))

    def walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [walk(item) for item in value]
        if isinstance(value, str):
            for secret in known:
                value = value.replace(secret, HIDDEN)
        return value

    return walk(data)


def redact(text: str, extra: Iterable[str] = ()) -> str:
    """`text` with secrets hidden. `extra` are values to hide in addition to the ones already known."""
    if not text:
        return text
    for value in _known_secrets(extra):
        text = text.replace(value, HIDDEN)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_data(data: Any, extra: Iterable[str] = ()) -> Any:
    """A copy of structured data (dicts, lists, text) with secrets hidden: whatever sits under a
    secret-looking name is replaced outright, and every text goes through `redact`."""
    extra = list(extra)
    if isinstance(data, dict):
        return {key: HIDDEN if isinstance(key, str) and SECRET_NAME.fullmatch(key.strip()) and value not in (None, "")
                else redact_data(value, extra) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return [redact_data(item, extra) for item in data]
    if isinstance(data, str):
        return redact(data, extra)
    return data


def strip_query_parameters(url: str, names: Iterable[str]) -> str:
    """The address without the named query parameters - used so a saved row never records the
    API key it was fetched with."""
    from urllib.parse import parse_qsl, urlencode, urlunsplit

    wanted = set(names)
    if not wanted:
        return url
    parts = urlsplit(url)
    kept = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key not in wanted]
    return urlunsplit(parts._replace(query=urlencode(kept)))


# ---------------------------------------------------------------- the worker's own output

class RedactingStream(io.TextIOBase):
    """Wraps stdout/stderr so every line a worker prints is redacted before it reaches the log file."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text: str) -> int:
        self._stream.write(redact(text))
        return len(text)

    def flush(self) -> None:
        self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)

    @property
    def encoding(self):  # type: ignore[override]
        return getattr(self._stream, "encoding", "utf-8")

    def isatty(self) -> bool:
        return False


def install_in_this_process() -> None:
    """Redact everything this process prints. Call once, before logging starts."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if not isinstance(stream, RedactingStream):
            setattr(sys, name, RedactingStream(stream))
