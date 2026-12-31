"""The web server: REST API, dashboard files and the demo site.

Routes are plain "def" functions on purpose: FastAPI runs them in a thread pool,
so a slow page test never freezes the rest of the dashboard.
"""

import json
import logging
import re
import sqlite3
import tempfile
from contextlib import asynccontextmanager, closing, suppress
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__, clean, compare, config, db, delivery, export, profiles, redact, vault, workspace
from app import diagnostics, explorer, itemquery, scrapedo
from app.engine.extract import keep_property_card
from app.login import LoginWindow
from app.demo.datafiles import router as demo_data_router
from app.demo.routes import router as demo_router
from app.fsbo_router import router as fsbo_router
from app.engine import ai, api_extract, assistant, details, picker, proxy, smart, snapshot
from app.engine.detect import detect, find_load_more, find_next_button
from app.engine.extract import extract_rows, extract_rows_with_links, looks_like_challenge
from app.files import importer, pdffile, prepare, sniff, store
from app.files.errors import FileProblem
from app.files.limits import Limits
from app.jobs import Dispatcher, FetchError, cache_token, fetch_page, inspect_file
from app.models import AIRequest, DetectRequest, InspectRequest, PageSource, PickerRequest, ScraperConfig

log = logging.getLogger("scrapedesk")
dispatcher = Dispatcher()
login_window = LoginWindow()
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    store.clean_temp()  # what an import left behind if the app closed in the middle of it
    store.leftovers()  # parts of uploads that never finished
    store.clear_cache()
    dispatcher.start()
    yield
    login_window.cancel()
    dispatcher.shutdown()


