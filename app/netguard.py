"""Network safety rules: one place that decides which addresses ScrapeDesk may contact.

Why this exists
---------------
A scraper loads addresses typed by a person - and then follows links and redirects chosen
by *websites*. Without rules, a web page could send the scraper to your own computer
(http://127.0.0.1:8000/api/...), to your router (http://192.168.1.1) or to a cloud
"metadata" address (http://169.254.169.254). That attack is called server-side request
forgery (SSRF).

The rules
---------
1. Only http:// and https:// addresses, with no user name or password written into them.
2. The destination must be a public address. Loopback, private (LAN), link-local, shared
   (carrier-grade NAT), multicast, reserved and unspecified addresses are refused - in IPv4,
   in IPv6 and in the IPv4-inside-IPv6 forms (::ffff:10.0.0.1, 6to4, NAT64, Teredo).
   Odd spellings of an address (2130706433, 0x7f.1, 127.1) are read the way browsers read them.
3. Host names are resolved by ScrapeDesk itself. EVERY address a name resolves to must be
   public, and the connection is then made to an address that was checked - it is not looked
   up a second time. A name that changes its answer between the check and the connection
   (DNS rebinding) therefore gains nothing.
4. Every redirect is checked exactly like a new request before it is followed.

Exceptions are explicit and narrow, and listed in `current_policy`:
  - the app's own practice website (only /demo and /robots.txt on its own port),
  - the proxy server the owner configured in .env,
  - addresses named in SCRAPEDESK_TEST_ALLOW_LOCAL, which only the automated tests set.

This module has no Scrapy or Twisted code, so the web server, the scraping workers and the
file importer can all use it. Everything that fetches from the internet goes through it:
`check_url` + `resolve` + `vet` for custom code, `guarded_get` / `guarded_download` for plain
downloads (these are what the file importer of milestone 2F must use).
"""

from __future__ import annotations

import ipaddress
import http.client
import ssl
import os
import re
import socket
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from app import config, tls


def deliver_once(url: str, method: str, token: str, body: bytes | None) -> int:
    """Public HTTPS only. Never retry a write, follow redirects or read recipient data."""
    policy = Policy()
    target = check_url(url, policy)
    if target.scheme != "https" or target.port != 443 or method not in {"HEAD", "GET", "POST"}:
        raise BlockedDestination("delivery", "Choose HTTPS on port 443.")
    addresses = vet(target.host, 443, resolve(target.host, 443), policy)
    headers = {"Connection": "close", "Host": target.host_header, "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    path = target.request_path + ("?" + target.query if target.query else "")
    context = ssl.create_default_context(cafile=tls.bundle_file())
    try:
        with socket.create_connection((addresses[0], 443), timeout=10) as raw:
            with context.wrap_socket(raw, server_hostname=target.host) as secure:
                conn = http.client.HTTPSConnection(target.host, timeout=10, context=context)
                conn.sock = secure
                conn.auto_open = False
                try:
                    conn.request(method, path, body, headers)
                    with conn.getresponse() as response:
                        return response.status
                finally:
                    conn.close()
    except http.client.HTTPException:
        raise OSError("Invalid recipient response") from None

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

MEGABYTE = 1024 * 1024
MAX_URL_LENGTH = 2000
ALLOWED_SCHEMES = ("http", "https")
LOCAL_NAMES = frozenset({"127.0.0.1", "localhost", "::1"})

APP_PORT_ENV = "SCRAPEDESK_APP_PORT"  # set by run.py, so workers know where the practice site is
TEST_ENV = "SCRAPEDESK_TEST_ALLOW_LOCAL"  # "host:port,host:port" - for the automated tests only

# Names that only ever mean "something on this computer or this network".
INTERNAL_NAMES = frozenset({"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
                            "metadata", "instance-data", "kubernetes", "host.docker.internal"})
INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".home.arpa", ".localdomain",
                     ".intranet", ".corp", ".private")


