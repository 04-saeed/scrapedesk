"""Set ScrapeDesk up (first time only) and start it. Used by start.bat and start.sh.

Everything shown in the window is also written to data/logs/setup.log, so a
problem can be looked into afterwards without copying text out of the window.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / "installed-requirements.txt"  # written only when setup finished
LOG = ROOT / "data" / "logs" / "setup.log"


def say(text: str, log) -> None:
    print(text, flush=True)
    log.write((text + "\n").encode("utf-8"))
    log.flush()


def run(command: list, log) -> int:
    """Run a command, copying its output to the window and to the log."""
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    process = subprocess.Popen([str(part) for part in command], cwd=ROOT, env=environment,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in iter(process.stdout.readline, b""):
        sys.stdout.buffer.write(line)
        sys.stdout.flush()
        log.write(line)
        log.flush()
    return process.wait()


def setup(log) -> bool:
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    if PYTHON.exists() and STAMP.exists() and STAMP.read_text(encoding="utf-8") == requirements:
        return True
    say("Setting up. This downloads libraries and a browser and takes a few minutes.", log)
    if PYTHON.exists() and run([PYTHON, "-c", "import pip"], log):
        shutil.rmtree(VENV)  # left half-made by an interrupted setup
    if not PYTHON.exists() and run([sys.executable, "-m", "venv", VENV], log):
        return False
    if run([PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"], log):
        return False
    if run([PYTHON, "-m", "playwright", "install", "chromium"], log):
        return False
    STAMP.write_text(requirements, encoding="utf-8")
    return True


def main() -> int:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
    with open(LOG, "wb") as log:
        say(f"ScrapeDesk on Python {sys.version.split()[0]} ({sys.platform})", log)
        try:
            if not setup(log):
                say("\nSetup failed. The details are above and in data/logs/setup.log", log)
                return 1
            return run([PYTHON, "run.py"], log)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
