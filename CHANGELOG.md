# Changelog

All notable changes to ScrapeDesk, newest first. Work in progress is listed under "Unreleased".
Details of what is finished and what is open are in `PROGRESS.md`.

## [Unreleased] - branch `feature/scrapedesk-v2`

### Security, milestone 2A (committed)

Added

- **One safety check for every outgoing request** (`app/netguard.py`). Web addresses must be `http` or `https` and must not contain a user name or password. A host name is looked up and every answer must be a public address: loopback, private, link-local (cloud metadata), shared, multicast, reserved and unspecified addresses are refused, for IPv4 and IPv6, including IPv6 forms that hide an IPv4 address and odd spellings such as `2130706433` or `0x7f.1`. The connection uses the address that was checked, so a name that changes its answer (DNS rebinding) gets nothing. **Every redirect is checked again before it is followed**, and the number of redirects is limited.
- The same check is used by Fast mode, Browser mode, API mode, detail pages of deep scraping, Test, Auto-detect and AI suggestions. Chromium can only reach the network through a small local checking proxy (`app/engine/browserguard.py`), which also covers scripts on the page and WebSockets. A test fails if any other part of the code makes an outgoing request, so the future file import (2F) has to use the approved download function.
- **Size, time and redirect limits** in `.env`: `MAX_RESPONSE_MB` (20), `MAX_DOWNLOAD_MB` (500), `MAX_RUN_MB` (1024), `REQUEST_TIMEOUT` (30 seconds), `MAX_REDIRECTS` (5). Responses are counted while they stream in, so a false `Content-Length` or a compressed "bomb" is cut off.
- **Reliable cleanup of workers and Chromium** (`app/processes.py`). Stopping a run, deleting a scraper, closing ScrapeDesk or force-closing it leaves no worker or browser behind; the next start finds and stops what a killed session left. Only processes ScrapeDesk itself started are touched (found by a private token and the process tree); other browsers and programs are never stopped.
- **Encrypted API keys** (`app/vault.py`). Header and parameter values of API scrapers are encrypted. The key is kept in the operating system's credential store (Windows Credential Manager) or, if there is none, in `data/.secret_key`. Saved values show as `********` and can not be read back; type a new value to replace one. Keys reach a worker over standard input only. `SECRET_STORE=auto|os|file` chooses where the key lives.
- **One-time database upgrade** (`app/migrations.py`, database version 0 to 1): existing plain-text keys are encrypted and removed from settings, run copies, run messages, API row addresses and log files; the database is compacted. Scraped data is not touched. Nothing is changed if the key store can not be used, and the app says why.
- **Shared secret hiding** (`app/redact.py`) for logs, run messages, error responses, Test output and worker output: registered key values in every spelling, the configured proxy and AI keys, and common patterns (`Authorization`, cookies, `api_key=`, `Bearer`, passwords in addresses, AWS / GitHub / Slack / Google keys, JWTs, private-key blocks).
- **Test-only exemption** `SCRAPEDESK_TEST_ALLOW_LOCAL` (a list of `host:port`) so the automated tests can use local servers. It is read for every request, exempts only the listed ports, and `run.py` warns when it is set.
- New dependencies: `psutil==7.2.2`, `keyring==25.7.0`, `cryptography==50.0.1`.
- 339 new automated tests (423 in total).
- `.gitignore` now also excludes `.env.*` (not `.env.example`), key files, `*.pem`, databases and logs wherever they are.

Changed (visible to the user)

