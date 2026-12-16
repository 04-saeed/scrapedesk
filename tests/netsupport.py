"""Helpers for the network-security tests: throwaway web servers and a way to run the engine on them."""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from conftest import ROOT, TEST_ALLOW_LOCAL


class Site:
    """A small web server on a free loopback port that remembers every request it receives.

    `routes` maps a path prefix to a function(handler). The longest matching prefix wins.
    """

    def __init__(self, routes: dict):
        self.routes = routes
        self.requests: list[dict] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                site.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
                path = self.path.split("?")[0]
                matches = [prefix for prefix in site.routes if path.startswith(prefix)]
                if not matches:
                    return reply(self, 404, b"not found")
                site.routes[max(matches, key=len)](self)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def allow(self) -> str:
        return f"127.0.0.1:{self.port}"

    def paths(self) -> list[str]:
        return [request["path"] for request in self.requests]

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def reply(handler, status=200, body=b"", content_type="text/html", headers=()):
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    for name, value in headers:
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(body)


def streaming(total_mb: int, sent: list, declared: bool = False):
    def route(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html")
        if declared:
            handler.send_header("Content-Length", str(total_mb * 1024 * 1024))
        handler.end_headers()
        chunk = b"x" * 65536
        try:
            for _ in range(total_mb * 16):
                handler.wfile.write(chunk)
                sent.append(len(chunk))
        except OSError:
            pass  # the scraper hung up - exactly what should happen
    return route


def redirect(location: str, status: int = 302):
    return lambda handler: reply(handler, status, b"", headers=[("Location", location)])


def probe(source: dict, *, allow=(), dns: dict | None = None, env: dict | None = None, timeout: float = 90) -> dict:
    """Run one real fetch (see tests/engine_probe.py) and return what happened.

    `allow` lists the local servers the engine may reach, as "127.0.0.1:port" - everything else
    on this computer stays off limits, exactly like in real use.
    """
    source = {"mode": "http", "obey_robots": False, **source}
    environment = {**os.environ, "SCRAPEDESK_TEST_ALLOW_LOCAL": ",".join([TEST_ALLOW_LOCAL, *allow]),
                   "REQUEST_TIMEOUT": "5", **(env or {})}
    started = time.monotonic()
    finished = subprocess.run([sys.executable, str(ROOT / "tests" / "engine_probe.py"),
                               json.dumps({"source": source, "dns": dns or {}})],
                              cwd=ROOT, env=environment, capture_output=True, text=True, timeout=timeout)
    lines = [line for line in finished.stdout.splitlines() if line.startswith("PROBE:")]
    assert lines, f"the probe printed no result:\n{finished.stdout}\n{finished.stderr[-3000:]}"
    result = json.loads(lines[-1][len("PROBE:"):])
    result["log"] = finished.stderr
    result["seconds"] = time.monotonic() - started
    return result
