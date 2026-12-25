"""Getting a data file from a web address.

Every connection is made by app/netguard.py, the single place that decides which addresses ScrapeDesk may contact
(public addresses only, the checked address is the one used, every redirect is checked again, size and time are
limited). This module adds what a data file needs on top of that: the optional login helper (headers and parameters),
the robots.txt check, a name for the file, and plain explanations when something goes wrong.
"""

from __future__ import annotations

import re
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

import httpx

from app import config, netguard, tls
from app.files import store
from app.files.errors import FileProblem
from app.files.limits import Limits, megabytes

ROBOTS_BYTES = 512 * 1024


@dataclass
class Downloaded:
    path: Path
    name: str
    content_type: str
    url: str  # where the data came from after redirects, without any key that was added to the request
    status: int
    size: int


def with_params(url: str, params: dict[str, str] | None) -> str:
    """The address with extra query parameters (an API key some services want in the address) added."""
    if not params:
        return url
    parts = urlsplit(url)
    query = [(name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True) if name not in params]
    query += list(params.items())
    return urlunsplit(parts._replace(query=urlencode(query)))


def without_params(url: str, params: dict[str, str] | None) -> str:
    """The same address with those parameters taken out again, so a key never reaches the screen or the saved rows."""
    if not params:
        return url
    parts = urlsplit(url)
    query = [(name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True) if name not in params]
    return urlunsplit(parts._replace(query=urlencode(query)))


# ---------------------------------------------------------------- robots.txt

def robots_problem(url: str) -> str:
    """Return a reason for refusing an initial address or redirect, or an empty string."""
    try:
        target = netguard.check_url(url)
    except netguard.BlockedDestination as problem:
        return problem.message
    robots_url = f"{target.scheme}://{target.host_header}/robots.txt"
    try:
        answer = netguard.guarded_get(robots_url, max_bytes=ROBOTS_BYTES)
    except (httpx.HTTPError, netguard.BlockedDestination, netguard.DownloadTooLarge, netguard.TooManyRedirects) as error:
        return (f"The site's robots.txt could not be read ({_short(error)}), so ScrapeDesk can't tell whether it may "
                "fetch this file. Untick 'Follow robots.txt' only if you have the owner's permission.")
    if answer.status == 429:
        return "The site rate-limited robots.txt. Wait before trying again."
    if 400 <= answer.status < 500:
        return ""  # no robots.txt: nothing is disallowed
    if answer.status >= 500:
        return (f"The site's robots.txt answered with error {answer.status}, so ScrapeDesk can't tell whether it may "
                "fetch this file. Try again later.")
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(answer.body.decode("utf-8", errors="replace").splitlines())
    agent = config.USER_AGENT.split("/")[0] or "ScrapeDesk"
    if parser.can_fetch(agent, url):
        return ""
    return ("The site's robots.txt asks programs not to fetch this address, and ScrapeDesk respects it. If the owner "
            "gave you permission, untick 'Follow robots.txt'; better, ask the site for its official data download.")


def _short(error: BaseException) -> str:
    text = tls.explain_failure(str(error)) or str(error) or type(error).__name__
    return text[:200]


# ---------------------------------------------------------------- the file's name

def name_from_headers(headers: dict[str, str], url: str) -> str:
    """The file name the server suggests (Content-Disposition), else the last part of the address."""
    lowered = {key.lower(): value for key, value in headers.items()}
    disposition = lowered.get("content-disposition", "")
    found = re.search(r"filename\*\s*=\s*([\w-]+)'[^']*'([^;]+)", disposition, re.IGNORECASE)
    if found:
        try:
            return store.display_name(unquote(found.group(2).strip().strip('"'), encoding=found.group(1)))
        except LookupError:
            pass
    found = re.search(r'filename\s*=\s*"([^"]*)"', disposition, re.IGNORECASE) or \
        re.search(r"filename\s*=\s*([^;]+)", disposition, re.IGNORECASE)
    if found and found.group(1).strip():
        return store.display_name(found.group(1).strip())
    path = urlsplit(url).path
    return store.display_name(unquote(path.rsplit("/", 1)[-1]) or urlsplit(url).hostname or "", "download")


# ---------------------------------------------------------------- downloading

def explain_status(status: int, auth_type: str = "none") -> str:
    if status in (401, 403):
        return (f"The site refused the request (error {status}). If the file needs a login or a key, use the login "
                "helper below. ScrapeDesk doesn't get around access restrictions.")
    if status == 404 or status == 410:
        return "There is no file at that address (error 404). Check the address."
    if status == 429:
        return ("The server answered 'too many requests' (error 429). Wait a while and try again, or ask the site for a "
                "data export.")
    return f"The server answered with error {status}."


def download(url: str, folder: Path, headers: dict[str, str] | None = None, params: dict[str, str] | None = None,
             obey_robots: bool = True, limits: Limits | None = None, auth_type: str = "none") -> Downloaded:
    """Download `url` into `folder` (as data.bin) and say what came back. Raises FileProblem for anything that goes wrong."""
    limits = limits or Limits.current()
    try:
        netguard.check_url(url)
    except netguard.BlockedDestination as problem:
        raise FileProblem(problem.message, "unsafe") from problem
    def require_permission(address):
        reason = robots_problem(address)
        if reason:
            raise FileProblem(reason, "robots")

    address = with_params(url, params)
    if obey_robots:
        require_permission(address)
    target = folder / "data.bin"
    try:
        result = netguard.guarded_download(address, target, headers=headers, max_bytes=limits.download_bytes,
                                           check_redirect=require_permission if obey_robots else None,
                                           sensitive_headers=[name for name in (headers or {})])
    except netguard.BlockedDestination as problem:
        raise FileProblem(problem.message, "unsafe") from problem
    except netguard.BadStatus as problem:
        raise FileProblem(explain_status(problem.status, auth_type), "network") from problem
    except netguard.DownloadTooLarge as problem:
        text = str(problem)
        if "too long" in text:
            raise FileProblem("The download took too long and was stopped.", "network") from problem
        raise FileProblem(f"The file is bigger than the limit of {megabytes(limits.download_bytes)} (MAX_DOWNLOAD_MB in the "
                          ".env file). It was not downloaded.", "too_large") from problem
    except netguard.TooManyRedirects as problem:
        raise FileProblem(str(problem), "network") from problem
    except httpx.TimeoutException as problem:
        raise FileProblem("The server took too long to answer.", "network") from problem
    except httpx.HTTPError as problem:
        raise FileProblem(tls.explain_failure(str(problem)) or
                          f"The file could not be downloaded ({_short(problem)}).", "network") from problem
    content_type = result.headers.get("content-type", "")
    return Downloaded(target, name_from_headers(result.headers, result.url), content_type.split(";")[0].strip().lower(),
                      without_params(result.url, params), result.status, target.stat().st_size)
