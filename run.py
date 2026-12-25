"""Start ScrapeDesk:  python run.py"""

import os
import socket
import sys
import threading
import time
import webbrowser

if sys.version_info < (3, 11):
    sys.exit("ScrapeDesk needs Python 3.11 or newer.")

import httpx
import uvicorn

from app import config, db, migrations, netguard, tls

PORT_FILE = config.DATA_DIR / "port.txt"  # where the last start was listening


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def is_scrapedesk(port: int) -> bool:
    try:
        reply = httpx.get(f"http://127.0.0.1:{port}/api/meta", timeout=5, trust_env=False)
        return "proxy_configured" in reply.json()
    except (httpx.HTTPError, ValueError, TypeError):
        return False


def running_port() -> int | None:
    """The port of a ScrapeDesk that is already open, so two never share one database."""
    try:
        remembered = [int(PORT_FILE.read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        remembered = []
    for port in [*remembered, config.PORT]:
        if listening(port) and is_scrapedesk(port):
            return port
    return None


def free_port() -> int:
    for port in range(config.PORT, config.PORT + 20):
        if not listening(port):
            return port
        print(f"Port {port} is used by another program.")
    sys.exit("No free port found. Set PORT in the .env file.")


def open_when_ready(port: int) -> None:
    for _ in range(120):
        if listening(port):
            webbrowser.open(f"http://127.0.0.1:{port}")
            return
        time.sleep(0.5)


def main() -> None:
    allowed, notice = config.bind_check()
    if not allowed:
        sys.exit(notice)
    if notice:
        print(notice, file=sys.stderr)
    show = os.getenv("OPEN_BROWSER", "1") == "1"
    port = running_port()
    if port:
        print(f"ScrapeDesk is already running at http://127.0.0.1:{port}")
        if show:
            webbrowser.open(f"http://127.0.0.1:{port}")
        return
    port = free_port()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        db.init()  # also upgrades an older database (encrypts API keys that were saved as plain text)
    except migrations.MigrationError as problem:
        sys.exit(f"ScrapeDesk can't start yet. {problem}")
    PORT_FILE.write_text(str(port), encoding="utf-8")
    os.environ[netguard.APP_PORT_ENV] = str(port)  # the built-in practice site lives here; workers inherit this
    for problem in config.CONFIG_WARNINGS:
        print(f"Setting ignored: {problem}")
    for problem in tls.problems():  # on the error stream, like the test warning below
        print(f"Setting ignored: {problem}", file=sys.stderr)
    if os.getenv(netguard.TEST_ENV):  # a warning, so on the error stream: the normal output keeps its shape
        print(f"WARNING: {netguard.TEST_ENV} is set, so ScrapeDesk will also load {os.getenv(netguard.TEST_ENV)} on "
              "this computer. That setting is for the automated tests only - remove it for normal use.", file=sys.stderr)
    print(f"ScrapeDesk is running at http://127.0.0.1:{port}   (press Ctrl+C to stop)")
    if show:
        threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    uvicorn.run("app.main:app", host=config.HOST, port=port, log_level="warning", proxy_headers=False)


if __name__ == "__main__":
    main()
