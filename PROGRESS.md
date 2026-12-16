# ScrapeDesk - PROGRESS

Last updated: 2026-12-16, after recovering from the PC shutdown that interrupted Phase 2.

Update this file at the end of every milestone. What each milestone must contain is in `DEVELOPMENT_PLAN.md`.

## 1. Current phase

**Phase 2 - Core scraping engine improvements (in progress).**

Phase 1 (audit and recovery): Milestone 1A is done (this recovery). Milestone 1B is partly done (section 13 is a verified snapshot; `ARCHITECTURE.md` still describes version 1.0). Phase 1 is closed only when the user approves.

## 2. Current milestone

**2E - API and JSON extraction. In progress, interrupted by the shutdown.** The code is on disk but is **not committed** and not finished (section 3).

Branch: `feature/scrapedesk-v2`. Nothing on this branch has been pushed to GitHub.

## 3. Features: completed, partly done, remaining

### Phase 2 milestone status

| Milestone | Status | What is true today |
|---|---|---|
| 2A Bug fixes and security | **Partly done** | Fixed and committed (460c916): orphaned log file when a running scraper is deleted; schedule skipping/drifting when a run overlaps the next one. Started, not committed: hiding API header/parameter values in logs, rejecting literal private-network IP addresses. **Still open:** orphaned Chromium processes, safe redirect handling, DNS-based private-network check, download size limits, configurable timeouts, full browser cleanup. |
| 2B Deep scraping | **Mostly done** (e2bdb8f) | Follows one level of detail links, merges detail fields into the listing row, same-site only, visited-URL and loop guards, falls back to the listing row if a detail page fails, preview of detail pages, email and phone field types. **Missing:** more than one level, explicitly authorized external domains, maximum runtime. |
| 2C Smart Mode | **Done for the two web engines** (cdbac13) | Looks at the address once, picks Fast or Browser mode and explains why. Blocks and CAPTCHAs stop the run, they never trigger an engine switch. JSON and downloadable files are recognised and reported only. **Missing:** "recommend an official API", a clear "this is only a homepage / menu / download directory" warning. |
| 2D Advanced pagination | **Mostly done** (bcad085) | Next links, numbered pages, Load more (auto-detected), infinite scroll, repeated-page guard, duplicate rows dropped, page and item limits, live page and item counters. **Not found in the code:** building page addresses from a pattern (for example `?page=2`) or from an offset when the page has no links; a check for disabled "Next" links (the Load-more button is checked). |
| 2E API and JSON | **In progress, not committed** | Working: GET requests, headers, query parameters, nested JSON through JMESPath paths, JSON-LD in HTML pages, page / offset / cursor pagination, auto-detect and preview, secrets hidden in logs, "JSON/API" choice in the wizard. **Missing:** POST and request bodies, GraphQL, bearer-token / API-key helpers (raw headers only today), visual JSON tree viewer, response status and response time on screen, rate-limit waiting (Retry-After), safe credential storage. |
| 2F Files and datasets | **Not started** | No CSV / XLSX / JSON / XML / ZIP / PDF import yet. |

Phases 3 to 7 (browser automation, data management, AI / DataImpulse / official APIs, dashboard redesign, final testing and release) are **not started**.

### Completed features (version 1.0, on `main`, commit 6eecf77)

- Dashboard with a scraper wizard: address, auto-detect, fields, preview, save.
- Fast mode (Scrapy over plain HTTP) and Browser mode (Playwright / Chromium), scrolling and "Load more".
- Runs in the background, at most 2 at a time, with live status, stop button, logs.
- Schedules, and change detection between two runs (added, removed and changed rows).
- Export to CSV, JSON and Excel, with protection against spreadsheet formula injection.
- robots.txt obeyed by default; blocks and CAPTCHAs are reported, never bypassed; no logins.
- Optional AI field suggestions (OpenAI-compatible service or Ollama) and optional proxy (DataImpulse), both off unless set in `.env`.
- Built-in demo website for tests, Windows and Linux launchers, 43 automated tests.

### Completed on the branch (committed)

- 460c916: the two 2A bug fixes above.
- e2bdb8f: deep scraping (2B), email and phone field types.
- cdbac13: Smart Mode (2C).
- bcad085: advanced pagination (2D).

## 4. Modified files

Committed on `feature/scrapedesk-v2` (4 commits on top of `main`):

| Commit | Files |
|---|---|
| 460c916 | `app/jobs.py`, `app/main.py`, `tests/test_end_to_end.py` |
| e2bdb8f | `app/compare.py`, `app/db.py`, `app/demo/routes.py`, `app/engine/extract.py`, `app/engine/spider.py`, `app/main.py`, `app/models.py`, `app/static/app.js`, `requirements.txt`, `tests/test_end_to_end.py`, `tests/test_engine.py`, `tests/test_spider.py` (new) |
| cdbac13 | `app/engine/extract.py`, `app/engine/smart.py` (new), `app/engine/spider.py`, `app/main.py`, `app/models.py`, `app/static/app.js`, `tests/test_end_to_end.py`, `tests/test_engine.py` |
| bcad085 | `app/demo/routes.py`, `app/engine/detect.py`, `app/engine/extract.py`, `app/engine/smart.py`, `app/engine/spider.py`, `app/main.py`, `app/static/app.js`, `tests/test_end_to_end.py`, `tests/test_engine.py`, `tests/test_spider.py` |

