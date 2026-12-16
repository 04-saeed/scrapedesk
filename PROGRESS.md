# ScrapeDesk - PROGRESS

Last updated: 2026-12-16, at the end of milestone 2A (security). Waiting for the user's approval.

Update this file at the end of every milestone. What each milestone must contain is in `DEVELOPMENT_PLAN.md`.

## 1. Current phase

**Phase 2 - Core scraping engine improvements (in progress).**

Phase 1 (audit and recovery): Milestone 1A is done. Milestone 1B is partly done (section 13 is a verified snapshot; `ARCHITECTURE.md` and `README.md` still describe version 1.0). Phase 1 is closed only when the user approves.

## 2. Current milestone

**2A - Bug fixes and security: finished, waiting for the user's approval.** Nothing of 2E, 2F or Phase 3 was started in this session.

Branch: `feature/scrapedesk-v2`. Nothing on this branch has been pushed to GitHub. The application is local-only (it listens on `127.0.0.1`).

## 3. Features: completed, partly done, remaining

### Phase 2 milestone status

| Milestone | Status | What is true today |
|---|---|---|
| 2A Bug fixes and security | **Done, waiting for approval** | All ten items of the approval message are implemented and tested; the design is in section 15. Both earlier bug fixes were checked again and have extra tests. Not tested: anything that only happens on Windows (section 6), and any live website. |
| 2B Deep scraping | **Mostly done** (e2bdb8f) | Follows one level of detail links, merges detail fields into the listing row, same-site only, visited-URL and loop guards, falls back to the listing row if a detail page fails, preview of detail pages, email and phone field types. Since 2A, every detail request goes through the same network safety check as the first page. **Missing:** more than one level, explicitly authorized external domains, maximum runtime. |
| 2C Smart Mode | **Done for the two web engines** (cdbac13) | Looks at the address once, picks Fast or Browser mode and explains why. Blocks and CAPTCHAs stop the run, they never trigger an engine switch. JSON and downloadable files are recognised and reported only. **Missing:** "recommend an official API", a clear "this is only a homepage / menu / download directory" warning. |
| 2D Advanced pagination | **Mostly done** (bcad085) | Next links, numbered pages, Load more (auto-detected), infinite scroll, repeated-page guard, duplicate rows dropped, page and item limits, live page and item counters. **Not found in the code:** building page addresses from a pattern (for example `?page=2`) or from an offset when the page has no links; a check for disabled "Next" links (the Load-more button is checked). |
| 2E API and JSON | **In progress** (saved as a work-in-progress commit, 0768db6) | Working: GET requests, headers, query parameters, nested JSON through JMESPath paths, JSON-LD in HTML pages, page / offset / cursor pagination, auto-detect and preview, "JSON/API" choice in the wizard. Since 2A: header and parameter values are stored encrypted and never shown again. **Missing:** POST and request bodies, GraphQL, bearer-token / API-key helpers (raw headers only today), visual JSON tree viewer, response status and response time on screen, rate-limit waiting (Retry-After). |
| 2F Files and datasets | **Not started** | No CSV / XLSX / JSON / XML / ZIP / PDF import yet. When it is built, every download must use `netguard.guarded_download`; `tests/test_single_door.py` fails if any other code makes an outgoing request. |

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

- 460c916: the two 2A bug fixes (orphaned log file, schedule drift).
- e2bdb8f: deep scraping (2B), email and phone field types.
- cdbac13: Smart Mode (2C).
- bcad085: advanced pagination (2D).
- 0768db6: work in progress of 2E (API and JSON), saved after the PC shutdown.
- 747c490: `PROGRESS.md`, `CHANGELOG.md`, `DEVELOPMENT_PLAN.md`.
- The 2A security milestone commit (the commit that contains this version of this file: `git log -1 --format=%h -- PROGRESS.md`).

## 4. Modified files

Milestone 2A (security), changed against 747c490:

- **New in `app/`:** `netguard.py` (address rules, safe downloads), `processes.py` (starting and stopping workers and browsers), `vault.py` (encrypted API keys), `redact.py` (secret hiding), `migrations.py` (one-time database upgrade), `engine/guard.py` (Scrapy side of the network check), `engine/browserguard.py` (the checking proxy for Chromium).
- **Changed in `app/`:** `config.py`, `db.py`, `jobs.py`, `main.py`, `models.py`, `engine/spider.py`, `engine/worker.py`, `engine/api_spider.py`, `static/app.js`.
- **Changed elsewhere:** `run.py`, `requirements.txt`, `.env.example`, `.gitignore`, `README.md` (short notes on blocked addresses, saved keys and limits), `PROGRESS.md`, `CHANGELOG.md`.
- **New tests (11 files):** `test_netguard.py`, `test_network_engine.py`, `test_browser_guard.py`, `test_process_cleanup.py`, `test_vault.py`, `test_redact.py`, `test_migrations.py`, `test_secrets_api.py`, `test_secret_flow.py`, `test_secrets_ui.py`, `test_single_door.py`; test helpers `netsupport.py` and `engine_probe.py`.
- **Changed tests:** `conftest.py` (tests use a file key, never the real credential store, and never write into the real `data/` folder), `test_end_to_end.py` (two new tests; no existing test was changed).

Not part of any commit: `_smoke_check.py` (a scratch script in the project folder, to be deleted by the user).

## 5. Database migrations

**First migration: `PRAGMA user_version` 0 -> 1** (`app/migrations.py`). It runs once, when the app starts, before the server opens. It is safe to run again.

- New table `secrets` (`scraper_id`, `slot`, `ciphertext`, `created_at`; removed with its scraper). New table `meta` (`key`, `value`; holds the check value that identifies the right encryption key).
- Plain-text API header and parameter values found in scraper settings and in the copy of the settings stored with every run are encrypted into `secrets` and replaced by the marker `********` in the JSON.
- Plain-text keys are also removed from: run messages, the `source_url` column of API rows (only the configured parameter names are cut out of the address), the log files of the affected scrapers and `last_test.log`. **Scraped data in other columns is never changed.**
- The database file is then compacted (`wal_checkpoint` and `VACUUM`) so old pages do not keep a readable copy. If that cannot finish, it is retried at the next start.
- No plain-text backup is made (it would defeat the purpose). If the credential store cannot be used, the migration stops before changing anything and the app explains why in one sentence.
- Checked on a snapshot copy of the real database (5 scrapers, 5 runs, 142 rows): version 0 -> 1, the two new tables are empty, every scraper, run and row is identical, the logs are unchanged, no key was created because there was nothing to protect.
- Existing scrapers keep working: nothing about their settings changes except the hidden key values.

New dependencies (all pinned in `requirements.txt`): `psutil==7.2.2`, `keyring==25.7.0`, `cryptography==50.0.1`. Windows wheels for Python 3.14 exist on PyPI for `psutil` and `cryptography`; `keyring` is pure Python. The next `start.bat` installs them automatically (it notices that `requirements.txt` changed); this is untested on the PC.

## 6. Test results

All numbers below are from the cloud copy of the project (Linux, Python 3.13), 2026-12-16.

- **Complete suite: 423 tests, 423 passed, 0 failed** (389.9 s, 6 min 29 s, on a 2-core machine).
- The 84 tests that passed before this session are all still there and pass: `test_api_extract` 8, `test_end_to_end` 40 (it now has 42: two were added), `test_engine` 29, `test_spider` 7. The original 43 tests of version 1.0 are among them. No existing test was changed or removed.
- New in 2A: 339 tests (`test_netguard` 142, `test_redact` 42, `test_network_engine` 41, `test_browser_guard` 23, `test_vault` 17, `test_secret_flow` 15, `test_secrets_api` 19, `test_process_cleanup` 13, `test_migrations` 13, `test_single_door` 7, `test_secrets_ui` 5, and 2 in `test_end_to_end`).
- What those tests use: local test servers on the same machine (a test server that plays an attacker, one that plays the private place it wants to reach, a fake DNS), a real headless Chromium (browser guard, process cleanup, the dashboard form), real worker processes, and a real app started as a subprocess (including `kill -9` of the app and the next start). No test visits a real website.
- The two earlier bug fixes: `test_deleting_a_scraper_with_an_active_run_removes_its_log_file` and `test_overlapping_schedule_does_not_drift_or_skip` pass unchanged. Added: logs of finished runs are removed with the scraper; a queued run of a deleted scraper never starts; a scheduled run gets its saved API key.
- Start-up check: the app started from the new code on a snapshot of the real database, upgraded it (section 5), answered `/api/meta` and `/api/stats` (5 scrapers, 5 runs, 142 rows as before), served the dashboard and exported runs 1 to 5 as CSV and run 1 as XLSX. The server I started was stopped afterwards.
- Syntax checks: `python -m compileall`, `node --check app/static/app.js`.
- **Not tested, and the reason:**
  - **Windows.** Windows Credential Manager through `keyring`, process-tree handling with `psutil`, deleting a log file that Windows may still hold open, and `start.bat` installing the new packages could not be run here. They are written to work there, but nobody has seen them work.
  - **Real websites.** The new network rules were exercised only against local servers. Nothing was tried against the real internet in this milestone. The version 1.0 real-site runs (books.toscrape.com, quotes.toscrape.com/js, Wikipedia Jordan companies) were not repeated.
  - **Real DNS.** DNS answers were simulated (fake resolver). The real resolver of the PC was not exercised.

