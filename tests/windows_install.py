"""Opt-in Windows installation rehearsal. Downloads dependencies and Chromium."""

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows batch launcher")


def launch(folder, env):
    return subprocess.run(["cmd.exe", "/d", "/c", "start.bat"], cwd=folder,
                          input=b"\r\n", env=env, stdout=subprocess.DEVNULL,
                          stderr=subprocess.STDOUT).returncode


def test_python_fallback_and_exit_code(tmp_path):
    shutil.copy(ROOT / "start.bat", tmp_path)
    # A real executable that rejects the launcher's -3 argument.
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32/where.exe", tmp_path / "py.exe")
    (tmp_path / "launch.py").write_text("raise SystemExit(17)\n")
    env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    assert launch(tmp_path, env) == 17


def test_clean_install(tmp_path):
    folder = tmp_path / "ScrapeDesk clean"
    files = subprocess.check_output(["git", "ls-files", "app"], cwd=ROOT, text=True)
    for name in [*files.splitlines(), "start.bat", "launch.py", "requirements.txt", ".env.example"]:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, target)
    shutil.copy(ROOT / "run.py", folder / "startup.py")
    (folder / "run.py").write_text(PROBE)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, DATA_DIR=str(folder / "data"), SECRET_STORE="file",
               HOST="127.0.0.1", PORT=str(port), OPEN_BROWSER="1",
               PLAYWRIGHT_BROWSERS_PATH=str(folder / "browsers"))
    env.pop("SCRAPEDESK_TEST_ALLOW_LOCAL", None)
    assert launch(folder, env) == 0
    assert (folder / "verified").exists()
    assert (folder / ".env").exists()
    assert (folder / ".venv/installed-requirements.txt").exists()


# Intercept the desktop browser handoff and drive the real dashboard in Chromium.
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