**Not committed (the interrupted 2E work), found on disk after the shutdown:**

- Modified (10 files, +463 / -86 lines): `app/compare.py`, `app/demo/routes.py`, `app/engine/spider.py`, `app/engine/worker.py`, `app/jobs.py`, `app/main.py`, `app/models.py`, `app/static/app.js`, `app/static/styles.css`, `tests/test_end_to_end.py`.
- New (4 files): `app/engine/api_extract.py`, `app/engine/api_spider.py`, `tests/test_api_extract.py`, and `_smoke_check.py`.
- `_smoke_check.py` is a one-off scratch script (a browser check of the API screen with a fake key). It is not part of the test suite. Delete it or move it before release; do not commit it with the milestone.

Added by this recovery (new files only, nothing else touched): `PROGRESS.md`, `CHANGELOG.md`, `DEVELOPMENT_PLAN.md` (a word-for-word copy of the master prompt).

## 5. Database migrations

None so far.

- Tables are unchanged: `scrapers`, `runs`, `items`.
- New settings (`detail_*`, `api_*`) live inside the `scrapers.config` JSON column and all have defaults. The 5 saved scrapers in the real database all load under the new models (checked on a copy of the database). No user data was changed or removed.
- There is no migration framework (`PRAGMA user_version` is 0). Add one before the first real schema change (Phase 4).

New dependencies (both already in the committed `requirements.txt`): `phonenumbers==9.0.45`, `jmespath==1.1.0`.

## 6. Test results

All numbers below are from this recovery session, 2026-12-16.

- `python -m pytest` on a copy of the recovered files (Linux, Python 3.13): **84 passed in 121.56 s**.
- The original 43 tests are all still there and pass (compared by name with the Phase 1 baseline). The suite now has 76 test functions that run as 84 cases (some are parametrised): `test_api_extract` 8, `test_end_to_end` 40, `test_engine` 29, `test_spider` 7.
- That run used the latest commit **plus** the uncommitted 2E files. I did **not** run the suite on the commit alone.
- The suite was **not** run on the Windows PC after the shutdown.
- Syntax checks passed: `python -m compileall app tests`, `node --check app/static/app.js`. No TODO / FIXME / NotImplemented markers in `app/` or `tests/`.
- Start-up check (cloud copy only): the server started from the recovered files on a copy of the real database. `/api/meta` answered, the dashboard page loaded, the stats matched the real data (5 scrapers, 5 runs, 142 rows), and the CSV, JSON and XLSX exports downloaded. The server I started was stopped afterwards.
- **Mock tests versus real sites:** every automated test runs against ScrapeDesk's built-in demo site and local test servers. No automated test visits a real website.
- **Real-site tests this session:** none. Earlier, with the version 1.0 code on the user's PC: books.toscrape.com (60 rows, Fast mode), quotes.toscrape.com/js (30 rows, Browser mode), Wikipedia list of companies in Jordan (30 rows). The database also holds completed runs for hcad.org and tucsonaz.gov (22 rows between them); their contents were not re-checked.
- **No test exists yet** for: the private-address URL check, API offset pagination, forced-stop cleanup of Chromium.

## 7. Known bugs and security gaps

