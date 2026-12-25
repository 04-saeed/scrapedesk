"""Shared fixtures: a real server on a free port, with a temporary database and demo data."""

import base64
import json
import os
import select
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import psutil
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ScrapeDesk refuses to load local or private addresses (app/netguard.py). A few tests need an exception,
# and say so here instead of weakening the rule: port 1 is dialled on purpose to check the message for a
# refused connection. Everything else on the local machine stays blocked - the guard tests rely on that.
TEST_ALLOW_LOCAL = "127.0.0.1:1"
os.environ["SCRAPEDESK_TEST_ALLOW_LOCAL"] = TEST_ALLOW_LOCAL
# Saved API keys are encrypted with a key kept in the operating system's credential store. Tests must never
# touch the real one (on Windows that is the person's Credential Manager), so they always use a key file inside
# their own temporary data folder. The credential-store code path is tested with a fake store in test_vault.py.
os.environ["SECRET_STORE"] = "file"


@pytest.fixture(autouse=True)
def keep_out_of_the_real_data_folder(tmp_path_factory, monkeypatch):
    """Code that runs inside the test process (not in an app a test started) gets a throw-away data folder.

    Without this, a test that loads a page or starts a worker from here would write into the real data/ folder:
    the person's database, their run logs and the records of running workers."""
    from app import config

    folder = tmp_path_factory.mktemp("in-process-data")  # not inside a test's own tmp_path: tests list that folder
    (folder / "logs").mkdir()
    # Engine probes spawn a fresh interpreter, so config overrides alone
    # cannot keep their generated TLS bundles out of the owner's folder.
    monkeypatch.setenv("DATA_DIR", str(folder))
    monkeypatch.setattr(config, "DATA_DIR", folder)
    monkeypatch.setattr(config, "SCREEN_DIR", folder / "screens")
    monkeypatch.setattr(config, "DB_PATH", folder / "scrapedesk.db")
    monkeypatch.setattr(config, "LOG_DIR", folder / "logs")
    monkeypatch.setattr(config, "UPLOAD_DIR", folder / "uploads")  # uploaded data files, downloads kept for a preview,
    monkeypatch.setattr(config, "CACHE_DIR", folder / "cache")  # and the working space of imports
    monkeypatch.setattr(config, "TEMP_DIR", folder / "tmp")


@pytest.fixture
def allow(monkeypatch):
    """Let the network guard reach throw-away test servers on this computer (and only those). Call it with the `Site`
    objects the test started; they are stopped afterwards."""
    sites = []

    def add(*new_sites):
        sites.extend(new_sites)
        monkeypatch.setenv("SCRAPEDESK_TEST_ALLOW_LOCAL", ",".join([TEST_ALLOW_LOCAL, *(s.allow for s in sites)]))

    yield add
    for site in sites:
        site.stop()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


PROXY_USER, PROXY_PASSWORD = "user1", "secret-pass"
FAKE_PAGE = b"<ul><li><a>One</a></li><li><a>Two</a></li><li><a>Three</a></li></ul>"
FAKE_AI_ANSWER = {"item_selector": "article.product-card",
                  "fields": [{"name": "title", "selector": "h3"}, {"name": "price", "selector": "p.price"}]}


