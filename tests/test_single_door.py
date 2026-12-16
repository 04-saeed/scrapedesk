"""Every way ScrapeDesk reaches the internet goes through code that applies the address rules.

This test reads the source. If you add code that opens a connection by itself (a new importer, a
downloader, a webhook ...), it fails until the code uses `netguard.guarded_get` / `guarded_download`
(or is added below with a reason that someone has reviewed)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

OUTBOUND = re.compile(
    r"\bhttpx\.(get|post|put|patch|delete|head|options|request|stream|Client|AsyncClient)\b"
    r"|\brequests\.(get|post|put|patch|delete|head|request|Session)\b|\burllib\.request\b|\burlopen\("
    r"|\bhttp\.client\b|\bsocket\.(create_connection|socket|getaddrinfo|gethostbyname)\b|\baiohttp\b"
    r"|\basyncio\.open_connection\b|\bftplib\b|\bsmtplib\b|\btelnetlib\b|\bwebsockets?\.connect\b|\bparamiko\b")

# The only files that may open connections, and why that is safe.
ALLOWED = {
    "app/netguard.py": "the guarded door: resolves once, checks every address and redirect, pins the connection, limits size",
    "app/engine/browserguard.py": "the browser's only way out: connects solely to addresses it has just vetted",
    "app/engine/ai.py": "the AI service the person set up in .env (it may be Ollama on this computer), never a scraped address",
    "app/engine/proxy.py": "checks the login of the proxy the person set up in .env, never a scraped address",
    "run.py": "asks 127.0.0.1 whether ScrapeDesk itself is already running - a fixed local address, never a scraped one",
}


def source_files():
    for path in sorted((ROOT / "app").rglob("*.py")):
        yield path.relative_to(ROOT).as_posix(), path
    for name in ("run.py", "launch.py"):
        yield name, ROOT / name


def uses_network(path: Path) -> list[str]:
    lines = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.split("#", 1)[0]
        if OUTBOUND.search(code):
            lines.append(f"{path.name}:{number}: {line.strip()}")
    return lines


def test_nothing_reaches_the_internet_except_through_the_guarded_modules():
    offenders = [line for name, path in source_files() if name not in ALLOWED for line in uses_network(path)]
    assert not offenders, (
        "These lines open network connections outside the guarded modules. Use netguard.guarded_get or "
        "netguard.guarded_download (they refuse private addresses, check every redirect, pin the connection and "
        "limit the size), or ask for the file to be reviewed and added to ALLOWED:\n" + "\n".join(offenders))


@pytest.mark.parametrize("name", sorted(ALLOWED))
def test_the_allow_list_is_not_stale(name):
    assert (ROOT / name).exists() and uses_network(ROOT / name), f"{name} no longer opens connections: remove it from ALLOWED"


def test_scrapy_cannot_read_local_files_or_use_other_protocols():
    from app.engine import guard

    handlers = guard.settings()["DOWNLOAD_HANDLERS"]
    assert all(handlers[scheme] is None for scheme in ("file", "ftp", "s3", "data"))
    assert "http" not in handlers and "https" not in handlers  # these keep Scrapy's own, which our DNS pinning wraps