| Problem | Why it matters | Planned fix |
|---|---|---|
| Stopping a Browser-mode run ends the worker process only; Chromium child processes may stay alive (no process-tree cleanup). Found by reading the code, not reproduced. | Leftover browser processes use memory. | 2A |
| Redirects are not checked. A public page can redirect the scraper to a private address. | Server-side request forgery. | 2A |
| The private-address check only looks at literal IP addresses in the URL, not at what a hostname resolves to. It has no test. | A hostname that points to a private address gets through. | 2A |
| No maximum download size (`DOWNLOAD_MAXSIZE` is not set). | A huge response can fill memory. | 2A |
| API header and parameter values are stored as plain text in the local database (`scrapers.config`, every run's `config` copy) and sent back to the editor. They are hidden in the edit form and redacted from logs and error messages. | Anyone who can read the database file or the local API can read the keys. | 2A / 2E |
| A run interrupted by closing the app is marked "failed" on the next start. It cannot resume. Rows already saved are kept. | Long runs restart from the beginning. | Phase 4 (job management) |

## 8. Known limitations

- Local, single-user app: it listens on `127.0.0.1` by default. The `HOST` setting can change this; leave it alone.
- Requests: GET only. Timeouts are fixed (30 s page download, 30 s browser navigation). Same-site check compares the exact host name.
- Deep scraping goes one level deep, same site only.
- No logins, no CAPTCHA solving, no paywall bypass (by design).
- No file import yet (2F). JSON and file addresses are detected by Smart Mode but a file address cannot be run.
- `ARCHITECTURE.md` and `README.md` describe version 1.0 only. The app still reports version `1.0.0`.
- GitHub's remote state was checked only through local git references. The page fetch returned an outdated cached copy.

## 9. Latest Git commit

`bcad085` - "Advanced pagination: numbered pages, repeat-loop guard, auto-detected load-more/scroll" (2026-12-16 02:56 +0300), on `feature/scrapedesk-v2`.

- `main` and `origin/main` are both at `6eecf77` ("ScrapeDesk first version").
- The branch is 4 commits ahead of `main`. It exists only on the PC.
- The working tree has 10 modified and 4 untracked files that are not committed (section 4).
- Repository health: no `.lock` files, and `git fsck` printed no errors (run on a copy of `.git`).

## 10. Next development action

Waiting for the user's approval. No feature work has been done in this recovery.

1. **User, on the PC:** save the unfinished 2E files in a work-in-progress commit so another shutdown cannot lose them (commands are in the recovery report; do not include `_smoke_check.py`).
2. **Recommended next milestone: finish 2A** (shared request guard for private networks, redirects and hostname lookups; download size limits; configurable timeouts; process-tree cleanup of Chromium; redaction audit). Reason: the rest of 2E (POST, GraphQL, custom headers) lets the scraper send more powerful requests, so the safety layer should come first.
3. Then finish 2E, then 2F.
4. Then stop for the Phase 2 completion report and wait for approval.

## 11. Required user decisions

1. Approve saving the unfinished 2E work in a WIP commit (the user runs the git commands).
2. Choose the next milestone: 2A leftovers (recommended) or finish 2E first.
3. Keep the GitHub repository public, or make it private. It contains no keys, no `.env`, no database, no virtual environment.
4. Optional: link GitHub to the Claude chat so pushes can be done from there. Until then the user pushes from the PC, and nothing is pushed without approval.

## 12. Required external credentials and services

None are required for the current work. The core app runs without paid services.

- Optional, version 1.0 features: a DataImpulse proxy address (`PROXY_URL` in `.env`); an AI service key or a local Ollama (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` in `.env`).
- Later phases only: keys for official APIs used by connectors (Phase 5). The user types them into `.env` on their own PC. Nobody should ever paste a password or key into the chat.
- A GitHub sign-in on the PC is needed to push.

## 13. Architecture snapshot (checked against the code, 2026-12-16)

- **Backend:** FastAPI app `app/main.py` with 18 routes under `/api/` (meta, stats, scrapers, runs, run items / changes / log / export, detect, preview, ai-suggest, run, stop). Middleware: state-changing API calls need an `X-ScrapeDesk: 1` header; `nosniff` on every response; Content-Security-Policy on the dashboard page. Settings come from the environment (`app/config.py`). Data shapes are Pydantic models in `app/models.py`.
- **Frontend:** plain JavaScript single page (`app/static/app.js`, `index.html`, `styles.css`). No build step.
- **Database:** SQLite in `data/scrapedesk.db`, WAL mode. Tables: `scrapers` (JSON config, schedule), `runs` (status, counters, copy of the config used), `items` (one JSON row per record, duplicates dropped per run by hash).
- **Engines:** Scrapy over HTTP and Scrapy + Playwright for Browser mode (`app/engine/spider.py`); API / JSON engine (`api_spider.py`, `api_extract.py`, uncommitted); field extraction (`extract.py`); auto-detect (`detect.py`); Smart Mode decision (`smart.py`).
- **Job execution:** a Dispatcher thread (`app/jobs.py`) starts one worker process per run (`python -m app.engine.worker run <run_id>`), at most 2 at a time. Stop = terminate, then kill. On start-up, runs left "queued" or "running" are marked failed.
- **Scheduling:** `schedule_minutes` per scraper and `next_run_at`; due scrapers are queued, and a scraper that is already running is not queued again.
- **Export:** CSV, JSON, XLSX (`app/export.py`) with a formula-injection guard; change detection between runs in `app/compare.py`.
- **AI:** optional OpenAI-compatible selector suggestions (`app/engine/ai.py`); off without a key.
- **Proxy:** optional (`app/engine/proxy.py`, `ProxyMiddleware`); tells proxy errors apart from site errors.
- **Security protections in place:** robots.txt obeyed by default; blocks and CAPTCHAs reported, never bypassed; localhost binding; the `X-ScrapeDesk` header check; secrets hidden in logs (`hide_secrets`, plus API headers and parameters); formula-injection guard in exports; same-site and visited-URL guards for detail pages. Gaps are listed in section 7.

## 14. What this recovery checked, and what it did not

Checked: Git history, branches, lock files, repository integrity (on a copy); the uncommitted changes; the test suite; start-up and exports on a copy of the real database; that the 5 saved scrapers still load; the audit findings of the master prompt against the current code.

Not checked: start-up on Windows (`start.bat`); any live website; the test suite on the last commit alone; a rewrite of `ARCHITECTURE.md`; what GitHub itself shows.
