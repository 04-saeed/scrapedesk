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
# The dashboard has no login, so it only listens on this computer unless this is set to 1 on purpose.
ALLOW_REMOTE = os.getenv("SCRAPEDESK_ALLOW_REMOTE", "") == "1"
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")


def bind_check(host=None, allow_remote=None):
    """(may start, message): the dashboard has no accounts, so a start that would put it on a network is refused."""
    host = HOST if host is None else host
    allow_remote = ALLOW_REMOTE if allow_remote is None else allow_remote
    if host.strip().lower() in LOOPBACK_HOSTS:
        return True, ""
    if allow_remote:
        return True, (f"WARNING: ScrapeDesk is listening on {host or 'every address'} because SCRAPEDESK_ALLOW_REMOTE=1. "
                      "It has no login: anyone who can reach this port can read your data and start scrapers. "
                      "Put your own authentication and HTTPS in front of it, or set HOST back to 127.0.0.1.")
    return False, (f"ScrapeDesk will not start with HOST={host or '(empty)'}. The dashboard has no login, so it only "
                   "listens on this computer (127.0.0.1). Remove HOST from the .env file, or set it to 127.0.0.1. "
                   "To expose it on purpose, read SECURITY.md and set SCRAPEDESK_ALLOW_REMOTE=1.")

DATA_DIR = Path(os.getenv("DATA_DIR") or ROOT / "data")
DB_PATH = DATA_DIR / "scrapedesk.db"
LOG_DIR = DATA_DIR / "logs"
SCREEN_DIR = DATA_DIR / "screens"  # the latest browser picture of each Browser-mode run (app/engine/snapshot.py)
UPLOAD_DIR = DATA_DIR / "uploads"  # files the person uploaded (kept until they delete them)
CACHE_DIR = DATA_DIR / "cache"  # downloads kept for a short time while a file is being previewed
TEMP_DIR = DATA_DIR / "tmp"  # working space of imports; emptied at start-up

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

# Data files (CSV, Excel, JSON, XML, ZIP, PDF - app/files). Every one of these protects the computer from a file that is
# huge on purpose or by accident:
#   an uploaded file; one file taken out of a ZIP or .gz; how many entries a ZIP may list; how much a file may expand
#   compared with its compressed size; how many rows one import keeps; memory and time one import may use; how many
#   pages of a PDF are read (and how many of them are read with OCR); the biggest JSON document that is read whole.
MAX_UPLOAD_MB = _limit("MAX_UPLOAD_MB", 300, 1, 10240)
MAX_UNPACKED_MB = _limit("MAX_UNPACKED_MB", 1024, 1, 51200)
MAX_ARCHIVE_MEMBERS = int(_limit("MAX_ARCHIVE_MEMBERS", 5000, 1, 100000))
MAX_COMPRESSION_RATIO = int(_limit("MAX_COMPRESSION_RATIO", 250, 10, 100000))
MAX_IMPORT_ROWS = int(_limit("MAX_IMPORT_ROWS", 1_000_000, 1, 50_000_000))
MAX_IMPORT_MEMORY_MB = _limit("MAX_IMPORT_MEMORY_MB", 1536, 256, 65536)
MAX_IMPORT_SECONDS = int(_limit("MAX_IMPORT_SECONDS", 3600, 10, 86400))
MAX_PDF_PAGES = int(_limit("MAX_PDF_PAGES", 500, 1, 20000))
MAX_OCR_PAGES = int(_limit("MAX_OCR_PAGES", 50, 1, 2000))
MAX_JSON_MB = _limit("MAX_JSON_MB", 64, 1, 2048)
# The Changes tab holds both runs in memory to compare them, so it only compares runs up to this many rows:

# Optional OCR for scanned PDFs: the full path of the Tesseract program, if it is not found on its own.
TESSERACT_PATH = os.getenv("TESSERACT_PATH", "").strip().strip('"')

DEFAULT_PHONE_REGIONS = ("JO", "US")


def _phone_regions(raw: str) -> tuple[str, ...]:
    """The countries whose phone numbers are read when they are written without a country code, such as
    "(414) 286-5840" (United States) or "079 123 4567" (Jordan). A comma-separated list of two-letter country
    codes, tried in order. A code the phone library does not know is reported once and skipped."""
    wanted = list(dict.fromkeys(code.strip().upper() for code in raw.split(",") if code.strip()))
    if not wanted:
        return DEFAULT_PHONE_REGIONS
    import phonenumbers  # only needed here, so everything else that imports this file stays light

    known = tuple(code for code in wanted if code in phonenumbers.SUPPORTED_REGIONS)
    for code in wanted:
        if code not in known:
            CONFIG_WARNINGS.append(f"PHONE_REGIONS has {code!r}, which is not a country code ScrapeDesk knows; skipping it.")
    if not known:
        CONFIG_WARNINGS.append(f"PHONE_REGIONS={raw!r} has no usable country code; using {','.join(DEFAULT_PHONE_REGIONS)} instead.")
        return DEFAULT_PHONE_REGIONS
    return known


# A phone number written without a country code is read as a number of these countries, tried in order. A number that
# starts with "+" is read correctly whatever this says. For example PHONE_REGIONS=US if you only scrape American sites.
PHONE_REGIONS = _phone_regions(os.getenv("PHONE_REGIONS", ""))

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
