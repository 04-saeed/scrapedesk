"""Opt-in Linux installation rehearsal for start.sh. Downloads Python libraries (and Chromium when asked to).

Run it on purpose:  python -m pytest -q tests/linux_install.py

It is the Linux counterpart of tests/windows_install.py. It says nothing about macOS or Windows. By default it
reuses the Chromium that Playwright already has on the machine; set SCRAPEDESK_FRESH_BROWSER=1 to make it download
a private copy into the temporary folder instead (needs internet access to Playwright's download site)."""

import os
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"), reason="bash launcher for Linux and macOS")

# Intercept the desktop browser handoff and drive the real dashboard in Chromium, as the Windows rehearsal does.
PROBE = """
import sqlite3
from pathlib import Path
import startup
from playwright.sync_api import sync_playwright

def serve(app, host, port, **kwargs):
    global server
    server = startup.uvicorn.Server(startup.uvicorn.Config(app, host=host, port=port, **kwargs))
    server.run()

def verify(url):
    try:
        assert url == f'http://127.0.0.1:{startup.config.PORT}'
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page()
                assert page.goto(url).ok
                page.locator('h1').first.wait_for()
                assert page.request.get(url + '/api/meta').ok
            finally:
                browser.close()
        Path('verified').touch()
    finally:
        server.should_exit = True

startup.webbrowser.open = verify
startup.uvicorn.run = serve
startup.main()
with sqlite3.connect('file:data/scrapedesk.db?mode=ro', uri=True) as db:
    assert db.execute('pragma integrity_check').fetchall() == [('ok',)]
    assert not db.execute('pragma foreign_key_check').fetchall()
"""


def launch(folder, env, timeout=1500):
    """Run start.sh the way a person would; return (exit code, what it printed)."""
    finished = subprocess.run(["bash", "start.sh"], cwd=folder, env=env, stdin=subprocess.DEVNULL, timeout=timeout,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return finished.returncode, finished.stdout


def test_the_exit_code_of_the_launcher_is_passed_on(tmp_path):
    shutil.copy(ROOT / "start.sh", tmp_path)
    (tmp_path / "launch.py").write_text("raise SystemExit(17)\n")
    code, _ = launch(tmp_path, dict(os.environ), timeout=120)
    assert code == 17


def test_a_missing_or_old_python_is_explained_and_nothing_is_started(tmp_path):
    shutil.copy(ROOT / "start.sh", tmp_path)
    (tmp_path / "launch.py").write_text("open('started', 'w').close()\n")
    fake = tmp_path / "bin"
    fake.mkdir()
    old = fake / "python3"
    old.write_text("#!/bin/sh\nexit 1\n")          # answers the version check with "too old"
    old.chmod(0o755)
    code, printed = launch(tmp_path, dict(os.environ, PATH=f"{fake}{os.pathsep}/usr/bin{os.pathsep}/bin"), timeout=120)
    assert code == 1 and "Python 3.11 or newer" in printed
    assert not (tmp_path / "started").exists()


def test_clean_install(tmp_path):
    folder = tmp_path / "ScrapeDesk clean"
    for source in sorted((ROOT / "app").rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts:
            target = folder / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
    for name in ["start.sh", "launch.py", "requirements.txt", ".env.example"]:
        shutil.copy(ROOT / name, folder / name)
    shutil.copy(ROOT / "run.py", folder / "startup.py")
    (folder / "run.py").write_text(PROBE)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, DATA_DIR=str(folder / "data"), SECRET_STORE="file", HOST="127.0.0.1", PORT=str(port),
               OPEN_BROWSER="1")
    for name in ("SCRAPEDESK_TEST_ALLOW_LOCAL", "VIRTUAL_ENV", "PYTHONPATH"):
        env.pop(name, None)                        # nothing from the development environment may leak into the rehearsal
    if os.environ.get("SCRAPEDESK_FRESH_BROWSER") == "1":
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(folder / "browsers")
    code, printed = launch(folder, env)
    log = folder / "data/logs/setup.log"
    detail = f"\n--- what start.sh printed (tail) ---\n{printed[-3000:]}\n--- setup.log (tail) ---\n" + (
        log.read_text(errors='replace')[-3000:] if log.exists() else "(none)")
    assert code == 0, detail
    assert (folder / "verified").exists(), detail
    assert (folder / ".env").exists()
    assert (folder / ".venv/installed-requirements.txt").read_text() == (ROOT / "requirements.txt").read_text()
    assert (folder / ".venv/bin/python").exists()
