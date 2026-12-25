"""Load the example scrapers from examples/scrapers into a ScrapeDesk that is running on this computer.

    python scripts/load_examples.py                 the examples that work offline, on the built-in practice site
    python scripts/load_examples.py --all           also the three that need the internet (public practice and open-data sources)
    python scripts/load_examples.py practice-shop   one or more examples by file name, without .json
    python scripts/load_examples.py --list          what there is, without loading anything
    python scripts/load_examples.py --url http://127.0.0.1:8001    a ScrapeDesk that listens on another port

The scrapers are only created. Nothing runs until you press Run in the dashboard. The dashboard has no login, so only
this computer's own address is accepted. An example that is already saved (same name) is left alone.
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples" / "scrapers"
LOCAL = ("127.0.0.1", "localhost", "::1")


def default_url() -> str:
    """The address the last start of ScrapeDesk wrote down, else the usual one."""
    try:
        port = int((ROOT / "data" / "port.txt").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        port = 8000
    return f"http://127.0.0.1:{port}"


def check_local(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if urlsplit(url).scheme != "http" or host not in LOCAL:
        raise SystemExit(f"{url} is not this computer. The dashboard has no login, so only http://127.0.0.1 or "
                         "http://localhost addresses are accepted.")
    return url.rstrip("/")


def available() -> dict[str, Path]:
    return {path.stem: path for path in sorted(EXAMPLES.glob("*.json"))}


def read_example(path: Path) -> tuple[dict, dict]:
    """(what the example is for, the settings to save)."""
    body = json.loads(path.read_text(encoding="utf-8"))
    return body.pop("_example"), body


def fill(value, base: str):
    """Put this ScrapeDesk's own address where an example says {BASE}."""
    if isinstance(value, str):
        return value.replace("{BASE}", base)
    if isinstance(value, list):
        return [fill(item, base) for item in value]
    if isinstance(value, dict):
        return {key: fill(item, base) for key, item in value.items()}
    return value


def load(client: httpx.Client, base: str, names: list[str]) -> list[tuple[str, int | None, str]]:
    """Create the named examples. Returns (name, scraper id or None, what happened) for each."""
    saved = {scraper["config"]["name"]: scraper["id"] for scraper in client.get("/api/scrapers").json()}
    found = available()
    outcome = []
    for name in names:
        info, body = read_example(found[name])
        body = fill(body, base)
        if body["name"] in saved:
            outcome.append((name, saved[body["name"]], "already saved"))
            continue
        answer = client.post("/api/scrapers", json=body)
        if answer.status_code == 201:
            outcome.append((name, answer.json()["id"], "saved"))
        else:
            outcome.append((name, None, f"refused: {answer.text[:300]}"))
    return outcome


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Save the example scrapers in a running ScrapeDesk.")
    parser.add_argument("names", nargs="*", help="example names (file names without .json)")
    parser.add_argument("--all", action="store_true", help="include the examples that need the internet")
    parser.add_argument("--list", action="store_true", help="show the examples and exit")
    parser.add_argument("--url", default=None, help="where ScrapeDesk is listening (this computer only)")
    arguments = parser.parse_args(argv)

    found = available()
    unknown = [name for name in arguments.names if name not in found]
    if unknown:
        print("No such example: " + ", ".join(unknown) + ". Known: " + ", ".join(found), file=sys.stderr)
        return 2
    chosen = arguments.names or [name for name, path in found.items()
                                 if arguments.all or not read_example(path)[0]["needs_internet"]]
    if arguments.list:
        for name, path in found.items():
            info = read_example(path)[0]
            print(f"{name:32} {'needs the internet' if info['needs_internet'] else 'works offline':20} {info['title']}")
        return 0

    base = check_local(arguments.url or default_url())
    try:
        with httpx.Client(base_url=base, headers={"X-ScrapeDesk": "1"}, timeout=30, trust_env=False) as client:
            outcome = load(client, base, chosen)
    except httpx.HTTPError as problem:
        print(f"Could not reach ScrapeDesk at {base}: {problem}. Start it first (start.bat or start.sh).", file=sys.stderr)
        return 1
    for name, identifier, result in outcome:
        print(f"{name:32} {result}" + (f" (scraper {identifier})" if identifier else ""))
    print("Open the dashboard, choose Scrapers, and press Run on the one you want to try.")
    return 0 if all(identifier for _, identifier, _ in outcome) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