app = FastAPI(title="ScrapeDesk", version=__version__, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.include_router(demo_router)
app.include_router(fsbo_router)
app.include_router(demo_data_router)


@app.middleware("http")
async def protect(request: Request, call_next):
    # A direct ASGI launch can bypass run.py. Host validation alone cannot
    # establish that the connection came from this machine.
    if not config.ALLOW_REMOTE and (not request.client or request.client.host not in config.LOOPBACK_HOSTS):
        return JSONResponse({"detail": "Local connections only."}, status_code=403)
    # Other websites open in your browser cannot add this header without permission
    # (which we never give), so they can't start or delete your scrapers.
    changes_data = request.method not in ("GET", "HEAD", "OPTIONS")
    if changes_data and request.url.path.startswith("/api/") and request.headers.get("x-scrapedesk") != "1":
        return JSONResponse({"detail": "Missing X-ScrapeDesk header."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.path in ("/", "/index.html"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'")
        response.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith(("/api/", "/demo")):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    """FastAPI's own answer repeats the whole request in "input" - which here can hold an API key.
    Only where the problem is, and what it is, are returned."""
    problems = [{key: value for key, value in problem.items() if key in ("type", "loc", "msg")}
                for problem in error.errors()]
    return JSONResponse({"detail": redact.redact_data(problems)}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def http_problem(request: Request, error: StarletteHTTPException):
    error.detail = redact.redact_data(error.detail)  # whatever put the message together, keys never reach the screen
    return await http_exception_handler(request, error)


def protected(settings: ScraperConfig, scraper_id: int | None = None) -> tuple[dict, dict[str, bytes]]:
    """The settings as they are saved - API keys replaced by the marker - and the encrypted keys."""
    try:
        return vault.protect(settings.model_dump(), scraper_id)
    except vault.VaultError as problem:
        raise HTTPException(422, str(problem)) from problem


def with_saved_keys(source, scraper_id: int | None):
    """`source` with the real values of any saved (hidden) API headers and parameters. Test, Auto-detect and
    AI suggest take the settings as they are on screen, where a saved key is only the marker."""
    try:
        return vault.revealed_copy(source, scraper_id)
    except vault.VaultError as problem:
        raise HTTPException(422, str(problem)) from problem


def require_scraper(scraper_id: int) -> dict:
    scraper = db.get_scraper(scraper_id)
    if not scraper:
        raise HTTPException(404, "Scraper not found")
    return scraper


def require_run(run_id: int) -> dict:
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


def load(source, wait_for: str = "") -> dict:
    try:
        return fetch_page(source, wait_for)
    except FetchError as error:
        raise HTTPException(422, str(error)) from error


SCROLL_PROBE_TIMES = 3  # how many times Smart Mode tries scrolling, to see if it reveals more items


def _best_count(html: str, url: str) -> int:
    found = detect(html, url, limit=1)
    return found[0]["count"] if found else 0


def smart_fetch(source) -> tuple[dict, smart.SmartDecision | None]:
    """Load a page, resolving mode="auto" (Smart Mode) to a concrete engine first.

    An explicit http/browser request is untouched: no probing, no extra fetch.
    A blocked or CAPTCHA'd probe is left blocked - never retried under another engine.
    """
    if source.mode != "auto":
        return load(source), None
    page = load(source.model_copy(update={"mode": "http"}))
    decision = smart.decide(page["status"], page.get("content_type", ""), page["url"], page["html"])
    if decision.classification == "blocked":
        raise HTTPException(422, decision.reason)
    if decision.mode == "browser":
        def probe(scrolls):
            result = load(source.model_copy(update={"mode": "browser", "scroll_times": scrolls}))
            status = result["status"]
            if status == 429:
                raise HTTPException(422, "HTTP 429. Respect Retry-After and reduce your request rate.")
            if status in (401, 403) or looks_like_challenge(result["html"]):
                raise HTTPException(422, "Browser access restricted. Check permissions or use a permitted API or dataset.")
            if status >= 400:
                raise HTTPException(422, f"Browser probe returned HTTP {status}. Check the source before retrying.")
            return result

        page = probe(source.scroll_times)
        if source.scroll_times >= SCROLL_PROBE_TIMES:
            return page, decision
        scrolled = probe(SCROLL_PROBE_TIMES)
        if _best_count(scrolled["html"], scrolled["url"]) > _best_count(page["html"], page["url"]):
            page = scrolled
            decision = smart.SmartDecision(
                "browser", decision.reason + f" This page also loads more as you scroll, so Smart Mode will "
                f"scroll {SCROLL_PROBE_TIMES} times by default - raise it below if you need even more.",
                decision.classification, scroll_times=SCROLL_PROBE_TIMES)
    return page, decision


def next_run_time(settings: ScraperConfig) -> str | None:
    if settings.schedule_once:
        if settings.schedule_once <= db.now():
            raise HTTPException(422, "Choose a future time for the scheduled run.")
        return settings.schedule_once
    return db.now(settings.schedule_minutes) if settings.schedule_minutes else None


STAMPED = ["source_url", "scraped_at"]


def output_columns(cfg: dict, run_id: int | None = None) -> list[str]:
    """The columns a run actually produced: the user's listing fields (or, in API
    mode, the JSON fields), any detail-page fields, then the two fields
    ScrapeDesk stamps on every row. A data file's columns are the ones the person kept - or, if they never chose,
    whatever the first saved row has."""
    if cfg.get("mode") == "file":
        kept = [column["name"] for column in cfg.get("file_columns", []) if column.get("include", True)]
        if not kept and run_id is not None:
            kept = [name for name in (db.first_item(run_id) or {}) if name not in STAMPED]
        return list(dict.fromkeys(kept)) + STAMPED
    own_fields = cfg["fields"] if cfg.get("mode") != "api" else cfg.get("api_fields", [])
    names = [f["name"] for f in own_fields] + [f["name"] for f in cfg.get("detail_fields", [])]
    return list(dict.fromkeys(names)) + STAMPED


# ---------------------------------------------------------------- overview

@app.get("/api/user-guide")
def user_guide():
    return FileResponse(config.ROOT / "USER_GUIDE.md", media_type="text/plain", filename="ScrapeDesk-guide.md")


@app.get("/api/meta")
def meta():
    try:
        configured = bool(proxy.current().url())
    except (ValueError, vault.VaultError):
        configured = False
    return {"version": __version__, "ai_enabled": ai.available(), "proxy_configured": configured,
            "secret_store": vault.store_name(),  # where saved API keys are protected: os, file or none
            "limits": {"upload_mb": config.MAX_UPLOAD_MB, "import_rows": config.MAX_IMPORT_ROWS}}


@app.exception_handler(profiles.ProfileError)
async def profile_error(request, error):
    return JSONResponse({"detail": str(error)}, status_code=422)


@app.get("/api/profiles")
def list_profiles():
    return profiles.profiles()


@app.post("/api/profiles/login")
def open_login(login: profiles.Login):
    return {"ticket": login_window.open(login)}


@app.post("/api/profiles/login/{ticket}/save")
def finish_login(ticket: str):
    return login_window.finish(ticket)


@app.delete("/api/profiles/login/{ticket}", status_code=204)
def cancel_login(ticket: str):
    login_window.cancel(ticket)


@app.delete("/api/profiles/{identity}", status_code=204)
def remove_profile(identity: str):
    profiles.delete(identity)


@app.get("/api/stats")
def stats():
    return db.stats()


# ---------------------------------------------------------------- scrapers

def source_label(settings: dict, file_names: dict[str, str] | None = None) -> str:
    """Where a scraper's data comes from, in words: its address, or the name of the file that was uploaded for it."""
    if settings.get("mode") == "file" and settings.get("file_id"):
        names = file_names if file_names is not None else {f["id"]: f["name"] for f in db.list_files()}
        name = names.get(settings["file_id"])
        return f"Uploaded file: {name}" if name else "An uploaded file that has been removed"
    return settings.get("start_url", "")


def with_source(record: dict | None, file_names: dict[str, str] | None = None) -> dict | None:
    if record:
        record["source_label"] = source_label(record["config"], file_names)
    return record


def require_uploaded_file(settings: ScraperConfig) -> None:
    if settings.mode == "file" and settings.file_id and not db.get_file(settings.file_id):
        raise HTTPException(422, "The uploaded file is no longer there. Upload it again.")


@app.get("/api/scrapers")
def list_scrapers():
    file_names = {f["id"]: f["name"] for f in db.list_files()}
    return [with_source(scraper, file_names) for scraper in db.list_scrapers()]


@app.post("/api/scrapers", status_code=201)
def create_scraper(settings: ScraperConfig):
    require_uploaded_file(settings)
    if settings.profile_id:
        profiles.for_run(settings.profile_id, settings.start_url)
    clean, keys = protected(settings)
    scraper_id = db.create_scraper(clean, next_run_time(settings), keys)
    return db.get_scraper(scraper_id)


@app.get("/api/scrapers/{scraper_id}")
def get_scraper(scraper_id: int):
    return with_source(require_scraper(scraper_id))


@app.put("/api/scrapers/{scraper_id}")
def update_scraper(scraper_id: int, settings: ScraperConfig):
    require_scraper(scraper_id)
    require_uploaded_file(settings)
    if settings.profile_id:
        profiles.for_run(settings.profile_id, settings.start_url)
    clean, keys = protected(settings, scraper_id)
    db.update_scraper(scraper_id, clean, next_run_time(settings), keys)
    return db.get_scraper(scraper_id)


@app.delete("/api/scrapers/{scraper_id}", status_code=204)
def delete_scraper(scraper_id: int):
    require_scraper(scraper_id)
    with dispatcher.lock:
        active = db.active_run(scraper_id)
        if active:
            dispatcher.stop_and_wait(active["id"])
        for run in db.list_runs(scraper_id, limit=100_000):
            # The worker records completion before exiting. Windows still
            # holds its stdout log open until the process actually exits.
            if run["id"] in dispatcher.workers:
                dispatcher.stop_and_wait(run["id"])
            with suppress(OSError):  # Windows keeps a log open while its process is ending
                (config.LOG_DIR / f"run_{run['id']}.log").unlink(missing_ok=True)
            snapshot.forget(run["id"])
        db.delete_scraper(scraper_id)


@app.post("/api/scrapers/{scraper_id}/run", status_code=202)
def run_scraper(scraper_id: int):
    return {"run_id": dispatcher.queue(require_scraper(scraper_id))}


# ---------------------------------------------------------------- building a scraper

def parse_api_data(source, html: str):
    """The JSON to read fields from: the response body, a page's JSON-LD block, or the JSON inside a page's script."""
    try:
        return api_extract.load_data(html, source.api_source, source.api_embedded_selector)
    except api_extract.NoJson as problem:
        raise HTTPException(422, str(problem)) from problem


def api_response(page: dict) -> dict:
    """What the person is shown about the API's answer next to its data: status, time, size and the few
    headers that explain limits, paging and logins."""
    return {"url": page["url"], "status": page["status"], "elapsed_ms": page.get("elapsed_ms"),
            "size": page.get("size", len(page["html"])), "content_type": page.get("content_type", ""),
            "headers": page.get("headers", {})}


def api_secrets(source) -> list[str]:
    return vault.secret_values({"api_headers": source.api_headers, "api_params": source.api_params})


def json_answer(source, page):
    data = parse_api_data(source, page["html"])
    secrets = api_secrets(source)
    answer = {"suggestions": redact.hide_known(api_extract.detect_json(data), secrets), "load_more_selector": "",
              "response": api_response(page),
              "tree": redact.redact_data(api_extract.json_tree(data), secrets)}
    if source.api_source == "embedded":
        answer["embedded_blocks"] = [{key: value for key, value in block.items() if key != "data"}
                                     for block in api_extract.embedded_blocks(page["html"])]
    return answer


@app.post("/api/workflow/test")
def test_workflow(source: DetectRequest):
    if not source.workflow:
        raise HTTPException(422, "Add at least one workflow step.")
    result = load(source)
    if looks_like_challenge(result["html"]):
        raise HTTPException(422, "Verification required. Workflow stopped.")
    return {"completed": len(source.workflow), "status": result["status"],
            "matches": _best_count(result["html"], result["url"])}


@app.post("/api/pick")
def pick_columns(source: PickerRequest):
    if source.mode == "api":
        raise HTTPException(422, "Use the JSON tree to choose API columns.")
    page, decision = smart_fetch(source)
    if decision and decision.mode not in ("http", "browser"):
        raise HTTPException(422, "Use Find data to select the engine for this source.")
    if looks_like_challenge(page["html"]):
        raise HTTPException(422, "Manual verification is required before selecting columns.")
    try:
        sample = picker.snapshot(page["html"], page["url"], source.item_selector)
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from None
    sample["mode"] = decision.mode if decision else source.mode
    return redact.redact_data(sample, api_secrets(source))


@app.post("/api/detect")
def detect_fields(source: DetectRequest, scraper_id: int | None = None):
    source = with_saved_keys(source, scraper_id)
    if source.mode == "api":
        page = load(source)
        answer = json_answer(source, page)
        return assistant.advise(answer, source.wanted, page, "api") if source.wanted.strip() else answer

    page, decision = smart_fetch(source)
    has_page = not decision or decision.classification in ("table", "list", "js_rendered")
    suggestions = detect(page["html"], page["url"]) if has_page else []
    response = {"suggestions": suggestions, "load_more_selector": find_load_more(page["html"]) if has_page else ""}
    if (source.mode == "browser" or decision and decision.mode == "browser") and not response["load_more_selector"]:
        response["next_button_selector"] = find_next_button(page["html"])
    if decision:
        if decision.mode == "api":
            if source.api_method != "GET" or source.api_headers or source.api_params:
                raise HTTPException(422, "Structured data found. Choose JSON/API manually to review the saved request.")
            selected = source.model_copy(update={"api_source": decision.api_source,
                                                 "api_embedded_selector": decision.script})
            response = json_answer(selected, page)
            response["api_source"] = decision.api_source
            response["api_embedded_selector"] = decision.script
        response["engine"] = {"mode": decision.mode, "reason": decision.reason,
                              "classification": decision.classification, "scroll_times": decision.scroll_times}
    if source.wanted.strip():
        return assistant.advise(response, source.wanted, page, decision.mode if decision else source.mode)
    return response


PREVIEW_DETAIL_LIMIT = 3  # how many detail pages "Test on first page" will actually fetch


@app.post("/api/preview")
def preview(settings: ScraperConfig, scraper_id: int | None = None):
    settings = with_saved_keys(settings, scraper_id)
    if settings.mode == "file":
        return preview_file(settings)
    if settings.mode == "api":
        page = load(settings)
        data = parse_api_data(settings, page["html"])
        rows = redact.hide_known(api_extract.extract_rows(data, settings.api_item_path, settings.api_fields),
                                 api_secrets(settings))  # a login the server echoes back is not shown to anyone
        return {"count": len(rows), "rows": rows[:10], "detail_preview_limit": 0, "response": api_response(page)}

    page = load(settings, settings.item_selector)
    link_selector = settings.detail_link_selector if settings.detail_depth else ""
    pairs = extract_rows_with_links(page["html"], page["url"], settings.item_selector, settings.fields, link_selector)
    pairs = [(row, link) for row, link in pairs if keep_property_card(row, settings.property_cards)]
    rows = [row for row, _ in pairs]
    read_details = set()  # the rows whose detail page was really read, the only ones a detail column can be judged on
    if settings.detail_depth and settings.detail_fields:
        origins = details.external_origins(settings.detail_origins)
        visited = {details.clean_link(page["url"])}
        remaining = settings.max_detail_pages or PREVIEW_DETAIL_LIMIT * settings.detail_depth
        for index, (row, detail_url) in enumerate(pairs[:PREVIEW_DETAIL_LIMIT]):
            for level in range(1, settings.detail_depth + 1):
                detail_url = details.clean_link(detail_url)
                if (not remaining or not detail_url or detail_url in visited
                        or not details.permitted(detail_url, settings.start_url, origins)):
                    break
                visited.add(detail_url)
                remaining -= 1
                wait_for = (settings.detail_next_selector if level < settings.detail_depth
                            else settings.detail_fields[0].selector)
                try:
                    result = load(PageSource(start_url=detail_url, mode=settings.mode,
                                             browser=settings.browser,
                                             profile_id=settings.profile_id,
                                             restrict_redirects_to_origin=True,
                                             obey_robots=settings.obey_robots, use_proxy=settings.use_proxy), wait_for)
                except (HTTPException, ValidationError):
                    break
                if (result.get("status", 200) >= 400 or looks_like_challenge(result["html"])
                        or not details.permitted(result["url"], detail_url, set())):
                    break
                visited.add(details.clean_link(result["url"]))
                rows[index], detail_url = details.merge(result["html"], result["url"], rows[index], settings, level)
                read_details.add(index)
    return {"count": len(rows), "rows": rows[:10],
            "detail_preview_limit": PREVIEW_DETAIL_LIMIT if settings.detail_depth else 0,
            **preview_gaps(rows, settings, [rows[index] for index in sorted(read_details)])}


def preview_gaps(rows: list[dict], settings, detailed: list[dict]) -> dict:
    """Which columns came back empty on this page, so that a missing value is explained and not just blank.

    A detail column is judged on the rows whose detail page was read, and on no others."""
    empty, partly = [], []
    for fields, sample in ((settings.fields, rows), (settings.detail_fields, detailed)):
        for field in fields:
            blank = sum(1 for row in sample if not row.get(field.name))
            if sample and blank == len(sample):
                empty.append(field.name)
            elif sample and blank:
                partly.append({"name": field.name, "empty": blank, "of": len(sample)})
    return {"empty_columns": empty, "partly_empty_columns": partly}


def file_options(settings) -> prepare.Options:
    options = prepare.Options.from_settings(settings)
    if options.url:
        options.cache_token = cache_token(options)  # a remote file is downloaded once while the person adjusts settings
    return options


def inspect_or_fail(options: prepare.Options) -> dict:
    try:
        return inspect_file(options)
    except FetchError as error:
        raise HTTPException(422, str(error)) from error


def preview_file(settings: ScraperConfig) -> dict:
    """What a file scraper would keep from the first rows of its file, with the chosen columns, names and filters."""
    answer = inspect_or_fail(file_options(settings))
    if not answer["ok"]:
        raise HTTPException(422, answer["error"]["message"])
    try:
        plan = importer.make_plan([column["name"] for column in answer["columns"]], settings, "", Limits.current())
    except (FileProblem, itemquery.BadCondition) as problem:
        raise HTTPException(422, str(problem)) from problem
    kept = []
    for row in answer["rows"]:
        record = {name: row[position] for position, name in plan.pairs}
        if plan.matches(record):
            kept.append(record)
    return {"count": len(kept), "previewed": len(answer["rows"]), "rows": kept[:10], "detail_preview_limit": 0,
            "file": {"kind": answer["kind"], "name": answer["source"]["name"], "notes": answer["notes"]}}


@app.get("/api/scrapedo/settings")
def scrapedo_settings():
    return scrapedo.settings()


@app.post("/api/scrapedo/settings")
def manage_scrapedo(request: scrapedo.Action):
    return scrapedo.settings(request)


@app.get("/api/proxy/settings")
def proxy_settings():
    try:
        return proxy.public()
    except (ValueError, vault.VaultError) as error:
        raise HTTPException(409, "Cannot unlock proxy settings. Restore the original key.") from error


@app.put("/api/proxy/settings")
def save_proxy(route: proxy.Route):
    try:
        proxy.save(route)
    except vault.VaultError as error:
        raise HTTPException(409, "Could not secure the proxy settings.") from error
    return proxy_settings()


@app.post("/api/proxy/test")
def test_proxy(confirmed: bool = False):
    if not confirmed:
        raise HTTPException(409, "Confirm the connection test first.")
    try:
        return proxy.check_connection()
    except (ValueError, vault.VaultError) as error:
        raise HTTPException(422, "Check the saved proxy settings.") from error


@app.get("/api/ai/settings")
def ai_settings():
    try:
        selected = ai.settings()
    except (vault.VaultError, ValueError) as error:
        raise HTTPException(409, "Cannot unlock AI settings. Restore the original credential store.") from error
    return {**selected.model_dump(exclude={"api_key"}), "has_key": bool(selected.api_key),
            "enabled": selected.ready(), "usage": ai.usage(selected)}


@app.put("/api/ai/settings")
def update_ai_settings(selected: ai.Settings):
    try:
        ai.save_settings(selected)
    except (vault.VaultError, ValueError) as error:
        raise HTTPException(422, "Check the model, key, credential store and provider settings.") from error
    return ai_settings()


def ask_provider(html, wanted, *, test=False):
    try:
        return ai.suggest(html, wanted, test=test)
    except ai.UsageLimit as error:
        raise HTTPException(429, str(error)) from error
    except vault.VaultError as error:
        raise HTTPException(409, "Cannot unlock provider settings.") from error
    except httpx.HTTPStatusError as error:
        raise HTTPException(502, ai.explain_refusal(error.response)) from error
    except (httpx.HTTPError, OSError) as error:
        raise HTTPException(502, "The AI service could not be reached. Check settings and certificate trust.") from error
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise HTTPException(502, "The AI answer was not usable. Try describing the data differently.") from error


@app.post("/api/ai/test")
def ai_test(confirmed: bool = False):
    if not confirmed or not ai.available():
        raise HTTPException(409, "Save the provider settings and confirm this request first.")
    ask_provider("<ul><li>One</li><li>Two</li></ul>", "list items", test=True)
    return ai_settings()


@app.post("/api/ai-suggest")
def ai_suggest(source: AIRequest, scraper_id: int | None = None):
    if source.profile_id:
        raise HTTPException(422, "AI suggestions are unavailable on signed-in pages.")
    if not ai.available():
        raise HTTPException(409, "Configure a provider in AI settings or use local suggestions.")
    source = with_saved_keys(source, scraper_id)
    if source.api_headers or source.api_params or source.api_body or source.workflow or source.mode == "api":
        raise HTTPException(422, "Use local suggestions for authenticated, workflow and API sources.")
    page, decision = smart_fetch(source)
    if decision and decision.mode not in ("http", "browser"):
        raise HTTPException(409, decision.reason)
    if looks_like_challenge(page["html"]):
        raise HTTPException(422, "Verification required. AI suggestions are unavailable.")
    suggestion = ask_provider(page["html"], source.wanted)
    rows = extract_rows(page["html"], page["url"], suggestion.item_selector, suggestion.fields)
    if not rows:
        raise HTTPException(422, "These suggestions matched no rows. Try local detection.")
    return {"mode": decision.mode if decision else source.mode, "suggestions": [{
        "kind": "ai", "item_selector": suggestion.item_selector, "count": len(rows), "rows": rows[:5],
        "fields": [field.model_dump() for field in suggestion.fields]}]}


# ---------------------------------------------------------------- data files

@app.post("/api/files/upload", status_code=201)
async def upload_file(request: Request, name: str = Query(..., min_length=1, max_length=300)):
    """The file is the request body, sent as it is and counted while it arrives: nothing but the limit decides how
    big it may be, and nothing is kept unless all of it arrived."""
    limits = Limits.current()
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limits.upload_bytes:
        raise HTTPException(413, f"The file is bigger than the limit of {limits.upload_bytes // (1024 * 1024)} MB "
                                 "(MAX_UPLOAD_MB in the .env file).")
    upload = store.Upload(name, limits.upload_bytes)
    try:
        async for chunk in request.stream():
            await run_in_threadpool(upload.write, chunk)
        record = await run_in_threadpool(upload.finish)
    except FileProblem as problem:
        upload.abort()
        raise HTTPException(413 if problem.code == "too_large" else 422, problem.message) from problem
    except BaseException:
        upload.abort()
        raise
    try:  # a quick look at what the file is, so a file that can't be used is refused now, not at the first run
        kind = await run_in_threadpool(sniff.sniff, store.path_for(record["id"]), record["name"],
                                       request.headers.get("content-type", ""), limits)
        problem = sniff.UNSUPPORTED.get(kind) or ("This is a web page, not a data file." if kind == "html" else "")
    except FileProblem as error:
        kind, problem = "unknown", error.message
    if problem:
        store.delete(record["id"])  # the person's file, just uploaded for nothing: it is not kept
        raise HTTPException(415, problem)
    return {**record, "kind": kind, "kind_label": sniff.LABELS.get(kind, kind)}


@app.get("/api/files")
def list_files():
    return store.listing()


@app.delete("/api/files/{file_id}", status_code=204)
def delete_file(file_id: str):
    try:
        store.delete(file_id)
    except store.InUse as problem:
        raise HTTPException(409, str(problem)) from problem
    except FileProblem as problem:
        raise HTTPException(404, problem.message) from problem


@app.post("/api/files/inspect")
def inspect_data_file(settings: InspectRequest, scraper_id: int | None = None):
    """What a data file is, which choices it offers (sheets, ZIP members, encoding...), its columns and its first rows."""
    settings = with_saved_keys(settings, scraper_id)
    if settings.file_id and not db.get_file(settings.file_id):
        raise HTTPException(422, "The uploaded file is no longer there. Upload it again.")
    return inspect_or_fail(file_options(settings))


@app.get("/api/files/ocr")
def ocr_status():
    """Whether scanned PDFs can be read here: is Tesseract installed, and in which languages."""
    return pdffile.ocr_status()


# ---------------------------------------------------------------- runs and results

@app.get("/api/runs")
def list_runs(scraper_id: int | None = None, limit: int = Query(100, ge=1, le=500)):
    return db.list_runs(scraper_id, limit)


@app.get("/api/run-index")
def run_index(before: int | None = Query(None, ge=1, le=2**63-1), datasets: bool = False,
              search: str = Query("", max_length=100)):
    rows = db.run_index(before, datasets, search.strip(), 51)
    return {"rows": rows[:50], "more": len(rows) > 50}


@app.get("/api/runs/{run_id}")
def get_run(run_id: int):
    run = with_source(require_run(run_id))
    run["meter"] = db.read_meter(run_id)
    rate = run["config"].get("api_usd_per_1000")
    if rate is not None and run["meter"] and run["meter"].get("api_attempts"):
        run["meter"]["api_estimated_usd"] = run["meter"]["api_attempts"] * rate / 1000
    run["diagnosis"] = diagnostics.guidance(run)
    run["screenshot_at"] = snapshot.taken_at(run_id)
    if run["config"].get("use_proxy"):
        run["proxy_usage"] = proxy.usage(run_id)
    if run["status"] == "running":
        run["resources"] = dispatcher.resources(run_id)
        if run["items"]:
            columns = output_columns(run["config"], run_id)[:-2][:4]
            sample = [{k: str(row.get(k, "")) for k in columns} for row in db.latest_rows(run_id)]
            safe = redact.redact_data(sample, extra=vault.values_for(run["scraper_id"]))
            run["recent"] = [{k: value[:160] for k, value in row.items()} for row in safe]
    return run


@app.get("/api/runs/{run_id}/screenshot")
def run_screenshot(run_id: int):
    """The latest picture the browser took of a Browser-mode run (never of a signed-in run). Local use only."""
    require_run(run_id)
    picture = snapshot.read(run_id)
    if picture is None:
        raise HTTPException(404, "No browser picture was kept for this run.")
    return Response(picture, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.post("/api/runs/{run_id}/retry")
def retry_run(run_id: int, confirmed: bool = False):
    with dispatcher.lock:
        run = require_run(run_id)
        if run["status"] != "failed":
            raise HTTPException(409, "Only failed runs can be retried.")
        cfg = run["config"]
        if (cfg.get("workflow") or cfg.get("api_method") == "POST") and not confirmed:
            raise HTTPException(409, "Confirm permission to repeat the request or workflow.")
        new_id = db.retry_failed(run_id)
        if new_id is None:
            raise HTTPException(409, "Another job is active or settings changed. Review the scraper before starting a new run.")
        return {"run_id": new_id}


@app.post("/api/runs/{run_id}/pause")
def pause_run(run_id: int):
    require_run(run_id)
    if not dispatcher.pause(run_id):
        raise HTTPException(409, "Only queued or running jobs can be paused.")
    return require_run(run_id)


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: int, confirmed: bool = False, profile_id: str | None = None):
    with dispatcher.lock:
        run = require_run(run_id)
        if run["status"] not in db.RESUMABLE:
            raise HTTPException(409, "This run cannot be resumed.")
        cfg = run["config"]
        if (run["status"].startswith("waiting_") or cfg.get("workflow") or cfg.get("api_method") == "POST") and not confirmed:
            raise HTTPException(409, "Confirm that the site permits you to continue before resuming.")
        if profile_id is not None:
            if run["status"] != "waiting_verification" or cfg.get("profile_id"):
                raise HTTPException(409, "Renew the original session in Browser sessions.")
            try:
                ScraperConfig.model_validate({**cfg, "profile_id": profile_id}, context={"stored": True})
            except ValueError:
                raise HTTPException(422, "Session incompatible with this run. Check proxy, robots and detail settings.")
        identity = cfg.get("profile_id") or profile_id
        if identity:
            profiles.for_run(identity, cfg["start_url"])
        elif run["status"] == "waiting_verification":
            raise HTTPException(409, "Save a verified session for this HTTPS site first.")
        if not dispatcher.resume(run_id, profile_id):
            raise HTTPException(409, "Another run is active or this run has changed.")
        return require_run(run_id)


@app.post("/api/runs/{run_id}/stop")
def stop_run(run_id: int):
    require_run(run_id)
    dispatcher.stop(run_id)
    return db.get_run(run_id)


@app.get("/api/runs/{run_id}/items")
def run_items(run_id: int, q: str = "", offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500),
              view: explorer.View = Depends(explorer.options)):
    run = require_run(run_id)
    return view.page(run_id, q, output_columns(run["config"], run_id), offset, limit)


@app.get("/api/runs/{run_id}/completeness")
def run_completeness(run_id: int, q: str = "", view: explorer.View = Depends(explorer.options)):
    return view.completeness(run_id, q, output_columns(require_run(run_id)["config"], run_id))


def comparison_source(run, baseline, field):
    run_id = run["id"]
    if baseline is not None:
        previous = db.get_run(baseline)
        if (not previous or previous["scraper_id"] != run["scraper_id"] or
                previous["status"] != "completed" or baseline >= run_id):
            raise HTTPException(422, "Choose an earlier completed run of this scraper.")
    else:
        previous = db.previous_completed_run(run["scraper_id"], run_id)
    if run["status"] != "completed" or not previous:
        return None
    config = run["config"]
    if config.get("mode") == "file":  # a data file has no field rules: the column the person named, else the first one
        rules = []
        keys = config.get("file_dedupe_keys") or []
        key = config.get("key_field") or (keys[0] if config.get("file_dedupe") == "key" and keys else "")
    else:
        rules = config["api_fields"] if config.get("mode") == "api" else config["fields"]
        key = config.get("key_field") or compare.default_key(rules)
    columns = list(dict.fromkeys(output_columns(run["config"], run_id)[:-2]
                                 + output_columns(previous["config"], previous["id"])[:-2]))
    if not key:
        key = columns[0] if columns else ""
    if field and set(field) - set(columns):
        raise HTTPException(422, "Choose a column from the runs being compared.")
    return previous, key, columns


@app.get("/api/runs/{run_id}/changes")
def run_changes(run_id: int, baseline: int | None = None, field: list[str] | None = Query(None, max_length=80),
                offset: int = Query(0, ge=0, le=2**63-1)):
    run = require_run(run_id)
    source = comparison_source(run, baseline, field)
    if not source:
        return {"previous_run": None}
    previous, key, columns = source
    result = compare.page(db.iter_items(previous["id"]), db.iter_items(run_id), key, columns if not field else field, offset)
    return {"previous_run": previous["id"], "key_field": key,
            "history": db.comparison_history(run["scraper_id"], run_id), "columns": columns,
            **result}


@app.get("/api/runs/{run_id}/log")
def run_log(run_id: int):
    run = require_run(run_id)
    path = config.LOG_DIR / f"run_{run_id}.log"
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    text = redact.redact(text, extra=vault.values_for(run["scraper_id"]))  # again, though the worker hid them already
    return {"log": text[-20_000:]}


@app.post("/api/property/cards")
def property_cards(request: workspace.Cards):
    from urllib.parse import urlsplit
    from cssselect import SelectorError
    from lxml.etree import XPathError

    offline = request.mode == "snapshot"
    try:
        url = urlsplit(request.url)
        if url.scheme not in ("https", "http") or not url.hostname or url.username or url.password:
            raise ValueError
        if offline:
            if not request.html:
                raise ValueError
            html, base = request.html, request.url
        else:
            if request.html:
                raise ValueError
            source = PageSource(start_url=request.url, mode=request.mode, restrict_redirects_to_origin=True)
            result = load(source, request.selector)
            html, base = result["html"], result["url"]
            if result["status"] >= 400 or looks_like_challenge(html):
                raise HTTPException(422, "Source unavailable or verification required. Collection stopped.")
        selector, fields = workspace.card_rules(request, html)
        if len(selector) > 500:
            raise ValueError
        pairs = extract_rows_with_links(html, base, selector, fields)
        if not pairs or not any(row["address"] for row, _ in pairs):
            raise ValueError
    except (ValueError, SelectorError, XPathError):
        raise HTTPException(422, "No matching property addresses. Check URL, card CSS, fields and owner filter.") from None
    mode = "owner" if request.owner_only else "all"
    rows = [row for row, _ in pairs if keep_property_card(row, mode)]
    if offline and not rows:
        raise HTTPException(422, "No cards matched the selected listing label.")
    if offline:
        unique = {}
        for row in rows:
            unique.setdefault(row["listing_id"] or workspace.normalize(row["address"]), row)
        rows = list(unique.values())
        if len(rows) > 1000:
            raise HTTPException(422, "Use a smaller snapshot (up to 1,000 cards).")
    return JSONResponse({"count": len(rows), "rows": redact.redact_data(rows if offline else rows[:5]),
                         "selector": selector, "fields": [f.model_dump() for f in fields]},
                        headers={"Cache-Control": "no-store"})


@app.post("/api/property/listings")
def listing_view(request: workspace.ListingQuery, offset: int = Query(0, ge=0, le=10000),
                 format: str = Query("", pattern="^(csv|xlsx)?$")):
    from app.files.errors import FileProblem
    import csv

    if not request.authorized:
        raise HTTPException(403, "Confirm permission to process this workbook.")
    table = None
    if request.run_id:
        from app.files.tabular import Table

        run = require_run(request.run_id)
        if run["status"] not in ("completed", "partial", "stopped"):
            raise HTTPException(409, "Choose a finished run.")
        fields = output_columns(run["config"], request.run_id)[:-2]
        extras = vault.values_for(run["scraper_id"])
        keys = [k for k in fields if k in ("address", "price", "home_type", "detail_url", "zpid", "listing_id", *workspace.SIGNALS)]
        items = db.iter_items(request.run_id)
        table = Table(keys, ([redact.redact_data(str(row.get(k) or ""), extra=extras) for k in keys]
                             for row in items), close=items.close)
    try:
        result = workspace.listing_report(config.DATA_DIR, request, table, workspace.reviews(request.run_id))
    except (OSError, FileProblem, csv.Error, UnicodeError):
        raise HTTPException(422, "Cannot read the listing workbook or review queue.") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    headers = {"Cache-Control": "no-store"}
    rows = result.pop("rows")
    columns = workspace.LISTING_FIELDS
    if format:
        writer = export.to_csv if format == "csv" else export.to_xlsx
        headers["Content-Disposition"] = f'attachment; filename="property-listings.{format}"'
        return Response(writer(redact.redact_data(rows), columns), media_type=export.MEDIA[format], headers=headers)
    return JSONResponse({**result, "columns": columns, "rows": redact.redact_data(rows[offset:offset + 25])},
                        headers=headers)


@app.post("/api/property/review")
def review_listing(request: workspace.Review):
    from datetime import datetime, timezone

    if request.run_id:
        require_run(request.run_id)
    value = ""
    if request.decision != "Reset":
        source = request.source
        if len(source) < 4 or not re.fullmatch(r"[\w .,#()/-]+", source) or redact.redact(source) != source:
            raise HTTPException(422, "Provide a public source name and reference without links or contact details.")
        value = json.dumps({"decision": request.decision, "source": source,
                            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")})
    db.meta_set(workspace.review_key(request.run_id, request.record), value)
    return {"saved": bool(value)}


@app.get("/api/workspaces/{kind}")
def workspace_sources(kind: workspace.Kind, before: int | None = Query(None, ge=1, le=2**63-1),
                      limit: int = Query(500, ge=1, le=500)):
    with db.connect() as conn:
        rows = conn.execute("SELECT id, items, config FROM runs WHERE items>0 AND "
                            "status IN ('completed','partial','stopped') AND id<? ORDER BY id DESC LIMIT ?",
                            (before or 2**63-1, limit + 1)).fetchall()
    return {"fields": workspace.FIELDS[kind], "more": len(rows) > limit, "sources": [
        {"id": r["id"], "name": cfg["name"], "items": r["items"], "columns": output_columns(cfg, r["id"])[:-2]}
        for r in rows[:limit] for cfg in [json.loads(r["config"])]]}


@app.post("/api/workspaces/{kind}")
def merge_workspace(kind: workspace.Kind, request: workspace.Request, format: export.Format | None = None,
                    crm: workspace.CRM | None = None, offset: int = Query(0, ge=0),
                    limit: int = Query(25, ge=1, le=100)):
    if crm and (kind != "business" or format not in ("csv", "xlsx")):
        raise HTTPException(422, "CRM column names apply to business data exported as CSV or Excel.")
    runs = {source.run_id: require_run(source.run_id) for source in request.sources}
    if any(r["status"] not in ("completed", "partial", "stopped") for r in runs.values()):
        raise HTTPException(409, "Select finished datasets only.")
    try:
        columns = workspace.validate(kind, request, {i: output_columns(r["config"], i)[:-2] for i, r in runs.items()})
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with closing(sqlite3.connect("")) as work:
        counts = workspace.prepare(work, kind, request, runs)
        if format and crm:
            return download(next(iter(runs.values())), workspace.crm_rows(workspace.results(work), crm),
                            workspace.crm_headers(crm), format, f"{kind}-{crm}")
        if format:
            return download(next(iter(runs.values())), workspace.results(work), columns, format, kind)
        return {"columns": columns, "counts": counts, "rows": list(workspace.results(work, limit, offset))}


@app.put("/api/runs/{run_id}/clean/recipe")
def store_recipe(run_id: int, recipe: clean.Recipe, format: export.Format = "csv"):
    run = require_run(run_id)
    owner = run["scraper_id"]
    try:
        recipe.validate_sources(output_columns(run["config"], run_id)[:-2])
        if len(recipe.filters) > 1:
            raise ValueError("The saved editor supports one column filter.")
        token = vault.seal_private(json.dumps({"owner": owner, "format": format, "recipe": recipe.model_dump()}))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except vault.VaultError:
        raise HTTPException(409, "Unlock the credential store before saving a recipe.") from None
    with db.connect(secure=True) as conn:
        if not conn.execute("INSERT OR REPLACE INTO meta(key,value) SELECT ?,? FROM scrapers WHERE id=?",
                            (f"clean-recipe:{owner}", token, owner)).rowcount:
            raise HTTPException(404, "Scraper no longer exists.")
    return {"saved": True}


@app.get("/api/runs/{run_id}/clean/recipe")
def load_recipe(run_id: int):
    run = require_run(run_id)
    owner = run["scraper_id"]
    token = db.meta_get(f"clean-recipe:{owner}")
    if not token:
        raise HTTPException(404, "No cleaning recipe saved for this scraper.")
    try:
        entry = json.loads(vault.decrypt(token))
        if entry["owner"] != owner or entry["format"] not in export.MEDIA:
            raise ValueError
        recipe = clean.Recipe.model_validate(entry["recipe"])
        recipe.validate_sources(output_columns(run["config"], run_id)[:-2])
    except (KeyError, TypeError, ValueError, vault.VaultError):
        raise HTTPException(409, "Check the original credential store and this run’s source columns.") from None
    return {"recipe": recipe.model_dump(), "format": entry["format"]}


@app.delete("/api/runs/{run_id}/clean/recipe")
def forget_recipe(run_id: int):
    owner = require_run(run_id)["scraper_id"]
    with db.connect(secure=True) as conn:
        conn.execute("DELETE FROM meta WHERE key=?", (f"clean-recipe:{owner}",))
    return {"saved": False}


@app.post("/api/runs/{run_id}/clean")
def clean_rows(run_id: int, recipe: clean.Recipe, format: export.Format | None = None,
               offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    run = require_run(run_id)
    if run["status"] in ("running", "queued"):
        raise HTTPException(409, "Pause or finish the run before cleaning.")
    try:
        columns = recipe.validate_sources(output_columns(run["config"], run_id))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with closing(sqlite3.connect("")) as workspace:
        report = clean.prepare(workspace, db.iter_items(run_id), recipe, vault.values_for(run["scraper_id"]))
        if format:
            return download(run, clean.results(workspace, recipe), columns, format, "clean")
        return {**report, "columns": columns, "rows": list(clean.results(workspace, recipe, limit, offset))}


@app.get("/api/runs/{run_id}/diagnostics")
def run_diagnostics(run_id: int):
    report = diagnostics.report(require_run(run_id), db.read_meter(run_id))
    return JSONResponse(report, headers={"Cache-Control": "no-store",
                        "Content-Disposition": f'attachment; filename="diagnostics-{run_id}.json"'})


@app.get("/api/runs/{run_id}/configuration")
def configuration_export(run_id: int):
    run = require_run(run_id)
    rules = export.configuration(run["config"])
    return JSONResponse(redact.redact_data(rules, extra=vault.values_for(run["scraper_id"])),
                        headers={"Content-Disposition": f'attachment; filename="rules-{run_id}.json"',
                                 "Cache-Control": "no-store"})


@app.get("/api/runs/{run_id}/failures")
def failure_export(run_id: int, format: export.Format = "csv"):
    return download(require_run(run_id), db.failed_urls(run_id), ["url", "reason"], format, "failures")


@app.get("/api/runs/{run_id}/changes/export")
def change_export(run_id: int, format: export.Format = "csv", baseline: int | None = None,
                  field: list[str] | None = Query(None, max_length=80)):
    run = require_run(run_id)
    source = comparison_source(run, baseline, field)
    if not source:
        raise HTTPException(422, "Two completed runs are required.")
    previous, key, columns = source
    rows = compare.changed_rows(db.iter_items(previous["id"]), db.iter_items(run_id), key, field or columns)
    return download(run, rows, output_columns(run["config"], run_id), format, "changes")


@app.post("/api/runs/{run_id}/deliver")
def deliver_rows(run_id: int, transfer: delivery.Transfer):
    run = require_run(run_id)
    return delivery.deliver(run, transfer, output_columns(run["config"], run_id))


@app.get("/api/runs/{run_id}/export")
def export_run(run_id: int, format: export.Format = "csv", column: list[str] | None = Query(None, max_length=100),
               q: str = Query("", max_length=500), view: explorer.View = Depends(explorer.options)):
    run = require_run(run_id)
    columns = output_columns(run["config"], run_id)
    rows = view.stream(run_id, q, columns)
    if column:
        if set(column) - set(columns) or len(set(column)) != len(column):
            raise HTTPException(422, "Choose distinct columns from this run.")
        columns = column
    return download(run, rows, columns, format)


def download(run, rows, columns, kind, suffix=""):
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", run["config"]["name"]).strip("-") or "scraper"
    if suffix:
        name += "-" + suffix
    directory = tempfile.TemporaryDirectory(prefix="scrapedesk-export-")

    class Download(FileResponse):
        async def __call__(self, scope, receive, send):
            try:
                await super().__call__(scope, receive, send)
            finally:
                directory.cleanup()

    try:
        path = Path(directory.name) / f"data.{kind}"
        secrets = vault.values_for(run["scraper_id"])
        export.write_file(path, (redact.redact_data(row, extra=secrets) for row in rows), columns, kind)
        return Download(path, filename=f"{name}-run{run['id']}.{kind}", media_type=export.MEDIA[kind],
                        headers={"Cache-Control": "no-store"})
    except BaseException:
        directory.cleanup()
        raise


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
