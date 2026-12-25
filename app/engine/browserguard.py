"""The guard for browser mode: a small local proxy that every Chromium connection must go through.

Chromium makes its own network connections - it follows redirects, loads scripts, runs page code
that calls other addresses - so the checks that protect normal scraping (app/engine/guard.py)
cannot see them. Instead Chromium is started with this proxy as its ONLY way out:

  Chromium  ->  guard proxy (127.0.0.1, random port, password known only to this run)  ->  the site

For every connection the proxy
  * checks the address with the shared rules (app/netguard.py): no private, local or link-local
    destinations, no odd schemes - so a redirect or a page script cannot reach your own computer;
  * looks the name up itself, checks EVERY address, and connects to a checked address - Chromium
    never gets a second lookup to trick (DNS rebinding);
  * counts the bytes and stops the run's downloads at the configured limits, and cuts off a single
    plain-HTTP response that is larger than MAX_RESPONSE_MB;
  * if you configured a proxy service (PROXY_URL), forwards through it with the login added here,
    so Chromium itself never sees the proxy password.

HTTPS stays end-to-end encrypted: the proxy only passes the encrypted bytes (a CONNECT tunnel).
The proxy only listens on 127.0.0.1 and demands a per-run password, so no other program on the
computer can use it.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import logging
import secrets
import ssl
import threading
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from app import config, netguard, tls

log = logging.getLogger(__name__)

HEAD_LIMIT = 64 * 1024  # the biggest request or response header block that is accepted
IDLE_SECONDS = 300  # a connection that is silent this long is closed
CHUNK = 64 * 1024
USERNAME = "scrapedesk"
# Headers that describe one connection, not the request; they are not passed on as they are.
HOP_BY_HOP = {"proxy-connection", "proxy-authorization", "connection", "keep-alive", "te", "trailer", "upgrade"}


class Refused(Exception):
    """The proxy declines this request (the reason is written down for the person).
    `unreachable` marks "no such host" - not a security refusal, just a failed connection."""

    def __init__(self, message: str, host: str = "", unreachable: bool = False):
        super().__init__(message)
        self.message = message
        self.host = host
        self.unreachable = unreachable


@dataclass(frozen=True)
class Upstream:
    """The proxy service the owner configured (PROXY_URL), if any."""

    host: str
    port: int
    login: str  # "Basic xxx" or ""
    tls: bool = False

    @classmethod
    def from_url(cls, url: str) -> Upstream | None:
        if not url:
            return None
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Browser mode needs an http:// proxy address in PROXY_URL (for example "
                             "http://login:password@host:port).")
        login = ""
        if parts.username:
            raw = f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode()
            login = "Basic " + base64.b64encode(raw).decode()
        return cls(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80), login, parts.scheme == "https")


def parse_head(raw: bytes) -> tuple[str, list[tuple[str, str]]]:
    """The first line and the headers of an HTTP message."""
    lines = raw.decode("latin-1").split("\r\n")
    headers = []
    for line in lines[1:]:
        if not line:
            break
        name, separator, value = line.partition(":")
        if not separator:
            raise Refused("A malformed request header was refused.")
        headers.append((name.strip(), value.strip()))
    return lines[0], headers


def split_authority(authority: str, default_port: int) -> tuple[str, int]:
    """'host:443' or '[::1]:443' -> ('host', 443)."""
    if authority.startswith("["):
        host, _, rest = authority[1:].partition("]")
        port_text = rest.lstrip(":")
    else:
        host, _, port_text = authority.rpartition(":") if authority.count(":") == 1 else (authority, "", "")
    if not host:
        raise Refused("That address has no host name.")
    if port_text and not (port_text.isdigit() and 0 < int(port_text) < 65536):
        raise Refused("That address has an invalid port.")
    return host, int(port_text) if port_text else default_port


class GuardProxy:
    def __init__(self, budget, upstream: Upstream | None = None):
        self.budget = budget
        self.upstream = upstream
        self.session_origin = None
        self.password = secrets.token_urlsafe(24)
        self.port = 0
        self.loop: asyncio.AbstractEventLoop | None = None
        self.thread: threading.Thread | None = None
        self.server = None
        self.refusals: list[str] = []
        self.connections = 0
        self._ready = threading.Event()
        self._startup_error: BaseException | None = None

    # ------------------------------------------------------------ lifecycle
    def start(self) -> GuardProxy:
        self.thread = threading.Thread(target=self._serve, name="scrapedesk-guard-proxy", daemon=True)
        self.thread.start()
        if not self._ready.wait(15) or self._startup_error:
            raise RuntimeError(f"The browser guard could not start: {self._startup_error}")
        return self

    def _serve(self) -> None:
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.server = self.loop.run_until_complete(
                asyncio.start_server(self._handle, "127.0.0.1", 0, limit=HEAD_LIMIT))
            self.port = self.server.sockets[0].getsockname()[1]
        except BaseException as error:  # reported by start()
            self._startup_error = error
            self._ready.set()
            return
        self._ready.set()
        self.loop.run_forever()
        # Stopped: stop listening and end every connection that is still open.
        self.server.close()
        pending = [task for task in asyncio.all_tasks(self.loop) if not task.done()]
        for task in pending:
            task.cancel()
        self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        try:
            self.loop.run_until_complete(asyncio.wait_for(self.server.wait_closed(), 2))
        except (asyncio.TimeoutError, OSError):
            pass
        self.loop.close()

    def stop(self) -> None:
        """Stop listening and end the proxy's thread."""
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
        if self.thread:
            self.thread.join(5)

    @property
    def browser_settings(self) -> dict:
        """What to give Chromium as its proxy."""
        return {"server": f"http://127.0.0.1:{self.port}", "username": USERNAME, "password": self.password}

    # ------------------------------------------------------------ one connection from Chromium
    def _authorized(self, headers: list[tuple[str, str]]) -> bool:
        for name, value in headers:
            if name.lower() == "proxy-authorization":
                scheme, _, token = value.partition(" ")
                try:
                    _, _, password = base64.b64decode(token).decode("utf-8", "replace").partition(":")
                except ValueError:
                    return False
                return scheme.lower() == "basic" and hmac.compare_digest(password.encode(), self.password.encode())
        return False

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        upstream_writer = None
        try:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), IDLE_SECONDS)
            first_line, headers = parse_head(raw)
            if not self._authorized(headers):
                return await self._reply(writer, 407, "Proxy Authentication Required",
                                         [("Proxy-Authenticate", 'Basic realm="ScrapeDesk guard"')])
            parts = first_line.split(" ")
            if len(parts) != 3:
                return await self._reply(writer, 400, "Bad Request")
            method, target, _version = parts
            try:
                if self.budget.exceeded:
                    raise Refused(self.budget.message())
                if method == "CONNECT":
                    upstream_writer = await self._tunnel(reader, writer, target)
                else:
                    upstream_writer = await self._forward(reader, writer, method, target, headers)
            except Refused as problem:
                self._refuse(problem)
                if method == "CONNECT":  # Chromium reports a failed tunnel as a network error
                    await self._reply(writer, 403, "Forbidden", [("X-ScrapeDesk-Refused", "1")])
            except netguard.BlockedDestination as problem:
                self._refuse(Refused(problem.message, problem.host))
                if method == "CONNECT":
                    await self._reply(writer, 403, "Forbidden", [("X-ScrapeDesk-Refused", "1")])
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError, OSError):
            pass
        except Exception:
            log.exception("The browser guard failed on a connection")
        finally:
            for stream in (writer, upstream_writer):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:  # noqa: BLE001 - closing a dead socket may fail; nothing to do
                        pass

    def _refuse(self, problem: Refused) -> None:
        self.refusals.append(problem.message)
        netguard.note_block(problem.host or "browser", problem.message)
        log.warning("%s: %s", "A browser request failed" if problem.unreachable else "Refused a browser request",
                    problem.message)

    async def _reply(self, writer, status: int, text: str, headers=()) -> None:
        lines = [f"HTTP/1.1 {status} {text}", "Content-Length: 0", "Connection: close",
                 *(f"{name}: {value}" for name, value in headers)]
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        await writer.drain()

    # ------------------------------------------------------------ connecting out
    async def _connect(self, host: str, port: int):
        """Open a connection to `host`, checked: resolved here, every address vetted, and the
        checked address (not the name) is what is connected to."""
        policy = netguard.current_policy()
        loop = asyncio.get_running_loop()
        try:
            addresses = await asyncio.wait_for(loop.run_in_executor(None, netguard.resolve, host, port),
                                               config.REQUEST_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            raise Refused("Couldn't find that address. Check the spelling and your connection.", host, True) from None
        addresses = netguard.vet(host, port, addresses, policy)
        last: BaseException | None = None
        for address in addresses:
            try:
                return await asyncio.wait_for(asyncio.open_connection(address, port, ssl=None, limit=HEAD_LIMIT),
                                              config.REQUEST_TIMEOUT)
            except (OSError, asyncio.TimeoutError) as error:
                last = error
        raise ConnectionError(f"Could not connect to {host}: {last}")

    def _goes_direct(self, host: str, port: int) -> bool:
        """Local exceptions (the practice site, test servers) never go through a paid proxy."""
        return self.upstream is None or netguard.current_policy().covers_connection(host, port)

    async def _open_upstream_proxy(self):
        assert self.upstream is not None
        reader, writer = await self._connect(self.upstream.host, self.upstream.port)
        if self.upstream.tls:
            await writer.start_tls(ssl.create_default_context(cafile=tls.bundle_file()), server_hostname=self.upstream.host,
                                   ssl_handshake_timeout=config.REQUEST_TIMEOUT)
        return reader, writer

    # ------------------------------------------------------------ HTTPS (and WebSocket-over-TLS): a tunnel
    async def _tunnel(self, reader, writer, authority: str):
        host, port = split_authority(authority, 443)
        host = netguard.check_endpoint(host, port, None)
        if self.session_origin and ("https", host, port) != self.session_origin:
            raise Refused("This signed-in session only permits its own HTTPS origin.", host)
        if self._goes_direct(host, port):
            up_reader, up_writer = await self._connect(host, port)
        else:
            up_reader, up_writer = await self._open_upstream_proxy()
            request = [f"CONNECT {authority} HTTP/1.1", f"Host: {authority}"]
            if self.upstream and self.upstream.login:
                request.append(f"Proxy-Authorization: {self.upstream.login}")
            up_writer.write(("\r\n".join(request) + "\r\n\r\n").encode("latin-1"))
            await up_writer.drain()
            status_line, _ = parse_head(await asyncio.wait_for(up_reader.readuntil(b"\r\n\r\n"), config.REQUEST_TIMEOUT))
            if status_line.split(" ")[1:2] != ["200"]:
                up_writer.close()
                raise Refused(f"The proxy service did not open a connection to {host} ({status_line}).", host)
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        await self._pipe_both(reader, writer, up_reader, up_writer, not self._goes_direct(host, port))
        return up_writer

    async def _pipe(self, source, sink, *, count: bool, proxied=False) -> None:
        try:
            while True:
                data = await asyncio.wait_for(source.read(CHUNK), IDLE_SECONDS)
                if not data:
                    break
                if count and not self.budget.add(len(data), proxied=proxied):
                    break
                sink.write(data)
                await sink.drain()
        except (asyncio.TimeoutError, ConnectionError, OSError):
            pass
        finally:
            sink.close()

    async def _pipe_both(self, client_reader, client_writer, up_reader, up_writer, proxied) -> None:
        await asyncio.gather(self._pipe(client_reader, up_writer, count=False),
                             self._pipe(up_reader, client_writer, count=True, proxied=proxied), return_exceptions=True)

    # ------------------------------------------------------------ plain http://
    async def _forward(self, reader, writer, method: str, target: str, headers: list[tuple[str, str]]):
        if self.session_origin:
            raise Refused("Signed-in sessions require HTTPS.")
        parts = urlsplit(target)
        if parts.scheme != "http" or not parts.hostname:
            raise Refused("Only http:// and https:// addresses are loaded.")
        try:
            port = parts.port or 80
        except ValueError:
            raise Refused("That address has an invalid port.") from None
        host = netguard.check_endpoint(parts.hostname, port, parts.path or "/")
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        names = {name.lower() for name, _ in headers}
        wants_upgrade = "upgrade" in names  # a WebSocket: keep the connection open both ways
        passed = [(name, value) for name, value in headers if name.lower() not in HOP_BY_HOP | {"host"}]
        authority = f"{host if ':' not in host else '[' + host + ']'}" + ("" if port == 80 else f":{port}")
        passed.insert(0, ("Host", authority))
        if wants_upgrade:
            passed += [(name, value) for name, value in headers if name.lower() == "upgrade"]
            passed.append(("Connection", "Upgrade"))
        else:
            passed.append(("Connection", "close"))
        if self._goes_direct(host, port):
            up_reader, up_writer = await self._connect(host, port)
            request_line = f"{method} {path} HTTP/1.1"
        else:
            up_reader, up_writer = await self._open_upstream_proxy()
            request_line = f"{method} http://{authority}{path} HTTP/1.1"
            if self.upstream and self.upstream.login:
                passed.append(("Proxy-Authorization", self.upstream.login))
        up_writer.write(("\r\n".join([request_line, *(f"{n}: {v}" for n, v in passed)]) + "\r\n\r\n").encode("latin-1"))
        await up_writer.drain()
        if wants_upgrade:
            await self._pipe_both(reader, writer, up_reader, up_writer, not self._goes_direct(host, port))
            return up_writer
        # The request body (if any) is passed along while the response comes back.
        upload = asyncio.ensure_future(self._pipe(reader, up_writer, count=False))
        try:
            await self._relay_response(up_reader, writer, host, not self._goes_direct(host, port))
        finally:
            upload.cancel()
        return up_writer

    async def _relay_response(self, up_reader, writer, host: str, proxied) -> None:
        raw = await asyncio.wait_for(up_reader.readuntil(b"\r\n\r\n"), config.REQUEST_TIMEOUT)
        _, response_headers = parse_head(raw)
        declared = next((value for name, value in response_headers if name.lower() == "content-length"), "")
        limit = config.MAX_RESPONSE_BYTES
        if declared.isdigit() and int(declared) > limit:
            raise Refused(f"A response from {host} is larger than the limit of {netguard.megabytes(limit)} "
                          "(MAX_RESPONSE_MB in the .env file).", host)
        writer.write(raw)
        sent = 0
        while True:
            data = await asyncio.wait_for(up_reader.read(CHUNK), IDLE_SECONDS)
            if not data:
                break
            sent += len(data)
            if sent > limit:
                raise Refused(f"A response from {host} is larger than the limit of {netguard.megabytes(limit)} "
                              "(MAX_RESPONSE_MB in the .env file). The download was stopped.", host)
            if not self.budget.add(len(data), proxied=proxied):
                raise Refused(self.budget.message(), host)
            writer.write(data)
            await writer.drain()
