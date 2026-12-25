"""Take the pictures used in README.md and USER_GUIDE.md from a real ScrapeDesk that is started just for this.

    python scripts/make_screenshots.py                    writes docs/screenshots/*.png
    python scripts/make_screenshots.py --out some/folder  somewhere else
    python scripts/make_screenshots.py --list             what the pictures are, without taking any

What it does: starts ScrapeDesk on a free port with a throw-away data folder, saves the practice examples
(examples/scrapers), runs them, opens each page in Chromium and saves a picture of it. Your own data folder and your .env
file are neither read nor changed: every setting that could show something private (proxy, AI key, ...) is blanked for
this copy. Only the built-in practice site is used, so no real website is contacted. Needs the browser that the Browser
mode needs (python -m playwright install chromium).
"""

import argparse
import importlib.util
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "docs" / "screenshots"
DESKTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}
# The examples that make the pages worth looking at, in the order they are run.
RUN = ["practice-shop", "practice-directory-details", "practice-business-listings", "practice-shop-load-more",
       "practice-api-cursor"]

# What each picture shows, the page it opens, how tall the window is, and the clicks to make before the picture is taken.
# A page is the part after the address; "run:<example>" is the page of that example's run.
SHOTS = [
    {"name": "overview", "caption": "Overview: the numbers, the chart of rows collected and the address box that starts everything",
     "page": "#/"},
    {"name": "scrapers", "caption": "Scrapers: the saved scrapers, each with Run, Edit, Duplicate and Delete", "page": "#/scrapers"},
    {"name": "find-data", "caption": "Find data: ScrapeDesk looked at the practice shop and filled in the item selector and the columns",
     "page": "#/new", "height": 1250, "flow": "find_data"},
    {"name": "run-details", "caption": "A finished run of the directory example: rows, pages, engine and the data tabs",
     "page": "run:practice-directory-details", "height": 1150},
    {"name": "run-browser", "caption": "A Browser mode run with the Browser view: the page as the browser last saw it (images are not "
                                      "loaded in this mode, which is why they show as empty boxes)",
     "page": "run:practice-shop-load-more"},
    {"name": "workflow", "caption": "Workflow builder: the whole path of a run as a list of steps, kept in step with the settings "
                                    "(here after Find data was pressed for the practice shop)",
     "page": "#/workflow", "height": 1150, "flow": "workflow"},
    {"name": "businesses", "caption": "Businesses: a finished run combined into a business list, with duplicates and filters counted",
     "page": "#/business", "height": 1740, "flow": "businesses"},
    {"name": "connectors", "caption": "API connectors: starting points for official data sources (nothing is sent until you press Run)",
     "page": "#/connectors"},
    {"name": "imports", "caption": "Data imports: a file uploaded to be read as a table", "page": "#/imports"},
    {"name": "overview-phone", "caption": "The Overview on a phone-sized window", "page": "#/", "phone": True},
]


# Settings that must hold a value (an empty one is an error), set to what they are when nothing is configured.
STANDARD = {"MAX_CONCURRENT_RUNS": "2", "USER_AGENT": "ScrapeDesk/1.0 (student project)", "AI_PROVIDER": "compatible"}


