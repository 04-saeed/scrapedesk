"""Recognising proxy problems, so they are not mistaken for problems with the website."""

import base64
import json
import ssl
import socket
import time
from typing import Literal
from urllib.parse import quote, unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import config, db, netguard, redact, tls, vault


class Route(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["environment", "direct", "custom", "dataimpulse"] = "environment"
    scheme: Literal["http", "https"] = "https"
    host: str = Field(default="", max_length=253, pattern=r"^[A-Za-z0-9.-]*$")
    port: int = Field(default=443, ge=1, le=65535)
    username: str = Field(default="", max_length=250, repr=False, pattern=r"^[ -9;-~]*$")
    password: str = Field(default="", max_length=512, repr=False, pattern=r"^[ -~]*$")
    country: str = Field(default="", pattern=r"^(?:[a-zA-Z]{2})?$")
    session: str = Field(default="", pattern=r"^[a-zA-Z0-9]{0,32}$")
    timeout: int = Field(default=20, ge=1, le=120)
    budget_mb: int = Field(default=0, ge=0, le=102400)
    usd_per_gb: float | None = Field(default=None, ge=0, le=100000)
    authorized: bool = False
    allow_plain_http: bool = False

    @model_validator(mode="after")
    def validate_route(self):
        if self.mode in ("direct", "environment"):
            self.username = self.password = self.country = self.session = self.host = ""
            return self
        if not self.authorized:
            raise ValueError("Confirm authorization to use this route.")
        if self.mode == "dataimpulse":
            self.host, self.port, self.scheme = "gw.dataimpulse.com", 823, "http"
            if not self.username or not self.password or "__" in self.username:
                raise ValueError("Enter the base provider login and password.")
        elif self.country or self.session:
            raise ValueError("Country and session settings require the supported provider.")
        if not self.host or self.password and not self.username:
            raise ValueError("Check proxy host and login.")
        if self.scheme == "http" and self.username and not self.allow_plain_http:
            raise ValueError("HTTP proxy authentication can expose credentials. Confirm transport explicitly.")
        try:
            self.host = netguard.check_endpoint(self.host, self.port, policy=netguard.Policy())
        except netguard.BlockedDestination:
            raise ValueError("Choose a public proxy host.") from None
        return self

    def url(self):
        if self.mode == "environment":
            return config.PROXY_URL
        if self.mode == "direct":
            return ""
        params = []
        if self.country:
            params.append("cr." + self.country.lower())
        if self.session:
            params.append("sessid." + self.session)
        login = self.username + ("__" + ";".join(params) if params else "")
        auth = f"{quote(login, safe='')}:{quote(self.password, safe='')}@" if login else ""
        return f"{self.scheme}://{auth}{self.host}:{self.port}"


def current():
    if not config.DB_PATH.exists():
        return Route()
    token = db.meta_get("proxy-route")
    return Route.model_validate_json(vault.decrypt(token)) if token else Route()


def save(route):
    db.meta_set("proxy-route", vault.seal_private(route.model_dump_json()))
    db.meta_set("proxy-health", "")


def public():
    route = current()
    visible = route.model_dump(exclude={"username", "password", "session", "authorized", "allow_plain_http"})
    return {**visible, "configured": bool(route.url()), "has_login": bool(route.username),
            "has_session": bool(route.session), "health": json.loads(db.meta_get("proxy-health") or "null")}


def check_connection():
    route = current()
    value = route.url()
    if not value:
        raise ValueError("Select a proxy first.")
    started = time.monotonic()
    reason = probe(value, "example.org:443", route.timeout, route.mode == "environment", strict=True)
    health = {"at": db.now(), "ok": not reason, "message": reason or "Tunnel accepted.",
              "milliseconds": round(1000 * (time.monotonic() - started))}
    if current() == route:
        db.meta_set("proxy-health", json.dumps(health))
    return health


def activate(route):
    """Worker process only. Dashboard routes never gain .env private-network exemptions."""
    value = route.url()
    if not value:
        raise ValueError("Proxy unavailable")
    if route.mode != "environment":
        config.PROXY_FROM_DASHBOARD = True
        redact.register(value, route.username, route.password, route.session)
    config.PROXY_URL = value
    config.REQUEST_TIMEOUT = min(route.timeout, config.REQUEST_TIMEOUT)


def usage(run_id):
    return json.loads(db.meta_get(f"proxy-usage:{run_id}") or "null")


def monitor(route, run_id, budget):
    previous = usage(run_id) if run_id else None
    prior = previous["bytes"] if previous else 0
    prior_cost = previous["estimated_usd"] if previous else 0
    if route.budget_mb:
        budget.proxy_limit = max(0, route.budget_mb * 1024**2 - prior)
        if budget.proxy_limit == 0:
            raise ValueError("This run has exhausted the proxy bandwidth budget.")
    if not run_id:
        return

    def record(size):
        cost = None if route.usd_per_gb is None or prior_cost is None else prior_cost + size * route.usd_per_gb / 1e9
        value = json.dumps({"bytes": prior + size, "estimated_usd": cost, "budget_mb": route.budget_mb})
        with db.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO meta(key,value) SELECT ?,? FROM runs WHERE id=?",
                               (f"proxy-usage:{run_id}", value, run_id))
    budget.proxy_record = record
    record(0)