- ScrapeDesk can no longer scrape this computer or a private network, and can not scrape its own dashboard or API. The only exceptions are the built-in practice website (`/demo` pages and `/robots.txt` on ScrapeDesk's own port) and the proxy address in `PROXY_URL`.
- Scrapers saved before this change are checked again when they run.
- API header and parameter values are shown as `********` after saving. Leaving the field alone keeps the saved value; typing replaces it. Removing an entry deletes it. Test, Auto-detect and AI suggestions use the saved value of the scraper being edited.
- Request headers are validated: names must be valid, values may not contain line breaks, and headers that control the connection (`Host`, `Content-Length`, `Transfer-Encoding`, `Connection`, `Upgrade`, `TE`, `Trailer`, `Expect`, `Keep-Alive`, `Proxy-Authorization`, `Proxy-Connection`) are refused. Scrapers saved earlier still load.
- Browser mode accepts only `http://` and `https://` proxy addresses; a `socks5://` address is refused with a clear message.
- Error answers of the app list only what is wrong, with secrets hidden, and never repeat what was sent.
- ScrapeDesk now upgrades the database when it starts, before the server opens, and starts a run only after its keys could be unlocked.

Fixed and verified again

- The two fixes of 460c916 (orphaned log file when a running scraper is deleted; schedule drift when runs overlap) were checked against the new code and have extra tests: the logs of finished runs are removed with their scraper, a queued run of a deleted scraper never starts, and a scheduled run uses its saved key.
- Tests no longer write into the real `data/` folder or the real credential store.

Not changed on purpose

- Fast mode still does not check HTTPS certificates (a Scrapy default); Browser mode does. This needs the user's decision (see `PROGRESS.md`).

### Added, committed (earlier)

- **Advanced pagination** (bcad085, milestone 2D): numbered-page links are followed when a page has no "Next" link; a repeated-page guard stops loops; "Load more" buttons are found automatically, and Auto-detect recommends how many times to scroll on infinite-scroll pages. New demo page `/demo/shop-scroll`.
- **Smart Mode** (cdbac13, milestone 2C): the wizard looks at the address once, chooses Fast or Browser mode and explains why. JSON and downloadable files are recognised and reported. A blocked or CAPTCHA page stops the run and never causes a switch of engine.
- **Deep scraping** (e2bdb8f, milestone 2B): a scraper can open each item's own page and merge those fields into the row (one level, same site only). Rows get `source_url` and `scraped_at`. Email and phone field types (phone numbers are normalised with `phonenumbers`). The preview also opens a few detail pages. New demo business directory.
- Dependencies: `phonenumbers==9.0.45`, `jmespath==1.1.0`.

### Fixed, committed (earlier)

- Deleting a scraper while it was running left its log file behind (460c916, milestone 2A).
- A scheduled run that overlapped the previous one pushed the next run time forward and could skip a run (460c916, milestone 2A).

### In progress (milestone 2E, saved as a work-in-progress commit 0768db6 after a PC shutdown on 2026-12-16)

- JSON / API extraction: GET requests, request headers and query parameters, nested JSON read with JMESPath paths, JSON-LD in HTML pages, page / offset / cursor pagination, auto-detect and preview, a "JSON/API" choice in the wizard.
- New files: `app/engine/api_extract.py`, `app/engine/api_spider.py`, `tests/test_api_extract.py`. New demo API endpoints `/demo/api/businesses` and `/demo/api/businesses-cursor`.
- Not done yet: POST requests and request bodies, GraphQL, JSON tree viewer, response status and time, rate-limit waiting, key and token helpers.

### Documentation

- Added `DEVELOPMENT_PLAN.md` (the project roadmap) and `PROGRESS.md` (current state, tests, open problems, next step) during the recovery on 2026-12-16 (747c490). Both updated at the end of 2A. `README.md` got short notes on blocked addresses, saved keys and limits.

## [1.0.0] - 2026-12-16, commit 6eecf77 "ScrapeDesk first version"

First working version, 43 automated tests.

- Dashboard with a scraper wizard: address, auto-detect of tables and lists, fields, preview, save.
- Fast mode (Scrapy) and Browser mode (Playwright / Chromium), scrolling and "Load more".
- Background runs with a queue (2 at a time), live progress, stop button and logs.
- Schedules, and change detection between two runs (added, removed and changed rows).
- Export to CSV, JSON and Excel, with protection against spreadsheet formula injection.
- robots.txt obeyed by default; blocks and CAPTCHAs are reported, never bypassed; no logins.
- Optional AI field suggestions and optional proxy (DataImpulse), both configured in `.env`.
- Built-in demo website used by the tests; Windows and Linux launchers.
