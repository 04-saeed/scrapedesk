"""Basic protections of the local dashboard that are easy to lose by accident.

Each test says in its name what it keeps true. They run against the real application (the `server` fixture) or read the
files of the project; nothing here uses a live website, and none of it was run on Windows unless the test report says so."""

import os
import asyncio
import re
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("peer,expected", [("192.0.2.10", 403), ("127.0.0.1", 200), ("::1", 200)])
def test_direct_asgi_launch_checks_peer_even_with_local_host(monkeypatch, peer, expected):
    from app import config, main
    monkeypatch.setattr(config, "ALLOW_REMOTE", False)

    async def request():
        transport = httpx.ASGITransport(app=main.app, client=(peer, 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            return await client.get("/", headers={"X-Forwarded-For": "127.0.0.1"})

    assert asyncio.run(request()).status_code == expected


def test_the_dashboard_listens_on_this_computer_only_unless_the_owner_says_otherwise():
    source = (ROOT / "app/config.py").read_text(encoding="utf-8")
    assert 'HOST = os.getenv("HOST", "127.0.0.1")' in source
    assert 'os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost")' in source
    assert "0.0.0.0" not in source


def test_a_request_for_any_other_host_name_is_refused(server):
    """The defence against a web page that points its own name at this computer (DNS rebinding)."""
    answer = httpx.get(server.url + "/api/scrapers", headers={"Host": "evil.example"}, trust_env=False)
    assert answer.status_code == 400
    assert httpx.get(server.url + "/api/scrapers", headers={"Host": "localhost"}, trust_env=False).status_code == 200


@pytest.mark.parametrize("method, path", [("POST", "/api/scrapers"), ("PUT", "/api/scrapers/1"), ("DELETE", "/api/scrapers/1"),
                                          ("POST", "/api/runs/1/stop"), ("POST", "/api/files/upload")])
def test_a_change_needs_the_dashboards_own_header(server, method, path):
    """A page on another website cannot add this header, so it cannot start, change or delete anything."""
    with httpx.Client(base_url=server.url, trust_env=False) as plain:
        assert plain.get("/api/scrapers").status_code == 200
        answer = plain.request(method, path, json={})
        assert answer.status_code == 403 and "X-ScrapeDesk" in answer.json()["detail"]


def test_the_page_refuses_inline_scripts_framing_and_other_origins(server):
    answer = httpx.get(server.url + "/", trust_env=False)
    policy = answer.headers["content-security-policy"]
    assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy and "object-src 'none'" in policy
    assert "unsafe-inline" not in policy and "unsafe-eval" not in policy
    assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["referrer-policy"] == "no-referrer"
    assert httpx.get(server.url + "/api/scrapers", trust_env=False).headers["cache-control"] == "no-store"


MARKUP_SINKS = re.compile(r"\.innerHTML\b|\.outerHTML\b|insertAdjacentHTML|document\.write\(|\beval\(|new Function\(|\.srcdoc\b|javascript:")


def test_scraped_text_is_only_ever_put_into_the_page_as_text():
    offenders = []
    for path in sorted((ROOT / "app/static").glob("*.js")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip().startswith(("//", "*", "/*")):
                continue
            if MARKUP_SINKS.search(line.split(" // ", 1)[0]):
                offenders.append(f"{path.name}:{number}: {line.strip()[:100]}")
    assert not offenders, "Text from a scraped page must never be inserted as markup:\n" + "\n".join(offenders)
    html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    assert not re.search(r"\son[a-z]+\s*=", html), "an inline event handler would need 'unsafe-inline'"


REQUIRED_IGNORES = [".env", ".env.*", "!.env.example", "data/", ".venv/", "venv/", "*.db", "*.log", "*.pem", "*.key", "cookies*.json",
                    "storageState*.json", "auth.json", ".auth/", "browser-profiles/", "private/", "backups/", "*.har",
                    "token.json", "credentials*.json", ".secret_key", "datasets/", "downloads/", "exports/", "*.csv", "*.xlsx", "*.jsonl",
                    "*.zip", "*.pfx", "*.sqlite3", "storage_state*.json"]


@pytest.mark.parametrize("line", REQUIRED_IGNORES)
def test_git_is_told_to_leave_secrets_sessions_and_private_data_out(line):
    ignored = [entry.strip() for entry in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()]
    assert line in ignored


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="needs a Git checkout")
def test_git_really_ignores_those_files_and_still_tracks_the_example():
    secret_paths = [".env", ".env.local", "data/scrapedesk.db", "data/logs/run_1.log", "data/uploads/people.csv",
                    ".venv/Scripts/python.exe", "venv/bin/python", "cookies.json", "storageState.json", "auth.json", ".auth/user.json",
                    "browser-profiles/default/Cookies", "private/notes.txt", "site.pem", "site.key", "traffic.har"]
    for path in secret_paths:
        result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        assert result.returncode == 0, f"{path} would be committed"
    assert subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=ROOT).returncode == 1, ".env.example must stay in Git"


@pytest.mark.skipif(not shutil.which("git"), reason="needs Git")
def test_the_ignore_rules_hold_in_a_brand_new_repository(tmp_path):
    """Asks Git itself, in a scratch repository that holds only the project's .gitignore, so it works in any copy."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    shutil.copy(ROOT / ".gitignore", tmp_path / ".gitignore")

    def ignored(path):
        return subprocess.run(["git", "check-ignore", "-q", path], cwd=tmp_path).returncode == 0

    for path in [".env", ".env.local", ".env.production", "data/scrapedesk.db", "data/logs/run_1.log", "data/uploads/people.csv",
                 "data/screens/run_1.jpg", ".venv/Scripts/python.exe", "venv/bin/python", "cookies.json", "storageState.json",
                 "storage_state.json", "auth.json", ".auth/user.json", "browser-profiles/default/Cookies", "private/notes.txt",
                 "site.pem", "site.key", "client.pfx", "traffic.har", "token.json", "credentials.json", "datasets/people.csv",
                 "exports/run_1.xlsx", "downloads/list.zip", "copy.db", "scrapedesk.db-wal", ".secret_key", "backups/2026.db"]:
        assert ignored(path), f"{path} would be committed"
    for path in [".env.example", "app/main.py", "README.md", "requirements.txt", "tests/test_docs.py", "scripts/check_advisories.py"]:
        assert not ignored(path), f"{path} must stay in Git"


def test_the_example_settings_file_holds_no_real_value():
    """Every line is a comment or an empty setting: a copy in Git never carries a key, a login or an address."""
    for number, line in enumerate((ROOT / ".env.example").read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name, _, value = stripped.partition("=")
        assert value == "", f".env.example line {number} sets {name} to a value"
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert not re.search(r"(sk-|AIza|ghp_|xox[bp]-|AKIA)[A-Za-z0-9_\-]{12,}", text), "this looks like a real key"


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "LOCALHOST", "::1", " 127.0.0.1 "])
def test_a_start_on_this_computer_is_allowed_without_a_word(host):
    from app import config
    assert config.bind_check(host, False) == (True, "")


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "", "192.168.1.20", "10.0.0.5", "scrapedesk.example"])
def test_a_start_that_would_put_the_dashboard_on_a_network_is_refused(host):
    from app import config
    allowed, message = config.bind_check(host, False)
    assert not allowed and "no login" in message and "SCRAPEDESK_ALLOW_REMOTE" in message and "127.0.0.1" in message


def test_the_owner_can_choose_a_network_address_on_purpose_and_is_warned_every_time():
    from app import config
    allowed, message = config.bind_check("0.0.0.0", True)
    assert allowed and message.startswith("WARNING") and "no login" in message and "authentication" in message


def test_the_launcher_refuses_a_network_address_before_it_creates_or_starts_anything(tmp_path):
    environment = {**os.environ, "HOST": "0.0.0.0", "SCRAPEDESK_ALLOW_REMOTE": "", "DATA_DIR": str(tmp_path / "data"),
                   "OPEN_BROWSER": "0"}
    finished = subprocess.run([sys.executable, "run.py"], cwd=ROOT, env=environment, capture_output=True, text=True, timeout=90)
    assert finished.returncode != 0
    assert "will not start" in finished.stderr and "no login" in finished.stderr
    assert not (tmp_path / "data").exists()           # no database, folder or port file was made


# ---- nothing secret in the files that would be committed -------------------------------------------------------------------

PRUNE = {".git", ".venv", "venv", "data", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", "private", "datasets",
         "backups", "exports", "downloads", "browser-profiles", "browsers", ".auth"}
TEXT = {".py", ".js", ".html", ".css", ".md", ".txt", ".json", ".toml", ".cfg", ".ini", ".bat", ".sh", ".yml", ".yaml", ".svg", ".example"}
KEY_SHAPE = re.compile(r"\b(sk-|AIza|ghp_|xox[bp]-|AKIA)[A-Za-z0-9_\-]{12,}")
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
LOGIN_IN_ADDRESS = re.compile(r"://([^/\s:@'\"]+):([^/\s@'\"]{3,})@[A-Za-z0-9.-]+")
PLACEHOLDER_WORDS = re.compile(r"^(login|user|username|name|password|pass|pwd|secret|key|token)(__[\w.]+)?$", re.I)


def files_that_would_be_committed():
    """Every text file of the project that Git is not told to ignore. The owner's own .env is never read."""
    for folder, names, files in os.walk(ROOT):
        names[:] = [name for name in names if name not in PRUNE]
        for file in files:
            path = Path(folder) / file
            if file == ".env" or (file.startswith(".env.") and file != ".env.example"):
                continue
            if (path.suffix in TEXT or file in (".gitignore", ".env.example")) and path.stat().st_size < 1_500_000:
                yield path


def secret_shapes(text, allow_logins):
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if KEY_SHAPE.search(line):
            found.append((number, "an API key"))
        if PRIVATE_KEY.search(line):
            found.append((number, "a private key"))
        if not allow_logins:
            for user, password in LOGIN_IN_ADDRESS.findall(line):
                if not (PLACEHOLDER_WORDS.match(user) and PLACEHOLDER_WORDS.match(password)):
                    found.append((number, "a login inside an address"))
    return found


def test_no_project_file_holds_something_shaped_like_a_key_or_a_private_key():
    """Reports the file and line only, never the text. Test files may hold made-up logins; no other file may."""
    problems = []
    for path in files_that_would_be_committed():
        relative = path.relative_to(ROOT).as_posix()
        for number, kind in secret_shapes(path.read_text(encoding="utf-8", errors="replace"), allow_logins=relative.startswith("tests/")):
            problems.append(f"{relative}:{number} looks like {kind}")
    assert not problems, problems


def test_the_secret_scan_notices_what_it_should_and_leaves_placeholders_alone():
    key = "s" + "k-" + "abcdefghijklmnop1234"
    github = "gh" + "p_" + "abcdefghijklmnopqrstuv"
    pem = "-----BEGIN " + "RSA PRIVATE KEY-----"
    assert secret_shapes(f"token = '{key}'", False) == [(1, "an API key")]
    assert secret_shapes(github, True) == [(1, "an API key")]
    assert secret_shapes(pem, True) == [(1, "a private key")]
    assert secret_shapes("http://alice:hunter2@proxy.example:823", False) == [(1, "a login inside an address")]
    assert secret_shapes("http://alice:hunter2@proxy.example:823", True) == []          # made-up logins are allowed in tests
    assert secret_shapes("PROXY_URL=http://LOGIN__cr.jo:PASSWORD@gw.example.com:823", False) == []
    assert secret_shapes("kept as scrapedesk-2F-cloud-backup.tar.gz next to the project", False) == []


def test_the_scan_never_reads_the_owners_own_settings_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("AI_API_KEY=" + "s" + "k-" + "abcdefghijklmnop1234")
    (tmp_path / ".env.local").write_text("x")
    (tmp_path / ".env.example").write_text("# PROXY_URL=")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "notes.txt").write_text("x")
    (tmp_path / "app.py").write_text("x = 1")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert sorted(path.name for path in files_that_would_be_committed()) == [".env.example", "app.py"]


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="needs a Git checkout")
def test_no_file_that_the_ignore_rules_cover_is_tracked_in_git():
    """An ignore rule cannot protect a file Git already tracks. This lists any such file."""
    tracked = subprocess.run(["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
    assert tracked.stdout.split() == [], "tracked although ignored: " + tracked.stdout