PROXY_REJECTED = ("The proxy rejected the login. Check the username and password in PROXY_URL "
                  "(.env file) and that your plan still has traffic.")
PROXY_UNREACHABLE = ("Couldn't get through the proxy. Check PROXY_URL in the .env file, "
                     "or untick the proxy for this scraper.")

# Parts of Chromium's error names that point at the proxy rather than the website.
BROWSER_LOGIN_ERRORS = ("ERR_INVALID_AUTH_CREDENTIALS", "ERR_PROXY_AUTH", "ERR_UNEXPECTED_PROXY_AUTH")
BROWSER_PROXY_ERRORS = ("ERR_PROXY_CONNECTION_FAILED", "ERR_TUNNEL_CONNECTION_FAILED",
                        "ERR_NO_SUPPORTED_PROXIES")


def explain_failure(error: BaseException, using_proxy: bool) -> str:
    """A message about the proxy if that is what went wrong, otherwise an empty string."""
    if not using_proxy:
        return ""
    kind, text = type(error).__name__, str(error)
    if (kind == "TunnelError" and "407" in text) or any(code in text for code in BROWSER_LOGIN_ERRORS):
        return PROXY_REJECTED
    if (kind in ("TunnelError", "DownloadConnectionRefusedError", "CannotResolveHostError")
            or any(code in text for code in BROWSER_PROXY_ERRORS)):
        return PROXY_UNREACHABLE
    return ""


def check_login(url: str) -> str:
    """Ask the proxy to open a connection to the site. Returns the problem, or "".

    Needed before using the browser: Chromium retries a rejected proxy login until
    the page times out, which would hide the real cause.
    """
    proxy = urlsplit(config.PROXY_URL)
    target = urlsplit(url)
    if proxy.scheme != "http" or not target.hostname or target.hostname in ("127.0.0.1", "localhost", "::1"):
        return ""
    host = f"[{target.hostname}]" if ":" in target.hostname else target.hostname.encode("idna").decode()
    address = f"{host}:{target.port or (443 if target.scheme == 'https' else 80)}"
    return probe(config.PROXY_URL, address, min(20, config.REQUEST_TIMEOUT),
                 not config.PROXY_FROM_DASHBOARD, strict=False)


def probe(value, address, timeout, environment, *, strict):
    proxy = urlsplit(value)
    if proxy.scheme not in ("http", "https") or not proxy.hostname:
        return PROXY_UNREACHABLE
    login = f"{unquote(proxy.username or '')}:{unquote(proxy.password or '')}"
    auth = f"Proxy-Authorization: Basic {base64.b64encode(login.encode()).decode()}\r\n" if proxy.username else ""
    request = f"CONNECT {address} HTTP/1.1\r\nHost: {address}\r\n{auth}\r\n"
    try:
        port = proxy.port or (443 if proxy.scheme == "https" else 80)
        policy = netguard.current_policy() if environment else netguard.Policy()
        ips = netguard.vet(proxy.hostname, port, netguard.resolve(proxy.hostname, port), policy)
        with socket.create_connection((ips[0], port), timeout=timeout) as raw:
            connection = raw
            if proxy.scheme == "https":
                connection = ssl.create_default_context(cafile=tls.bundle_file()).wrap_socket(raw, server_hostname=proxy.hostname)
            with connection:
                connection.sendall(request.encode("ascii"))
                with connection.makefile("rb") as stream:
                    status_line = stream.readline(512).split()
    except (OSError, ValueError, netguard.BlockedDestination):
        return PROXY_UNREACHABLE
    if strict and status_line[1:2] not in ([b"200"], [b"407"]):
        return PROXY_UNREACHABLE
    # Any other answer is left to the real request, which reports its own errors.
    return PROXY_REJECTED if status_line[1:2] == [b"407"] else ""