def certificate(folder: Path) -> Path:
    """A throwaway certificate, so the fake website can speak HTTPS. ScrapeDesk checks HTTPS certificates, so
    it names its website (a certificate without a name is refused) and the app under test is told to trust it
    through CA_BUNDLE, the way a person adds a company certificate - see the `server` fixture."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "shop.example.test")])
    now = datetime.now(UTC)
    signed = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
              .not_valid_after(now + timedelta(days=1))
              .add_extension(x509.SubjectAlternativeName([x509.DNSName("shop.example.test")]), critical=False)
              .sign(key, hashes.SHA256()))
    path = folder / "test.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                       serialization.NoEncryption())
                     + signed.public_bytes(serialization.Encoding.PEM))
    public = folder / "test-public.pem"  # the certificate alone, without the private key: this is what CA_BUNDLE holds
    public.write_bytes(signed.public_bytes(serialization.Encoding.PEM))
    FakeServices.trusted_certificate = str(public)
    return path


class SecureSite(BaseHTTPRequestHandler):
    """The website behind the fake proxy's HTTPS tunnel."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        found = self.path == "/list"
        body = FAKE_PAGE if found else b""
        self.send_response(200 if found else 404)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class FakeServices(BaseHTTPRequestHandler):
    """Stands in for a proxy (GET and CONNECT) and for an AI service (POST requests)."""

    proxied: list[str] = []
    secure_port = 0
    trusted_certificate = ""  # the secure site's certificate (without its key), set when the fake site starts

    def log_message(self, *args):
        pass

    def allowed(self) -> bool:
        token = base64.b64encode(f"{PROXY_USER}:{PROXY_PASSWORD}".encode()).decode()
        return self.headers.get("Proxy-Authorization") == f"Basic {token}"

    def do_CONNECT(self):
        if not self.allowed():
            return self.reply(407, headers=[("Proxy-Authenticate", 'Basic realm="proxy"')])
        self.proxied.append(f"CONNECT {self.path}")
        self.send_response(200, "Connection established")
        self.end_headers()
        self.close_connection = True
        with socket.create_connection(("127.0.0.1", self.secure_port)) as site:
            ends = {self.connection: site, site: self.connection}
            while ready := select.select(list(ends), [], [], 10)[0]:
                for side in ready:
                    try:
                        data = side.recv(65536)
                        if not data:
                            return
                        ends[side].sendall(data)
                    except OSError:
                        return

    def reply(self, status, body=b"", content_type="text/html", headers=()):
        self.send_response(status)
        for name, value in (("Content-Type", content_type), ("Content-Length", str(len(body))), *headers):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            return self.reply(407, headers=[("Proxy-Authenticate", 'Basic realm="proxy"')])
        self.proxied.append(self.path)
        if self.path.endswith("/list"):
            return self.reply(200, FAKE_PAGE)
        return self.reply(404)

    def do_POST(self):
        request = self.rfile.read(int(self.headers["Content-Length"]))
        if b"please-refuse" in request:
            error = {"error": {"message": "API key not valid."}}
            return self.reply(401, json.dumps(error).encode(), "application/json")
        message = {"choices": [{"message": {"content": json.dumps(FAKE_AI_ANSWER)}}]}
        self.reply(200, json.dumps(message).encode(), "application/json")


@pytest.fixture(scope="session")
def fake_services(tmp_path_factory):
    secure = ThreadingHTTPServer(("127.0.0.1", 0), SecureSite)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate(tmp_path_factory.mktemp("tls")))
    secure.socket = context.wrap_socket(secure.socket, server_side=True)
    service = ThreadingHTTPServer(("127.0.0.1", 0), FakeServices)
    FakeServices.secure_port = secure.server_address[1]
    for each in (secure, service):
        threading.Thread(target=each.serve_forever, daemon=True).start()
    yield service.server_address[1]
    service.shutdown()
    secure.shutdown()


@contextmanager
def database(path):
    """A connection to a database file that is committed AND CLOSED when the block ends.

    `with sqlite3.connect(path) as c:` only commits: the connection stays open until it is garbage collected, and a
    connection that is still open when this process reads the database's own files (the file, its -wal and -shm) loses
    its locks - POSIX drops every lock a process holds on a file when that process closes any descriptor of it. The app
    then deletes and recreates the write-ahead log under it and the next read fails with "database disk image is
    malformed" (see TEST_REPORT.md, "SQLite malformed error"). Every test that opens a database an app is using does it here."""
    with closing(sqlite3.connect(path, timeout=30)) as connection:
        with connection:
            yield connection


