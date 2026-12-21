"""Settings, read from environment variables and the optional .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
# Host names the server answers to. Protects a local app against DNS rebinding.
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

DATA_DIR = Path(os.getenv("DATA_DIR") or ROOT / "data")
DB_PATH = DATA_DIR / "scrapedesk.db"
LOG_DIR = DATA_DIR / "logs"

MAX_CONCURRENT_RUNS = int(os.getenv("MAX_CONCURRENT_RUNS", "2"))
USER_AGENT = os.getenv("USER_AGENT", "ScrapeDesk/1.0 (student project)")

# Problems found in the settings above and below. run.py prints them at start-up, so a typo in
# .env is noticed instead of silently ignored.
CONFIG_WARNINGS: list[str] = []


def _limit(name: str, default: float, low: float, high: float) -> float:
    """A number from the environment, kept inside sensible bounds. A value that is missing,
    not a number or out of range falls back to the default (and is reported once)."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = float("nan")
    if not low <= value <= high:  # also false for nan
        CONFIG_WARNINGS.append(f"{name}={raw!r} is not a number from {low:g} to {high:g}; using {default:g} instead.")
        return default
    return value


# Size and time limits that protect the computer from huge or endless responses.
# One page or API response, as received (after decompression):
MAX_RESPONSE_MB = _limit("MAX_RESPONSE_MB", 20, 1, 1024)
# A single file downloaded to disk (used by file imports):
MAX_DOWNLOAD_MB = _limit("MAX_DOWNLOAD_MB", 500, 1, 10240)
# Everything one run downloads in total, across all of its requests:
MAX_RUN_MB = _limit("MAX_RUN_MB", 1024, 10, 102400)
# Seconds to wait for one request, and how many redirects to follow:
REQUEST_TIMEOUT = int(_limit("REQUEST_TIMEOUT", 30, 5, 300))
MAX_REDIRECTS = int(_limit("MAX_REDIRECTS", 5, 0, 20))

# When a site says "too many requests" (HTTP 429, or 503 with Retry-After): how many times a request is tried again
# after waiting, and the longest wait ScrapeDesk accepts (a site that asks for more stops the run).
RATE_LIMIT_RETRIES = int(_limit("RATE_LIMIT_RETRIES", 3, 0, 10))
RATE_LIMIT_MAX_WAIT_SECONDS = int(_limit("RATE_LIMIT_MAX_WAIT_SECONDS", 120, 1, 3600))

MAX_RESPONSE_BYTES = int(MAX_RESPONSE_MB * 1024 * 1024)
MAX_DOWNLOAD_BYTES = int(MAX_DOWNLOAD_MB * 1024 * 1024)
MAX_RUN_BYTES = int(MAX_RUN_MB * 1024 * 1024)

# Where the key that encrypts saved API keys lives (see app/vault.py):
#   auto - the operating system's credential store, or a key file if the computer has none (default)
#   os   - the credential store only; saving a key fails if there is none
#   file - always the key file data/.secret_key
SECRET_STORE = os.getenv("SECRET_STORE", "auto").strip().lower() or "auto"
if SECRET_STORE not in ("auto", "os", "file"):
    CONFIG_WARNINGS.append(f"SECRET_STORE={SECRET_STORE!r} is not auto, os or file; using auto instead.")
    SECRET_STORE = "auto"

# HTTPS certificates are always checked (app/tls.py). These two ADD trust that the owner chose; neither
# turns the check off. CA_BUNDLE: a PEM file of extra certificate authorities (for example the one a
# university or company network uses to inspect HTTPS). TRUST_SYSTEM_CERTIFICATES: also trust what the
# operating system trusts.
CA_BUNDLE = os.getenv("CA_BUNDLE", "").strip().strip('"')
TRUST_SYSTEM_CERTIFICATES = os.getenv("TRUST_SYSTEM_CERTIFICATES", "").strip().lower() in ("1", "true", "yes", "on")

# Optional: a proxy such as DataImpulse, written as http://user:password@host:port
PROXY_URL = os.getenv("PROXY_URL", "").strip()
PROXY_FROM_DASHBOARD = False

# Optional: any OpenAI-compatible chat API (a local Ollama server works too)
AI_BASE_URL = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "").strip()
AI_PROVIDER = os.getenv("AI_PROVIDER", "compatible").strip().lower()
AI_DAILY_REQUESTS = int(_limit("AI_DAILY_REQUESTS", 25, 0, 10000))
AI_INPUT_RATE = _limit("AI_INPUT_USD_PER_MILLION", -1, 0, 100000)
AI_OUTPUT_RATE = _limit("AI_OUTPUT_USD_PER_MILLION", -1, 0, 100000)


def hide_secrets(text: str) -> str:
    """Remove the proxy password and API key (and anything else that looks like a secret) from text
    that is shown on screen. The rules live in app/redact.py."""
    from app import redact

    return redact.redact(text)
