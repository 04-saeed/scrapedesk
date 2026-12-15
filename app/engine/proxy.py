"""Recognising proxy problems, so they are not mistaken for problems with the website."""

import base64
import socket
from urllib.parse import unquote, urlsplit

from app import config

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
    login = f"{unquote(proxy.username or '')}:{unquote(proxy.password or '')}"
    request = (f"CONNECT {address} HTTP/1.1\r\nHost: {address}\r\n"
               f"Proxy-Authorization: Basic {base64.b64encode(login.encode()).decode()}\r\n\r\n")
    try:
        with socket.create_connection((proxy.hostname, proxy.port or 80), timeout=20) as connection:
            connection.sendall(request.encode("ascii"))
            status_line = connection.recv(128).split()
    except OSError:
        return PROXY_UNREACHABLE
    # Any other answer is left to the real request, which reports its own errors.
    return PROXY_REJECTED if status_line[1:2] == [b"407"] else ""
