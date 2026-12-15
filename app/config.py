"""Settings, read from environment variables and the optional .env file."""

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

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

# Optional: a proxy such as DataImpulse, written as http://user:password@host:port
PROXY_URL = os.getenv("PROXY_URL", "").strip()

# Optional: any OpenAI-compatible chat API (a local Ollama server works too)
AI_BASE_URL = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "").strip()


def hide_secrets(text: str) -> str:
    """Remove the proxy password and API key from text that is shown on screen."""
    secrets = [PROXY_URL, AI_API_KEY]
    if PROXY_URL:
        password = urlsplit(PROXY_URL).password or ""
        secrets += [password, unquote(password)]
    for secret in secrets:
        if len(secret) >= 4:  # shorter strings would blank out ordinary words
            text = text.replace(secret, "[hidden]")
    return text
