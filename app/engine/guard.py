"""The scraping engine's side of the network guard (see app/netguard.py for the rules).

Plugs the rules into Scrapy and Twisted at two places, so nothing can skip them:

* GuardedHostnameResolver - every host name is looked up here, every address it has is
  checked, and only checked addresses are handed to the connection code. The address that was
  checked is the address that is connected to, so a name that changes its answer in between
  (DNS rebinding) gains nothing.
* NetGuardMiddleware - every request is checked before it is sent. A redirect is a new request
  to Scrapy, so each redirect hop passes through here too, before it is followed. It also keeps
  a budget for the whole run and keeps secret headers from following a redirect to another site.

Browser (Chromium) traffic is covered by app/engine/browserguard.py.
"""

from __future__ import annotations

import logging
import socket
import threading
from urllib.parse import urlsplit

from scrapy.exceptions import IgnoreRequest
from twisted.internet.address import IPv4Address, IPv6Address
from twisted.internet.interfaces import IHostnameResolver, IHostResolution
from twisted.internet.threads import deferToThreadPool
from zope.interface import implementer

from app import config, netguard

log = logging.getLogger(__name__)


class BlockedRequest(IgnoreRequest):
    """A request the guard refused. Subclasses IgnoreRequest so Scrapy treats it as a normal
    refusal (no stack trace in the log); the spider shows `message` to the person."""

    def __init__(self, message: str, host: str = ""):
        super().__init__(message)
        self.message = message
        self.host = host


# ---------------------------------------------------------------- name resolution

@implementer(IHostResolution)
class _Resolution:
    def __init__(self, name: str):
        self.name = name
        self.deferred = None

    def cancel(self) -> None:
        if self.deferred is not None:
            self.deferred.cancel()


def vetted_addresses(host_name: str, port: int) -> list:
    """Resolve a host name and return connection addresses - all of them checked.
    Returns [] when the name doesn't exist or any address is not allowed (the reason is
    remembered, see netguard.explain_block). Runs in a thread: it blocks on DNS."""
    try:
        host = netguard.canonical_host(host_name)
        addresses = netguard.vet(host, port, netguard.resolve(host, port))
    except netguard.BlockedDestination as problem:
        netguard.note_block(host_name, problem.message)
        log.warning("Refused %s: %s", host_name, problem.message)
        return []
    except OSError:  # the name doesn't exist, or DNS is unreachable
        netguard.clear_block(host_name)
        return []
    found = []
    for text in addresses:
        family = socket.AF_INET6 if ":" in text else socket.AF_INET
        found.append((family, text))
    found.sort(key=lambda item: item[0] != socket.AF_INET)  # IPv4 first, as Scrapy's default resolver does
    return [IPv4Address("TCP", text, port) if family == socket.AF_INET else IPv6Address("TCP", text, port)
            for family, text in found]


@implementer(IHostnameResolver)
class GuardedHostnameResolver:
    """Replaces Twisted's name resolver (Scrapy setting TWISTED_DNS_RESOLVER)."""

    def __init__(self, reactor, timeout: float):
        self.reactor = reactor
        self.timeout = timeout

    @classmethod
    def from_crawler(cls, crawler, reactor):
        return cls(reactor, crawler.settings.getfloat("DNS_TIMEOUT") or config.REQUEST_TIMEOUT)

    def install_on_reactor(self) -> None:
        self.reactor.installNameResolver(self)

    def resolveHostName(self, resolutionReceiver, hostName, portNumber=0, addressTypes=None,
                        transportSemantics="TCP"):
        resolution = _Resolution(hostName)
        resolutionReceiver.resolutionBegan(resolution)
        lookup = deferToThreadPool(self.reactor, self.reactor.getThreadPool(), vetted_addresses, hostName, portNumber)
        lookup.addTimeout(self.timeout, self.reactor)
        resolution.deferred = lookup

        def deliver(addresses):
            for address in addresses:
                resolutionReceiver.addressResolved(address)

        def failed(failure):
            log.debug("Name lookup for %s failed: %s", hostName, failure.value)

        lookup.addCallbacks(deliver, failed)
        lookup.addBoth(lambda _: resolutionReceiver.resolutionComplete())
        return resolution


# ---------------------------------------------------------------- how much one run may download