## 7. Known bugs and security gaps

| Problem | Why it matters | Planned fix |
|---|---|---|
| Fast mode (Scrapy) does **not check HTTPS certificates**: Scrapy 2.20 has `DOWNLOAD_VERIFY_CERTIFICATES` off by default, and ScrapeDesk did not change it. Browser mode (Chromium) does check them. Tried on 2026-12-16 against a local server with a self-signed certificate: Fast mode loaded the page, Browser mode refused it (`ERR_CERT_AUTHORITY_INVALID`). | Someone who controls the network could read or alter pages, and could read API keys sent in headers. Switching it on would stop sites with broken certificates from loading in Fast mode. | **User decision** (section 11). |
| `.env` holds `PROXY_URL` (with its password) and `AI_API_KEY` as plain text. The file is ignored by Git, and the values are hidden in logs and errors, but the file itself is readable by anyone who can open the project folder. | Local exposure only. | Phase 5 (credentials and connectors). |
| If the computer has no credential store, the encryption key is kept in `data/.secret_key` next to the database. | Anyone who can read the `data` folder can read both. Weaker than the credential store. The dashboard says which one is in use. | Documented. Use `SECRET_STORE=os` to refuse the file fallback. |
| Copies of the database made **before** 2A (backups, other disks) and free disk space can still contain API keys that were saved in plain text. | The migration cleans the live database only. | The user should replace keys that matter and delete old copies. |
| Browser mode cannot measure HTTPS responses one by one (they travel inside an encrypted tunnel). The size limit applies to plain-HTTP responses, to the rendered page, and to a total per run. | A huge HTTPS file could be received up to the run limit. | Accepted limit; stated in the settings text. |
| NAT64 addresses (`64:ff9b::/96`) are allowed only when the IPv4 address inside is public. IPv6 is checked fully, but IPv4 is preferred. | None known. | None. |
| A run interrupted by closing the app is marked "failed" on the next start. It cannot resume. Rows already saved are kept. | Long runs restart from the beginning. | Phase 4 (job management) |

Closed in 2A (were listed here before): orphaned Chromium processes, redirects not checked, no hostname check, no maximum download size, API keys stored as plain text, incomplete secret redaction.

## 8. Known limitations