class BlockedDestination(Exception):
    """An address ScrapeDesk refuses to contact. The message is written for the person using the app."""

    def __init__(self, code: str, message: str, host: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.host = host


class DownloadTooLarge(Exception):
    """A response grew past the allowed size."""


class TooManyRedirects(Exception):
    pass


class BadStatus(Exception):
    def __init__(self, status: int):
        super().__init__(f"The server answered with error {status}.")
        self.status = status


def megabytes(size: int) -> str:
    return f"{size / MEGABYTE:.0f} MB"


# ---------------------------------------------------------------- reading addresses

_LABEL = re.compile(r"^[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?$")
_LEGACY_IPV4 = re.compile(r"^(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}$", re.IGNORECASE)


def parse_ip_literal(host: str) -> IPAddress | None:
    """The IP address a host string stands for, or None if it is a name.

    Reads the legacy IPv4 spellings that browsers and the operating system accept
    (2130706433, 0x7f.0.0.1, 0177.0.0.1, 127.1), so they cannot hide a loopback address.
    """
    text = host.strip().strip("[]")
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        pass
    if _LEGACY_IPV4.match(text):
        try:
            return ipaddress.IPv4Address(socket.inet_aton(text))
        except (OSError, ValueError):
            return None
    return None


def canonical_host(raw: str) -> str:
    """A host in one canonical spelling: IP literals in their normal form, names as lower-case ASCII."""
    text = raw.strip()
    if not text.startswith("["):
        text = text.rstrip(".").lower()
    literal = parse_ip_literal(text)
    if literal is not None:
        return str(literal).split("%")[0]
    if not text or ":" in text:
        raise BlockedDestination("host", "That address has no valid host name.")
    try:
        text = text.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise BlockedDestination("host", "That host name is not valid.") from error
    if len(text) > 253 or any(not _LABEL.match(label) for label in text.split(".")):
        raise BlockedDestination("host", "That host name is not valid.", text[:60])
    return text


def normalise_path(raw: str) -> str:
    """The path as a browser would send it: decoded, with '.' and '..' removed.

    Needed so that "/demo/../api/x" cannot pass a rule that only allows "/demo".
    """
    path = raw or "/"
    for _ in range(3):  # %252e%252e and friends
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    segments: list[str] = []
    for part in path.replace("\\", "/").split("/"):
        if part == "..":
            if segments:
                segments.pop()
        elif part not in ("", "."):
            segments.append(part)
    return "/" + "/".join(segments)


# ---------------------------------------------------------------- which addresses are public

NAT64 = ipaddress.IPv6Network("64:ff9b::/96")  # how IPv6-only networks reach IPv4 websites


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    """IPv4 addresses hidden inside an IPv6 address: mapped, 6to4, Teredo and NAT64."""
    found: list[ipaddress.IPv4Address] = []
    if ip.ipv4_mapped is not None:
        found.append(ip.ipv4_mapped)
    if ip.sixtofour is not None:
        found.append(ip.sixtofour)
    if ip.teredo is not None:
        found.extend(ip.teredo)
    if ip in NAT64:
        found.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return found


def forbidden_kind(ip: IPAddress) -> str | None:
    """What is wrong with this address, in plain words - or None if it is a public address."""
    if isinstance(ip, ipaddress.IPv6Address):
        for inner in _embedded_ipv4(ip):
            kind = forbidden_kind(inner)
            if kind:
                return f"{kind}, written as an IPv6 address"
        if ip in NAT64:
            return None  # the IPv4 address inside is public (checked above), and Python calls the whole range reserved
    if ip.is_loopback:
        return "your own computer (a loopback address)"
    if ip.is_unspecified:
        return "an unspecified address"
    if ip.is_link_local:
        return "a link-local address (used by cloud metadata services)"
    if ip.is_multicast:
        return "a multicast address"
    if ip.is_private:
        return "a private network address"
    if ip.is_reserved:
        return "a reserved address"
    if not ip.is_global:
        return "a non-public (shared or special-use) address"
    return None


# ---------------------------------------------------------------- the policy and its exceptions

def _path_allowed(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


@dataclass(frozen=True)
class AllowRule:
    """One explicit exception: a host (and port, and optionally paths) ScrapeDesk may reach
    even though it is not a public address."""

    label: str
    hosts: frozenset[str]  # canonical hosts
    port: int
    paths: tuple[str, ...] = ()  # () = every path

    def covers_connection(self, host: str, port: int) -> bool:
        return host in self.hosts and port == self.port

    def covers_url(self, host: str, port: int, path: str) -> bool:
        return self.covers_connection(host, port) and (not self.paths or _path_allowed(path, self.paths))

    def covers_tunnel(self, host: str, port: int) -> bool:
        """A tunnel (HTTPS CONNECT) hides its paths, so only a rule without path limits can allow it."""
        return not self.paths and self.covers_connection(host, port)


@dataclass(frozen=True)
class Policy:
    rules: tuple[AllowRule, ...] = ()
    proxies: frozenset[tuple[str, int]] = frozenset()  # proxy servers the owner configured

    def covers_url(self, host: str, port: int, path: str) -> bool:
        return any(rule.covers_url(host, port, path) for rule in self.rules)

    def covers_connection(self, host: str, port: int) -> bool:
        return any(rule.covers_connection(host, port) for rule in self.rules)

    def covers_tunnel(self, host: str, port: int) -> bool:
        return any(rule.covers_tunnel(host, port) for rule in self.rules)

    def trusts_proxy(self, host: str, port: int) -> bool:
        return (host, port) in self.proxies


def _parse_host_port(entry: str) -> tuple[str, int] | None:
    host, _, port = entry.strip().rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        return None
    try:
        return canonical_host(host.strip("[]")), int(port)
    except BlockedDestination:
        return None


def _configured_proxy() -> frozenset[tuple[str, int]]:
    if not config.PROXY_URL or config.PROXY_FROM_DASHBOARD:
        return frozenset()
    parts = urlsplit(config.PROXY_URL)
    try:
        host = canonical_host(parts.hostname or "")
        port = parts.port or 80
    except (BlockedDestination, ValueError):
        return frozenset()
    return frozenset({(host, port)})


def current_policy() -> Policy:
    """The rules in force right now. Read from the environment each time, so a test (or the
    app, once it knows its port) can change them without re-importing anything."""
    rules: list[AllowRule] = []
    port = os.getenv(APP_PORT_ENV, "").strip()
    app_port = int(port) if port.isdigit() else config.PORT
    # The dashboard offers practice pages on its own address. Only the practice site (and the
    # robots.txt it serves) - never the app's API or dashboard.
    rules.append(AllowRule("the built-in practice site", LOCAL_NAMES, app_port, ("/demo", "/robots.txt")))
    for entry in os.getenv(TEST_ENV, "").split(","):
        parsed = _parse_host_port(entry) if entry.strip() else None
        if parsed:
            host, test_port = parsed
            rules.append(AllowRule("a test exemption", frozenset({host}), test_port))
    return Policy(tuple(rules), _configured_proxy())


# ---------------------------------------------------------------- checking addresses

@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str  # canonical
    port: int
    path: str  # normalised, for rules
    request_path: str  # exactly as written, for sending
    query: str
    literal: IPAddress | None = None

    @property
    def origin(self) -> tuple[str, str, int]:
        return self.scheme, self.host, self.port

    @property
    def host_header(self) -> str:
        default = 443 if self.scheme == "https" else 80
        host = f"[{self.host}]" if ":" in self.host else self.host
        return host if self.port == default else f"{host}:{self.port}"


def blocked_address(host: str, ip: IPAddress, kind: str, *, is_name: bool) -> BlockedDestination:
    subject = f"{host} points at {kind} ({ip})" if is_name else f"{host} is {kind}"
    return BlockedDestination(
        "address", f"{subject}, not a public website. ScrapeDesk only loads public web addresses, "
                   "so a page can't send it to your computer or your network.", host)


def _internal_name(host: str) -> bool:
    return host in INTERNAL_NAMES or "." not in host or host.endswith(INTERNAL_SUFFIXES)


def parse_url(url: str) -> Target:
    """Read an address into its parts and refuse anything malformed. No rules about *where*
    it points are applied here - that is check_url's job."""
    if len(url) > MAX_URL_LENGTH:
        raise BlockedDestination("url", "That address is too long.")
    try:
        parts = urlsplit(url.strip())
        scheme = parts.scheme.lower()
        port = parts.port
    except ValueError as error:
        raise BlockedDestination("url", "That is not a valid web address.") from error
    if scheme not in ALLOWED_SCHEMES:
        raise BlockedDestination("scheme", "ScrapeDesk only loads http:// and https:// addresses.")
    if not parts.hostname:
        raise BlockedDestination("host", "That address has no host name.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise BlockedDestination("credentials", "Addresses with a user name or password written into them "
                                                "are not allowed. Use the header or parameter fields for keys.")
    port = port or (443 if scheme == "https" else 80)
    host = canonical_host(parts.hostname)
    return Target(url, scheme, host, port, normalise_path(parts.path), parts.path or "/", parts.query,
                  parse_ip_literal(host))


def check_endpoint(host: str, port: int, path: str | None = None, policy: Policy | None = None) -> str:
    """Check where a connection is going and return the host in its canonical spelling.

    `path` is the path being requested, or None for a tunnel (HTTPS), whose paths nobody can see -
    so exceptions that are limited to certain paths do not apply to tunnels.
    Raises BlockedDestination. No DNS lookup happens here.
    """
    policy = policy or current_policy()
    host = canonical_host(host)
    exempt = policy.covers_tunnel(host, port) if path is None else policy.covers_url(host, port, normalise_path(path))
    if exempt:
        return host
    literal = parse_ip_literal(host)
    if literal is not None:
        kind = forbidden_kind(literal)
        if kind:
            raise blocked_address(host, literal, kind, is_name=False)
    elif _internal_name(host):
        raise BlockedDestination(
            "name", f"{host} looks like a name on your own computer or network, not a public website. "
                    "ScrapeDesk only loads public web addresses.", host)
    return host


def check_url(url: str, policy: Policy | None = None, *, tunnel: bool = False) -> Target:
    """Everything that can be decided about an address without a DNS lookup.

    Raises BlockedDestination. A name that passes still has to be resolved and vetted
    (`resolve` + `vet`), which is what actually pins the connection to a safe address.
    With tunnel=True the path is ignored (an HTTPS tunnel hides it) so path-limited exceptions
    don't apply.
    """
    target = parse_url(url)
    check_endpoint(target.host, target.port, None if tunnel else target.path, policy)
    return target


def same_site(first: Target, other: Target) -> bool:
    """Is `other` still the site that credentials sent to `first` were meant for?
    Same host and port. Moving from http to https on the same host counts as the same site."""
    if first.host != other.host:
        return False
    if first.scheme == other.scheme:
        return first.port == other.port
    return first.scheme == "http" and other.scheme == "https" and first.port == 80 and other.port == 443


def resolve(host: str, port: int) -> list[str]:
    """Every address a host name has (blocking). IP literals resolve to themselves."""
    literal = parse_ip_literal(host)
    if literal is not None:
        return [str(literal)]
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    found: list[str] = []
    for *_, sockaddr in infos:
        address = sockaddr[0]
        if address not in found:
            found.append(address)
    return found


def vet(host: str, port: int, addresses: Iterable[str], policy: Policy | None = None) -> list[str]:
    """The addresses to connect to - or BlockedDestination if ANY of them is not allowed.

    Strict on purpose: a name that points at one internal address is refused entirely,
    because mixed answers are the classic rebinding trick.
    """
    policy = policy or current_policy()
    allowed: list[str] = []
    is_name = parse_ip_literal(host) is None
    for text in addresses:
        try:
            ip = ipaddress.ip_address(text.split("%")[0])
        except ValueError:
            raise BlockedDestination("address", f"{host} resolved to something that is not an address.", host) from None
        kind = forbidden_kind(ip)
        if kind and not exempt_connection(policy, host, port, ip):
            problem = blocked_address(host, ip, kind, is_name=is_name)
            note_block(host, problem.message)
            raise problem
        allowed.append(text)
    if not allowed:
        raise BlockedDestination("address", f"{host} has no address.", host)
    return allowed


def exempt_connection(policy: Policy, host: str, port: int, ip: IPAddress) -> bool:
    """May this non-public address be used for this host and port?"""
    if policy.trusts_proxy(host, port):
        return True
    if not policy.covers_connection(host, port):
        return False
    literal = parse_ip_literal(host)
    return ip == literal if literal is not None else ip.is_loopback


# ---------------------------------------------------------------- remembering why something was blocked

BLOCK_MEMORY_SECONDS = 60
_blocks: dict[str, tuple[float, str]] = {}
_blocks_lock = threading.Lock()


def _key(host: str) -> str:
    return host.strip().lower().rstrip(".")


def note_block(host: str, message: str) -> None:
    """Remember why a connection to this host was refused. The network layer can only report
    "couldn't find that address"; the spider asks here for the real reason."""
    with _blocks_lock:
        _blocks.pop(_key(host), None)
        _blocks[_key(host)] = (time.monotonic(), message)
        while len(_blocks) > 200:
            _blocks.pop(next(iter(_blocks)))


def clear_block(host: str) -> None:
    with _blocks_lock:
        _blocks.pop(_key(host), None)


def last_block(max_age: float = 30) -> str:
    """The most recent refusal, if it was a moment ago. When the browser reports a bare network
    error for a page, the refusal that caused it may have been for a different address (a redirect)."""
    with _blocks_lock:
        entries = [entry for entry in _blocks.values() if time.monotonic() - entry[0] < max_age]
    return max(entries)[1] if entries else ""


def explain_block(host: str) -> str:
    """Why a connection to this host was refused a moment ago, or "" if it wasn't refused by us."""
    with _blocks_lock:
        entry = _blocks.get(_key(host))
    if entry and time.monotonic() - entry[0] < BLOCK_MEMORY_SECONDS:
        return entry[1]
    return ""


# ---------------------------------------------------------------- downloading with every rule applied

@dataclass
class FetchResult:
    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    redirects: list[str]


DEFAULT_SENSITIVE_HEADERS = ("authorization", "cookie", "proxy-authorization")
REDIRECT_STATUSES = (301, 302, 303, 307, 308)


def _pinned_url(target: Target, address: str) -> str:
    ip = f"[{address}]" if ":" in address else address
    return f"{target.scheme}://{ip}:{target.port}{target.request_path}" + (f"?{target.query}" if target.query else "")


def _stream(response: httpx.Response, limit: int, setting: str, deadline: float,
            sink: Callable[[bytes], None]) -> None:
    declared = response.headers.get("content-length", "")
    too_big = (f"The response is larger than the limit of {megabytes(limit)} ({setting} in the .env file). "
               "It was not downloaded.")
    if declared.isdigit() and int(declared) > limit:
        raise DownloadTooLarge(too_big)
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > limit:
            raise DownloadTooLarge(too_big.replace("It was not downloaded.", "The download was stopped."))
        if time.monotonic() > deadline:
            raise DownloadTooLarge("The download took too long and was stopped.")
        sink(chunk)


def _fetch(url: str, *, headers: dict[str, str] | None, limit: int, setting: str, max_redirects: int | None,
           timeout: float | None, policy: Policy | None, sensitive: Iterable[str],
           sink: Callable[[bytes], None], max_seconds: float = 600,
           check_redirect: Callable[[str], None] | None = None) -> FetchResult:
    policy = policy or current_policy()
    max_redirects = config.MAX_REDIRECTS if max_redirects is None else max_redirects
    timeout = timeout or config.REQUEST_TIMEOUT
    sensitive_names = {name.lower() for name in (*DEFAULT_SENSITIVE_HEADERS, *sensitive)}
    base = {"Accept-Encoding": "identity", "User-Agent": config.USER_AGENT, **(headers or {})}
    deadline = time.monotonic() + max_seconds
    redirects: list[str] = []
    first_origin = None
    current = url
    # HTTPS certificates are always verified, against exactly the list app/tls.py describes (the public authorities,
    # plus anything the owner added with CA_BUNDLE). There is no way to switch the check off.
    trusted = ssl.create_default_context(cafile=tls.bundle_file())
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=timeout, verify=trusted) as client:
        for _ in range(max_redirects + 1):
            target = check_url(current, policy)  # every hop is checked, redirects included
            if redirects and check_redirect is not None:
                check_redirect(current)
            first_origin = first_origin or target.origin
            addresses = vet(target.host, target.port, resolve(target.host, target.port), policy)
            send = {name: value for name, value in base.items()
                    if target.origin == first_origin or name.lower() not in sensitive_names}
            send["Host"] = target.host_header
            extensions = {"sni_hostname": target.host} if target.scheme == "https" else {}
            response, failure = None, None
            for address in addresses:  # the address that was checked is the address that is used
                try:
                    request = client.build_request("GET", _pinned_url(target, address), headers=send,
                                                   extensions=extensions)
                    response = client.send(request, stream=True)
                    break
                except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                    failure = error
            if response is None:
                raise failure or httpx.ConnectError("No address could be reached.")
            try:
                location = response.headers.get("location")
                if response.status_code in REDIRECT_STATUSES and location:
                    redirects.append(current)
                    current = urljoin(current, location)
                    continue
                _stream(response, limit, setting, deadline, sink)
                return FetchResult(current, response.status_code, dict(response.headers), b"", redirects)
            finally:
                response.close()
    raise TooManyRedirects(f"The address redirected more than {max_redirects} times.")


def guarded_get(url: str, *, headers: dict[str, str] | None = None, max_bytes: int | None = None,
                max_redirects: int | None = None, timeout: float | None = None, policy: Policy | None = None,
                sensitive_headers: Iterable[str] = ()) -> FetchResult:
    """GET an address with every rule above applied: checked, resolved once, connected to the
    checked address, each redirect re-checked, and the body cut off at `max_bytes`
    (default MAX_RESPONSE_MB). The body is returned in memory.

    `sensitive_headers` (plus Authorization and Cookie) are dropped when a redirect leaves the
    original site, so a key is never handed to a different host.
    """
    body = bytearray()
    result = _fetch(url, headers=headers, limit=max_bytes or config.MAX_RESPONSE_BYTES, setting="MAX_RESPONSE_MB",
                    max_redirects=max_redirects, timeout=timeout, policy=policy, sensitive=sensitive_headers,
                    sink=body.extend)
    result.body = bytes(body)
    return result


def guarded_download(url: str, destination: Path, *, headers: dict[str, str] | None = None,
                     max_bytes: int | None = None, max_redirects: int | None = None, timeout: float | None = None,
                     policy: Policy | None = None, sensitive_headers: Iterable[str] = (),
                     check_redirect: Callable[[str], None] | None = None) -> FetchResult:
    """Like guarded_get, but streams the body into a file (never holding it all in memory) and
    allows a larger size (default MAX_DOWNLOAD_MB). A partial file is removed if the download
    fails, goes over the limit, or the server answers with an error."""
    partial = destination.with_name(destination.name + ".part")
    partial.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(partial, "wb") as handle:
            result = _fetch(url, headers=headers, limit=max_bytes or config.MAX_DOWNLOAD_BYTES,
                            setting="MAX_DOWNLOAD_MB", max_redirects=max_redirects, timeout=timeout,
                            policy=policy, sensitive=sensitive_headers, sink=handle.write, check_redirect=check_redirect)
        if result.status >= 400:
            raise BadStatus(result.status)
        os.replace(partial, destination)
        return result
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