# Reads the files of a database in a separate process, so that nothing this process holds open can lose its locks.
READ_DATABASE_FILES = ("import glob, sys; sys.stdout.buffer.write(b''.join(open(path, 'rb').read() "
                       "for path in sorted(glob.glob(sys.argv[1] + '*'))))")


class Server:
    def __init__(self, url: str, products: Path, database: Path):
        self.url = url
        self.products = products
        self.database = database
        self.client = httpx.Client(base_url=url, headers={"X-ScrapeDesk": "1"}, timeout=120, trust_env=False)

    def connect(self):
        """The app's database, for a test that sets something up or checks it directly. Always closed afterwards."""
        return database(self.database)

    def stored_bytes(self) -> bytes:
        """Everything on disk that belongs to the database (the file, its write-ahead log and its index), as someone who
        copied the files would see it. Read by another process, never by this one: see `database()`."""
        return subprocess.run([sys.executable, "-c", READ_DATABASE_FILES, str(self.database)], capture_output=True,
                              check=True).stdout

    def run_to_end(self, scraper_id: int, timeout: float = 90) -> dict:
        run_id = self.client.post(f"/api/scrapers/{scraper_id}/run").json()["run_id"]
        deadline = time.time() + timeout
        while time.time() < deadline:
            run = self.client.get(f"/api/runs/{run_id}").json()
            if run["status"] not in ("queued", "running"):
                return run
            time.sleep(0.3)
        raise AssertionError(f"Run {run_id} did not finish")


@pytest.fixture(autouse=True)
def no_connection_left_open_to_the_server_database(request):
    """Reports the test that leaves a connection to the shared server's database open (see `database()`), instead of
    some later test that fails with "database disk image is malformed". Checked where the operating system lists open files."""
    yield
    if "server" not in request.fixturenames:
        return
    path = os.path.realpath(request.getfixturevalue("server").database)
    try:
        held = [Path(entry.path).name for entry in psutil.Process().open_files()
                if os.path.realpath(entry.path.removesuffix(" (deleted)")).startswith(path)]
    except (psutil.Error, OSError):
        return  # this system does not say which files a process has open
    assert not held, ("this test left a connection to the server's database open (" + ", ".join(held) + "). "
                      "Use server.connect() and server.stored_bytes(), which close it.")


@pytest.fixture(scope="session")
def server(tmp_path_factory, fake_services):
    folder = tmp_path_factory.mktemp("scrapedesk")
    products = folder / "products.json"
    shutil.copy(ROOT / "app" / "demo" / "products.json", products)
    port = free_port()
    environment = {**os.environ, "DATA_DIR": str(folder / "data"), "PORT": str(port), "OPEN_BROWSER": "0",
                   "DEMO_PRODUCTS": str(products), "HOST": "127.0.0.1",
                   "PROXY_URL": f"http://{PROXY_USER}:{PROXY_PASSWORD}@127.0.0.1:{fake_services}",
                   "AI_BASE_URL": f"http://127.0.0.1:{fake_services}/v1", "AI_MODEL": "test-model",
                   "AI_PROVIDER": "compatible", "AI_API_KEY": "", "AI_DAILY_REQUESTS": "100",
                   "AI_INPUT_USD_PER_MILLION": "", "AI_OUTPUT_USD_PER_MILLION": "",
                   "CA_BUNDLE": FakeServices.trusted_certificate,  # the fake HTTPS site's own certificate
                   "ALLOWED_HOSTS": "127.0.0.1,localhost"}
    process = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment)
    instance = Server(f"http://127.0.0.1:{port}", products, folder / "data" / "scrapedesk.db")
    for _ in range(100):
        try:
            instance.client.get("/api/meta").raise_for_status()
            break
        except httpx.HTTPError:
            time.sleep(0.2)
    else:
        process.kill()
        raise RuntimeError("The server did not start")
    yield instance
    process.terminate()
    process.wait(timeout=20)