def load_helper(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def private_settings() -> list[str]:
    """Every setting the application reads from the environment or .env that could hold something private or change what a
    page shows. Read from the code, so a setting added later is blanked too."""
    names = set(re.findall(r'(?:getenv|environ\.get)\(\s*"([A-Z0-9_]+)"', (ROOT / "app" / "config.py").read_text(encoding="utf-8")))
    names |= set(re.findall(r'_limit\(\s*"([A-Z0-9_]+)"', (ROOT / "app" / "config.py").read_text(encoding="utf-8")))
    return sorted(names - {"HOST", "PORT", "DATA_DIR", "SECRET_STORE", "ALLOWED_HOSTS", "DEMO_PRODUCTS", *STANDARD})


def server_environment(folder: Path, port: int, inherited: dict[str, str] | None = None) -> dict[str, str]:
    """The settings of the throw-away copy. A setting that is set here, even to nothing, wins over the same setting in the
    project's .env file, so the owner's proxy, AI key and the like never reach this copy or a picture of it."""
    # The allowance that only the automated tests set (addresses on this computer a scraper may load) is not passed on: this copy
    # has to behave as an installed ScrapeDesk does, where only the practice site on its own port is exempt.
    kept = {name: value for name, value in (os.environ if inherited is None else inherited).items()
            if name != "SCRAPEDESK_TEST_ALLOW_LOCAL"}
    return {**kept, **{name: "" for name in private_settings()}, **STANDARD,
            "DATA_DIR": str(folder / "data"), "PORT": str(port), "HOST": "127.0.0.1", "OPEN_BROWSER": "0",
            "SECRET_STORE": "file", "ALLOWED_HOSTS": "127.0.0.1,localhost", "DEMO_PRODUCTS": str(folder / "products.json")}


def start(folder: Path) -> tuple[subprocess.Popen, str]:
    port = free_port()
    shutil.copy(ROOT / "app" / "demo" / "products.json", folder / "products.json")
    environment = server_environment(folder, port)
    process = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=environment,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = f"http://127.0.0.1:{port}"
    with httpx.Client(base_url=base, headers={"X-ScrapeDesk": "1"}, trust_env=False, timeout=5) as probe:
        for _ in range(150):
            if process.poll() is not None:
                raise SystemExit("ScrapeDesk did not start: " + (process.stderr.read() or b"").decode(errors="replace")[-800:])
            try:
                probe.get("/api/meta").raise_for_status()
                return process, base
            except httpx.HTTPError:
                time.sleep(0.2)
    process.terminate()
    raise SystemExit("ScrapeDesk did not answer within 30 seconds.")


def run_examples(client: httpx.Client, base: str, loader) -> dict[str, dict]:
    """Save and run the examples. Returns {example name: {"scraper": id, "run": run record}}."""
    saved = {name: identifier for name, identifier, _ in loader.load(client, base, RUN)}
    runs = {}
    for name, scraper in saved.items():
        run_id = client.post(f"/api/scrapers/{scraper}/run").json()["run_id"]
        deadline = time.time() + 180
        while time.time() < deadline:
            run = client.get(f"/api/runs/{run_id}").json()
            if run["status"] not in ("queued", "running"):
                break
            time.sleep(0.4)
        if run["status"] != "completed":
            raise SystemExit(f"The example {name} ended as {run['status']}, so there is nothing true to take a picture of.")
        runs[name] = {"scraper": scraper, "run": run}
    return runs


def import_a_file(client: httpx.Client) -> None:
    """The practice permit list, uploaded as if the person had chosen it, so the Data imports page has something to show."""
    data = client.get("/demo/data/permits.csv").content
    answer = client.post("/api/files/upload", params={"name": "permits.csv"}, content=data, headers={"Content-Type": "text/csv"})
    answer.raise_for_status()


def find_data(page, runs) -> None:
    """The practice shop's address, then Find data: the page shows what was found."""
    page.get_by_role("button", name="Shop", exact=True).click()
    page.get_by_role("button", name="Find data").click()
    page.get_by_text("Repeating list with").wait_for(timeout=30000)


def businesses(page, runs) -> None:
    """The business-listings run, added as a source, with the permission box ticked and the records previewed."""
    run = runs["practice-business-listings"]["run"]
    page.get_by_label("Source run").select_option(str(run["id"]))
    page.get_by_role("button", name="Add source").click()
    page.get_by_label(re.compile("I have permission")).check()
    page.get_by_role("button", name="Preview records").click()
    page.get_by_role("heading", name=re.compile(r"\d+ of \d+ records kept")).wait_for(timeout=30000)


def workflow(page, runs) -> None:
    """Find data on the practice shop, so the map shows which steps are ready."""
    find_data(page, runs)


FLOWS = {"find_data": find_data, "businesses": businesses, "workflow": workflow}


def take(out: Path, only: list[str] | None = None) -> list[Path]:
    from playwright.sync_api import sync_playwright

    loader = load_helper("load_examples")
    out.mkdir(parents=True, exist_ok=True)
    written = []
    with tempfile.TemporaryDirectory(prefix="scrapedesk-shots-", ignore_cleanup_errors=True) as folder:  # Windows may keep a file busy a moment longer
        process, base = start(Path(folder))
        try:
            with httpx.Client(base_url=base, headers={"X-ScrapeDesk": "1"}, trust_env=False, timeout=60) as client:
                runs = run_examples(client, base, loader)
                import_a_file(client)
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    for shot in SHOTS:
                        if only and shot["name"] not in only:
                            continue
                        where = shot["page"]
                        if where.startswith("run:"):
                            where = f"#/run/{runs[where.removeprefix('run:')]['run']['id']}"
                        size = dict(PHONE if shot.get("phone") else DESKTOP)
                        size["height"] = shot.get("height", size["height"])
                        context = browser.new_context(viewport=size, device_scale_factor=1, color_scheme="light",
                                                      reduced_motion="reduce")
                        try:
                            page = context.new_page()
                            page.goto(base + "/" + where)
                            page.locator("#view h1").first.wait_for(timeout=15000)
                            page.wait_for_load_state("networkidle")
                            if shot.get("flow"):
                                FLOWS[shot["flow"]](page, runs)
                                page.wait_for_load_state("networkidle")
                            page.wait_for_timeout(600)
                            # nothing is being typed in: no box keeps the focus ring, and the picture starts at the top
                            page.evaluate("() => { document.activeElement?.blur(); window.scrollTo(0, 0); }")
                            page.mouse.move(0, 0)    # no button shows its hovered colour
                            target = out / f"{shot['name']}.png"
                            page.screenshot(path=str(target))
                            written.append(target)
                        finally:
                            context.close()
                finally:
                    browser.close()
        finally:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
    return written


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Take the pictures of the dashboard used in the documents.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder for the pictures")
    parser.add_argument("--list", action="store_true", help="show what the pictures are and exit")
    parser.add_argument("only", nargs="*", help="only these pictures (names as listed)")
    arguments = parser.parse_args(argv)
    if arguments.list:
        for shot in SHOTS:
            print(f"{shot['name']:16} {shot['caption']}")
        return 0
    unknown = [name for name in arguments.only if name not in {shot["name"] for shot in SHOTS}]
    if unknown:
        print("No such picture: " + ", ".join(unknown), file=sys.stderr)
        return 2
    for path in take(arguments.out, arguments.only):
        print(f"{path.name:24} {path.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