- Local, single-user app: it listens on `127.0.0.1` by default. The `HOST` setting can change this; leave it alone.
- Scrapers cannot target this computer or a private network (on purpose). The only exceptions: the built-in practice website (`/demo` and `/robots.txt` on ScrapeDesk's own port) and the proxy address in `PROXY_URL`. Tests have their own explicit exemption (section 15).
- Browser mode accepts only `http://` and `https://` proxy addresses (a `socks5://` address in `PROXY_URL` is refused with a clear message).
- Requests: GET only. Same-site check compares the exact host name. Deep scraping goes one level deep, same site only.
- No logins, no CAPTCHA solving, no paywall bypass (by design).
- No file import yet (2F). JSON and file addresses are detected by Smart Mode but a file address cannot be run.
- `ARCHITECTURE.md` and `README.md` describe version 1.0 only. The app still reports version `1.0.0`.
- GitHub itself was not checked from here (the sandbox has no GitHub access). Whether the repository is public or private is unknown to this file.

## 9. Latest Git commit

The 2A milestone commit on `feature/scrapedesk-v2` (it contains this file; its id is in the completion report and in `git log`).

- `main` and `origin/main` are both at `6eecf77` ("ScrapeDesk first version").
- The branch is ahead of `main` by the commits listed in section 3, and it exists only on the PC.

## 10. Next development action

Waiting for the user's approval of 2A. No work on 2E, 2F or Phase 3 has been done.

1. **User:** read the 2A completion report, start the app once with `start.bat` on the PC (the new packages are installed on that start), and say whether 2A is approved.
2. **Next milestone (plan order): finish 2E** (POST and request bodies, GraphQL, key and token helpers, JSON tree viewer, response status and time, Retry-After), then **2F** (file imports through `guarded_download`).
3. Then stop for the Phase 2 completion report and wait for approval.

## 11. Required user decisions

1. Approve milestone 2A, or ask for changes.
2. Certificate checks in Fast mode (section 7, first row): leave them off as they are, or switch them on and accept that a few sites with broken certificates stop loading. The recommended choice is to switch them on, with a per-scraper "allow a broken certificate" switch for the rare site that needs it. Not changed without approval.
3. Keep the GitHub repository private. The user asked for this "if possible": a repository is made private on GitHub, under Settings, General, Danger Zone, Change visibility. This was not changed and cannot be checked from here.
4. Push to GitHub: nothing is pushed without approval. The user pushes from the PC with `https://04-saeed@github.com/04-saeed/scrapedesk.git`.
5. Delete the scratch file `_smoke_check.py` from the project folder.

## 12. Required external credentials and services

None are required for the current work. The core app runs without paid services.

- Optional: a DataImpulse proxy address (`PROXY_URL` in `.env`); an AI service key or a local Ollama (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` in `.env`).
- API keys for sites that need them are typed into the scraper form (API mode). They are stored encrypted. **Nobody should paste a password or key into the chat.**
- Later phases only: keys for official APIs used by connectors (Phase 5).
- A GitHub sign-in on the PC is needed to push.

## 13. Architecture snapshot (checked against the code, 2026-12-16)

- **Backend:** FastAPI app `app/main.py` with 18 routes under `/api/` (meta, stats, scrapers, runs, run items / changes / log / export, detect, preview, ai-suggest, run, stop). Middleware: state-changing API calls need an `X-ScrapeDesk: 1` header; `nosniff` on every response; Content-Security-Policy on the dashboard page. Error responses pass through the redaction module. Settings come from the environment (`app/config.py`). Data shapes are Pydantic models in `app/models.py`.
- **Frontend:** plain JavaScript single page (`app/static/app.js`, `index.html`, `styles.css`). No build step.
- **Database:** SQLite in `data/scrapedesk.db`, WAL mode, `user_version` 1. Tables: `scrapers` (JSON config, schedule), `runs` (status, counters, copy of the config used), `items` (one JSON row per record, duplicates dropped per run by hash), `secrets` (encrypted API keys per scraper), `meta`.
- **Engines:** Scrapy over HTTP and Scrapy + Playwright for Browser mode (`app/engine/spider.py`); API / JSON engine (`api_spider.py`, `api_extract.py`); field extraction (`extract.py`); auto-detect (`detect.py`); Smart Mode decision (`smart.py`).
- **Network safety:** `app/netguard.py` (rules, resolver, safe download), `app/engine/guard.py` (Scrapy middleware, resolver and size budget), `app/engine/browserguard.py` (Chromium goes through a local checking proxy).
- **Job execution:** a Dispatcher thread (`app/jobs.py`) starts one worker process per run (`python -m app.engine.worker run <run_id>`), at most 2 at a time; `app/processes.py` starts and stops each worker together with its browser. Stop = polite stop of the whole family, then force. On start-up, leftovers of an earlier session are stopped and runs left "queued" or "running" are marked failed.
- **Scheduling:** `schedule_minutes` per scraper and `next_run_at`; due scrapers are queued, and a scraper that is already running is not queued again.
- **Export:** CSV, JSON, XLSX (`app/export.py`) with a formula-injection guard; change detection between runs in `app/compare.py`.
- **AI:** optional OpenAI-compatible selector suggestions (`app/engine/ai.py`); off without a key.
- **Proxy:** optional (`app/engine/proxy.py`, `ProxyMiddleware`); tells proxy errors apart from site errors.
- **Secrets:** `app/vault.py` (encryption, key storage), `app/redact.py` (hiding), `app/migrations.py` (upgrade).

## 14. What this milestone checked, and what it did not

Checked: the full test suite; start-up and exports on a snapshot copy of the real database; that the 5 saved scrapers still load and the data is identical after the upgrade; that Windows wheels exist for the new packages (PyPI metadata); the code paths of every outgoing request (`tests/test_single_door.py`).

Not checked: Windows behaviour; `start.bat` on the PC; any live website; GitHub; a rewrite of `ARCHITECTURE.md`.

## 15. Security model (milestone 2A)

**Network rules (one door).** Every outgoing request is checked by `app/netguard.py` before it is made.
- The address must be `http` or `https`, with no user name or password in it.
- A host name is looked up; **every** answer must be a public address. IPv4 and IPv6 are both checked. Refused: loopback (this computer), private networks (documentation ranges included), link-local (where cloud metadata services live), shared (carrier) space, multicast, reserved and unspecified addresses, and IPv6 forms that hide an IPv4 address (mapped, 6to4, Teredo, NAT64). Odd spellings of an IPv4 address (`2130706433`, `0x7f.1`, `0177.0.0.1`, `127.1`) are read the way browsers read them before the check.
- The connection uses the address that was checked (the lookup is pinned), so a host name cannot answer "public" to the check and "private" to the connection (DNS rebinding).
- Every redirect is checked again before it is followed, and the number of redirects is limited (`MAX_REDIRECTS`, default 5).
- The same checks cover Fast mode, Browser mode (Chromium cannot reach the network except through the local checking proxy, which applies the rules to every request, including page scripts and WebSockets), API mode, detail pages of deep scraping, and the page loads behind Test, Auto-detect and AI suggestions. The AI service address and the proxy address are set by the owner in `.env`; they are not checked (a local Ollama is a normal choice).
- Scrapers saved by an older version are checked again when they run; a bad address stops the run with a plain-language message.
- Exceptions, all explicit: the built-in practice site on ScrapeDesk's own port, only below `/demo` and at `/robots.txt`; the host and port of `PROXY_URL`; and for the tests only, `SCRAPEDESK_TEST_ALLOW_LOCAL`.
- `tests/test_single_door.py` scans the code and fails if anything other than the approved modules makes an outgoing request.

**Limits.** `MAX_RESPONSE_MB` (default 20) for one page or API response, `MAX_DOWNLOAD_MB` (500) for one downloaded file, `MAX_RUN_MB` (1024) for a whole run, `REQUEST_TIMEOUT` (30 s), `MAX_REDIRECTS` (5). Values are checked while the body is streamed in, so a response with a false `Content-Length` or a compressed "bomb" is cut off. Bad values in `.env` are ignored with a warning and the default is used.

**Processes.** Each worker is started with a private token in its environment and recorded in `data/workers/`. Stopping, deleting a scraper, closing the app, or the next start-up stops the worker and everything started under it (Chromium and its helpers), found by the token and by the process tree. A process that merely looks similar, or a reused process id, is never touched. Chromium is started without API keys or proxy settings in its environment.

**Secrets.** Header and parameter values of API scrapers are secrets. They are encrypted (Fernet) with a key kept in the operating system's credential store, or in `data/.secret_key` when there is none (`SECRET_STORE=auto|os|file`). The settings keep only `********`. A worker receives its keys on standard input; they are never written to a file, a command line or the environment. If the key is lost, the app says so and asks for the values again; it never replaces another program's key.

**Redaction.** `app/redact.py` hides registered secret values (in every spelling: raw, percent-encoded, JSON-escaped), configured proxy and AI keys, and common patterns (`Authorization`, cookies, `api_key=...`, `Bearer ...`, passwords in addresses, AWS, GitHub, Slack and Google keys, JWTs, private-key blocks). It is used for logs, run messages, error responses, Test output and worker output. `redact_data` is ready for the diagnostic report of milestone 6F; there is no diagnostic export yet.

**Local testing.** Tests run local servers, so the guard has one explicit test-only exemption: the environment variable `SCRAPEDESK_TEST_ALLOW_LOCAL` (a list of `host:port`). It is read at the moment of each request, only exempts the listed ports, and `run.py` prints a warning on the error stream when it is set. The suite sets it to `127.0.0.1:1` (a port nothing listens on); individual tests add the one server they need. Tests also use `SECRET_STORE=file` and a throw-away data folder, so they never touch the real credential store or the real `data/` folder.