class RunBudget:
    """The most one run may download in total (MAX_RUN_MB). Shared by the Scrapy side (this
    module) and the browser guard, which count what they see and stop the run together."""

    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0
        self.exceeded = False
        self.on_exceeded = None  # called once, with the message, when the limit is passed
        self._lock = threading.Lock()

    def add(self, size: int) -> bool:
        """Count downloaded bytes. Returns False once the limit has been passed."""
        with self._lock:
            self.used += size
            just_now = self.used > self.limit and not self.exceeded
            if just_now:
                self.exceeded = True
        if just_now:
            log.warning("Stopping the crawl: %s", self.message())
            if self.on_exceeded:
                self.on_exceeded(self.message())
        return not self.exceeded

    def message(self) -> str:
        return (f"The run downloaded more than its limit of {netguard.megabytes(self.limit)} "
                "(MAX_RUN_MB in the .env file).")


BUDGET = RunBudget(config.MAX_RUN_BYTES)


def new_budget() -> RunBudget:
    """A fresh budget for a new crawl (each crawl is its own process, so this is called once)."""
    global BUDGET
    BUDGET = RunBudget(config.MAX_RUN_BYTES)
    return BUDGET


# ---------------------------------------------------------------- the request gate

class NetGuardMiddleware:
    """First stop for every request, and for every redirect hop (Scrapy sends a redirect back
    through the middlewares as a new request)."""

    def __init__(self, crawler):
        self.crawler = crawler
        self.budget = BUDGET
        self.budget.on_exceeded = self.run_is_over_budget

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    def source(self):
        spider = getattr(self.crawler, "spider", None)
        return getattr(spider, "source", None)

    def run_is_over_budget(self, message: str) -> None:
        spider = getattr(self.crawler, "spider", None)
        if spider is not None and hasattr(spider, "outcome"):
            spider.outcome.error = message

    # --- requests
    def process_request(self, request):
        if self.budget.exceeded:
            raise BlockedRequest(self.budget.message())
        try:
            target = netguard.check_url(request.url)
        except netguard.BlockedDestination as problem:
            raise BlockedRequest(problem.message, problem.host) from None
        self.keep_secrets_on_their_own_site(request, target)

    def keep_secrets_on_their_own_site(self, request, target) -> None:
        """A redirect to another site must not carry the user's API key along. Scrapy already
        drops Authorization; this also drops the headers the user configured."""
        first = (request.meta.get("redirect_urls") or [None])[0]
        source = self.source()
        if not first or source is None:
            return
        try:
            origin = netguard.parse_url(first)
        except netguard.BlockedDestination:
            return
        if netguard.same_site(origin, target):
            return
        secret_names = {name.lower() for name in getattr(source, "api_headers", {})}
        secret_names.update(netguard.DEFAULT_SENSITIVE_HEADERS)
        for name in list(request.headers.keys()):
            if name.decode("latin-1").lower() in secret_names:
                del request.headers[name]

    # --- responses
    def process_response(self, request, response):
        size = len(response.body)
        if size > config.MAX_RESPONSE_BYTES:  # a rendered browser page; HTTP bodies are cut off while streaming
            raise BlockedRequest(f"The page is larger than the limit of {netguard.megabytes(config.MAX_RESPONSE_BYTES)} "
                                 "(MAX_RESPONSE_MB in the .env file).")
        if not request.meta.get("playwright"):  # a browser's traffic is counted by the browser guard
            self.budget.add(size)
        return response


def settings() -> dict:
    """The Scrapy settings that switch the guard on. Merged into the crawl settings."""
    return {
        "TWISTED_DNS_RESOLVER": "app.engine.guard.GuardedHostnameResolver",
        "DNS_TIMEOUT": config.REQUEST_TIMEOUT,
        "DOWNLOAD_TIMEOUT": config.REQUEST_TIMEOUT,
        "DOWNLOAD_MAXSIZE": config.MAX_RESPONSE_BYTES,  # Scrapy stops a response as soon as it grows past this
        "DOWNLOAD_WARNSIZE": config.MAX_RESPONSE_BYTES // 2,
        "REDIRECT_MAX_TIMES": config.MAX_REDIRECTS,
        # Only http(s) is ever fetched: no file://, ftp://, s3:// or data: addresses.
        "DOWNLOAD_HANDLERS": {"file": None, "ftp": None, "s3": None, "data": None},
        "DOWNLOADER_MIDDLEWARES": {"app.engine.guard.NetGuardMiddleware": 50},
    }


def url_host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
