# Changelog

All notable changes to ScrapeDesk, newest first. Work in progress is listed under "Unreleased".
Details of what is finished and what is open are in `PROGRESS.md`.

## [Unreleased] - branch `feature/scrapedesk-v2`

- Properties now previews authorized listing pages or saved HTML and
  imports card fields. An optional owner-label filter uses exact matches.

- Added FSBO review with evidence and timestamps, status filters, agent
  exclusion and exports. New RentCast jobs capture agent and office presence
  and MLS metadata without collecting contact fields.

- Properties can save and start US sale listing searches through RentCast.
  Review compatible API results separately from the local Zillow queue.

- Added Scrape.do to General settings with an encrypted token, connection
  testing, remaining monthly credits, available slots and credential removal.

- Added a listing browser to Properties for local FSBO data and compatible
  runs, with review queue matching, location and price filters, and exports.

- Updated the optional enrichment script with a single-address diagnostic,
  explicit provider selection, retryable empty results and verified-only
  cache writes. BatchData now requires explicit selection (batchdata).

- The phone field now reads American numbers written the usual way, such as `(414) 286-5840` or `414-286-5840`.
  Before, numbers without a country code were read only as Jordanian ones, so a page of US listings gave an empty
  phone column unless every number started with `+1`. The new setting `PHONE_REGIONS` (default `JO,US`) lists the
  countries to try, in order; the number that comes first in the text wins, a number with `+` is read the same
  everywhere, and Jordanian numbers are read as before. Tests: `tests/test_phone_regions.py`.
- Pages built from web components (open Shadow DOM, nested several levels) now work in Browser mode. The
  cause was not a timeout: `page.content()` stops at the first shadow root, so the snapshot that detection,
  Smart Mode, the visual sample, previews, Load more, deep scraping and the column selectors all read had no
  cards in it, and a workflow wait needed exactly one match, which failed as soon as a list had many. The
  browser now returns a bounded, inert, flattened copy of every open root (closed roots, frames and
  unslotted content stay unread; pages over 250,000 elements or 250 levels are refused with a message), and
  a wait needs one visible match while clicks and typing still need exactly one. Nothing is patched into the
  page and no protection is bypassed.
- A failed workflow step now says why: nothing matched in time, matches were never visible, or too many
  matched for a click. The generic "Check the selector and timeout" remains for other failures.
- Smart Mode says so when a plain fetch finds only empty web components and switches to Browser mode. A page
  that cannot be read in this moment (it is navigating) falls back to its plain content instead of failing,
  and a disabled or inert Load more button inside a component ends the loop.
- News-style lists: the headline link is no longer chosen by selector length (which picked vote links);
  vote, flag, hide and logout links are skipped, headings and longer link text win, relative links follow
  `<base href>`, and values in the row that follows a record (author, score, comments, age) are matched to
  the requested columns. Requested columns are never cut by the column cap.
- Missing values are explained: the review says which requested columns were not found in the sample and
  why nothing was guessed, which columns are empty for some records ("empty in k of n"), and the first-page
  preview shows the same hints. `/api/preview` returns `empty_columns` and `partly_empty_columns` for it.
- Practice page `/demo/components` (and `?delay=`, `?paging=next`, a detail page per dataset, a closed
  component that is not read) and the tests `test_component_pages.py`, `test_adjacent_rows.py`,
  `test_components.py`. An opt-in live check, `tests/live_shadow.py`, follows each site's crawl delay (60 s
  for data.wake.gov), loads one page and opens no dataset pages.

- Kept probe TLS caches and browser test images inside disposable folders.
  A new HTTPS test verifies the child process uses the intended folder.

- Verified 1,896 Windows regression checks and the clean installation.
  Recorded 19 live cases including USDA demo authentication, one service
  failure and one site-policy skip in LIVE_RESULTS.md.

- Integrated the verified update for 528f7e7. Fixed Windows scan fixtures,
  ZIP member validation, missing OCR status fields and monitor synchronization.
- Checked HTTP peer addresses and file redirect permissions. Added live
  coverage for tables, Load More, CSV, ZIP, PDF and NYC classifications.

- `FINAL_REPORT.md`, the delivery report the authorization asks for: it says that the project is not complete, lists what is open and why, points to each item of the delivery list and shows the checklist counts. `test_the_final_report_quotes_the_checklist_counts_as_they_are` fails when the counts and CHECKLIST.md disagree, and `test_every_section_the_checklist_points_to_exists_in_the_document_it_names` fails when a note in the checklist cites a section that is not there.

- Changed a test, not the application: `test_summary_and_next_describe_the_state` assumed that no milestone before 2F was In progress, which stopped being true as the checklist was brought up to date. It now builds the state it needs in its own copy and also checks that the earlier milestone is named first and that work under way comes before work not started.

- Installation notes: a backup of the database does not include `data/uploads` (data files) or `data/screens` (the latest Browser view picture of each run); both are plain files in the data folder. `DATABASE_SCHEMA.md` describes where the pictures are kept.

- Example scrapers: `examples/` holds eleven ready-made scrapers (eight for the built-in practice site, three for public real sources) and `scripts/load_examples.py` saves them in a running ScrapeDesk. The loader accepts only addresses on this computer and runs nothing. Tests check that every file is a valid scraper, that the real-site examples keep robots.txt on and wait at least two seconds, that none holds a real secret, and that each offline example gives the rows and pages it promises.

- A demonstration script, `DEMO_WORKFLOWS.md`, with ten scenes and a table of the numbers each should give, and ten screenshots in `docs/screenshots` taken from the running dashboard by `scripts/make_screenshots.py`. The tool starts its own throw-away copy with every private setting blanked, so the owner's `.env` and data never appear in a picture. Tests re-run the scenes, compare the script's numbers with the examples and check the pictures. Linux and Chromium only.

- Fixed: the Workflow builder opened scrolled down past the map of steps, because focusing the address box scrolled it into view. The box still has the keyboard focus, and the page now opens at the map. A test fails without the fix.

- ARCHITECTURE.md describes the system as it is: modules grouped by job (server and storage, safety, collecting, after the run, dashboard), the data-file and API engines, the network guard, the dashboard's structure, and the security, testing and limitation sections brought up to date. A test fails when a module of `app/` or `app/engine/` is not named in it.

- The launcher refuses to start when `HOST` is a network address (anything but 127.0.0.1, ::1 or localhost), because the dashboard has no login. It stops before creating a database or a port file. `SCRAPEDESK_ALLOW_REMOTE=1` opts in and prints a warning at each start. A server started by hand with `uvicorn --host 0.0.0.0` is not covered; the documents say so.

- `.gitignore` also covers `venv/`, datasets, downloads, exports and the common data and key file types. Tests check that the rules work in a brand-new repository, that no tracked file is one the rules cover, and that no file that would be committed holds something shaped like a key, a private key or a login written into an address.

- `tests/linux_install.py` (opt-in): installs a copy of the project in an empty folder with `start.sh`, a new virtual environment and the pinned requirements, opens the dashboard in Chromium and checks the database. Run once on Ubuntu 24.04 with Python 3.14.6, reusing an installed browser.

- A **Data imports** page lists uploaded files and starts a new scraper from one. Guided setup and New scraper accept a data file, and a Data-file run shows as its own engine in the history.

- Browser-mode runs keep a small picture of the page they last loaded and show it as a **Browser view** on the run page (`GET /api/runs/{id}/screenshot`, kept in `data/screens/`, replaced at most every two seconds, deleted with the scraper). Runs that use a saved sign-in session never take one.

- A page parameter can count by position as well as by page number: **Page parameter step** (`html_page_step`) says how far the value moves each page, so `?offset=0`, `?offset=6`, `?offset=12` works. A step other than 1 needs the parameter. Practice page: `/demo/shop-offset`.

- The Workflow builder shows a **Workflow map**: every stage of a run in order, each Ready, Missing, Off or After the run, with a button to the setting, kept in step with the form.

- Scroll steps wait until the page has stopped loading and growing before they scroll and before the next step, so a list that is still being drawn is not cut short.

- When a page is only a menu or an index of links, the advice says so and asks for the page that lists the items, instead of the generic "no repeated records".

- Business data can be exported under a CRM's column names (`crm=generic|hubspot` on the workspace download): the generic profile, or HubSpot's company property names. It applies to business data as CSV or Excel, never guesses a value and leaves HubSpot's industry and category out. Nothing is sent to a CRM.

- Shareable diagnostics explain data-file problems in fixed words (a web page instead of a file, a password-protected file, scans that need OCR, a file refused as unsafe, a size limit, an unsupported kind, a column that went missing) without repeating the file's name or address. The "restricted" advice now also suggests another authorized source.

- The Browser sessions list names each state in plain words (Active, Expired, Authentication required, Permission denied, Key unavailable) with a legend and a tooltip saying what to do.

- Practice page `/demo/places` lists businesses with every contact column and some of them missing, for the business fields and the Businesses page. The tests for it, for URL normalization, for evasion code (none may appear), for the real-site test report and for the Data imports page are new.

- The opt-in benchmark (`tests/benchmark_workflows.py`) also times data-file imports: one trial each of a 50,000-row CSV, a 50,000-row JSON file and a 20,000-row Excel file through the real upload, worker and database (Linux; results in TEST_REPORT.md).

- Data file mode (milestone 2F), a fourth way to load data next to Fast, Browser and JSON / API. Upload a CSV, TSV, Excel workbook, JSON, JSON Lines, GeoJSON, XML, ZIP, `.gz` or PDF (text lines or tables), or give the address of a file on the web. The screen shows what is in the file before saving, with guesses for encoding, separator, header row, sheet, ZIP member and PDF pages that can be changed, and lets you keep, rename and reorder columns, set up to ten row filters and a duplicate rule, and test on the first rows. Pages of download links and `schema.org/Dataset` descriptions list the files they point to instead of being scraped. Scanned PDFs can be read with the optional Tesseract program. Hostile files (ZIP bombs, path tricks, XML entity bombs, password-protected files, formulas) are refused or neutralised, uploads and downloads are cut off at `MAX_UPLOAD_MB` / `MAX_DOWNLOAD_MB` while they arrive, and an import runs in its own process with memory and time limits. New table `files` for uploads, a practice open-data portal at `/demo/data`, and new `.env` settings (`MAX_UPLOAD_MB`, `MAX_UNPACKED_MB`, `MAX_ARCHIVE_MEMBERS`, `MAX_COMPRESSION_RATIO`, `MAX_IMPORT_ROWS`, `MAX_IMPORT_MEMORY_MB`, `MAX_IMPORT_SECONDS`, `MAX_PDF_PAGES`, `MAX_OCR_PAGES`, `MAX_JSON_MB`, `TESSERACT_PATH`). New dependencies: `pdfplumber`, `pillow`, `defusedxml`, `charset-normalizer` (tests only: `reportlab`, `pypdf`).

- The dataset explorer can sort numbers by value (**Sort numbers by value**), reading cells such as 1,512.50, $825.00 and 20% as numbers with anything else after them; the default order is still text. A view the server refuses is explained where the rows would be instead of leaving "Loading rows…" on screen.

- Imports save rows only while their run is still running, so a run that startup recovery marked interrupted takes no more rows from an import that was still going.

- Starting and closing the app now mark running jobs interrupted before their workers are asked to exit, and a worker told to exit leaves its run resumable instead of recording it as completed.

- Tests close their SQLite connections and read the server's database files in a child process; a guard fails any test that leaves the server database open (the cause of the intermittent "database disk image is malformed" test failures).

- Crash-restart checks now include browser runs on a local shop that outlives the app, print the run and worker log when no page is saved, and skip the browser case when Chromium is missing.

- Added Windows crash and restart checks for saved HTTP pages and authenticated API cursors, including worker retirement and SQLite integrity.

- Dataset explorer reports filled and missing values across every filtered page and treats whitespace consistently with missing-value filters.

- Overview includes metered API attempts and their estimated cost in service totals, with unpriced attempts shown separately.

- Run history shows API attempts and optional estimated USD cost using a saved flat rate per 1,000 attempts.

- Local field suggestions recognize compound names, distinguish email from street addresses and support trailing exclusions.

- Prevented saved API headers and parameters from following a change of origin, including when an older job resumes after a scraper edit.

- Retry now checks the failed job’s configuration and prevents overlapping retries. Workflows and POST retries require confirmation.

- Windows startup now tries Python on PATH when the launcher fails and reports setup failures to callers. Added an opt-in clean installation check.

- Verified browser teardown and workflow picker in the full Windows suite with 833 passes and two platform skips.

- Synchronized the workflow picker test with navigation and checked its sample request and response.

- Recorded the Windows regression stop at the workflow picker dialog after 825 passes.

- Smart Mode preserves embedded JSON on pages with menus and stops when a browser probe fails or encounters access restrictions.

- Added paged comparisons using disk-backed indexes and corrected automatic API key-column selection.

- Enabled older source lookup and paginated business and property previews.

- Enabled HTTP and API duplication with fresh authorization and schedules.

- Added encrypted reusable cleaning and download settings per scraper.

- Added workflow and visual selector navigation, page-load waits and checkbox clearing. Restricted form overrides.

- Added browser-local dataset defaults and a documentation page with guide download.

- Extended the opt-in PyPI check to installed transitive dependencies.

- Added a repeatable PyPI release advisory check for direct pins.

- Replaced remote thumbnails with explicit links and added API cache and origin protections.

- Verified live detail table merging and infinite scrolling in opt-in tests.

- Verified public HTML, browser and government API sources with opt-in tests.

- Verified 809 passing Windows regression tests with two platform skips at 13804cf.

- Added opt-in engine, recovery, duplicate and large SQLite benchmarks.

### Dataset explorer
- Added column filters, stable text sorting, width and visibility controls, completeness indicators and cross-page selections for download and delivery.

### Diagnostics
- Added actionable run guidance and downloadable reports excluding raw run content.

### Live run monitor
- Added active request statistics, download estimates, transactional duplicate counts and recent rows.

### Run navigation
- Added searchable, paginated Datasets and Logs and an upcoming Schedules view.

### Guided web and API setup
- Added a guided path from description and detection through verified preview and run launch.

### Overview
- Added run outcomes and duration, engine and page counts, proxy bytes, AI requests and priced cost estimates.

### Dashboard appearance
- Added system, light and dark themes and responsive collapsible navigation.

### External delivery
- Added confirmed, filtered transfers to Sheets, webhooks and REST with one-time credentials and strict public HTTPS checks.

### Optional services
- Documented provider licensing, retention and billing decisions.

### Public API connectors
- Added five editable API starting points with one-page defaults and sample mapping tests.

### Optional proxy profiles
- Added encrypted settings, tunnel checks and per-run bandwidth budgets and cost estimates.

### Review package
- Documented architecture, operating boundaries, installation options and
  independent verification steps. Expanded local data exclusions.

### Browser response limits
- Stop oversized transfers before closing their pages. Track cleanup
  through context shutdown and prevent deliberate closures from triggering
  new downloads. Windows regression passed with two platform skips.

### AI usage
- Added optional encrypted provider settings, connection testing, daily
  request caps, token accounting, rate-based estimates and selector caching.

### Extraction assistant
- Describe fields locally, review unmatched columns and apply a suggested
  detail link. Restricted provider input and output to reduce data exposure.

### Authorized run workspaces
- Map and combine business or property snapshots, filter and export with
  attribution. Business tools support contact checks and suppression lists.

### Data cleaning
- Preview and download cleaned copies of run data with column mapping,
  validation, formatting, deduplication, filtering and sorting.

### Advanced exports
- Added filtered and selected downloads, JSON Lines, XML, SQLite, Excel
  rollover, changed records, sanitized rules and failed request reports.
  Row downloads use temporary files and single-pass writers.

### History
- Select a previous completed run and watch changes in prices or other fields.
  Keep additions and removals visible when filtering changed fields.

### Scheduling
- Choose one future local time or a custom interval. Claim scheduled jobs
  atomically and defer while the scraper has a resumable run.

### Windows regression and guides
- Recorded 727 passes and two platform skips. Documented installation,
  services, recovery, local endpoints, database constraints and limitations.

### Job recovery
- Pause, resume or stop runs from the dashboard. Recover sequential HTTP
  and API pages with encrypted checkpoints. Require manual confirmation
  for verification, workflows and POST replays.

### Browser sessions

- Open a guarded sign-in window and save encrypted first-party cookies for one HTTPS origin.
- Select, renew and delete profiles. Detect login pages, expired cookies and denied access.
- Suppress raw signed-in worker logs and encrypt temporary preview payloads.

### Browser workflows

- Add, test, reorder and duplicate browser preparation steps for searches and filters.
- Require explicit permission and reject password entry, unsupported actions and POST forms.

### Visual column picker

- Select sample values, highlight matching positions and generate editable CSS or XPath.
- Keep untrusted markup, scripts and form values out of the dashboard preview.

### Browser settings and monitoring

- Configure browser visibility, resource types, navigation timeout and page concurrency.
- Show live process count, RSS and CPU time for active workers.

### Browser pagination

- Detect a single JavaScript Next button and collect replaced rows up to the page and row limits.
- Added a practice shop and checks for repeats, disabled controls and conflicting settings.

### Smart Mode

- Open the JSON tree for detected API responses and embedded records.
- Flag download directories, simple homepages, navigation and publisher API metadata.
- Stop on challenge pages before probing another engine.

### Multi-level details

- Follow up to three detail levels, cap detail requests and preserve earlier values.
- Check exact permitted origins in preview and runs, including browser redirects.

### Windows fixes

- Wait for workers that already reported completion before removing their logs.
- Keep unchanged CA bundles stable across Windows launches.

### Run time limits

- Set an optional deadline for each manual or scheduled run. The timer
  excludes queue time and stopped runs retain saved rows.

### Worker reliability

- Ignore late row and page updates after cancellation or deletion.
- Mark a run failed if opening its log or launching its worker raises an OS error.

### HTML pagination

- Added an optional page-number query parameter for listings without links.
  Other query filters are preserved and ambiguous page values are rejected.

### Rate limits

- Handle malformed and extremely large Retry-After values without crashing.
- Preserve existing delays above the automatic slowdown cap.

### Pagination controls

- Skip disabled Next and numbered links, including manual selections.
- Stop clicking Load More when the page disables the control or its container.

### API and JSON, milestone 2E

Added

- **Requests with a body.** JSON / API mode can send a POST with a JSON body, form fields or a GraphQL query. A POST is only sent after the person ticks a box that says the request only asks for data (a search or a query); this is checked when saving, when testing and again when a run starts. GraphQL text is parsed, and anything that contains a mutation or a subscription is refused. A request with a body is never sent on to another website after a redirect.
- **Logins for APIs.** A login helper writes the header or parameter for a bearer token, an API key (in a header or in the address), a user name and password (Basic) or a custom header. Values are stored encrypted like any other key. A login is only sent to the site the person typed, never to another site after a redirect. A rejected login stops the run as "blocked" with a message that names the kind of login to check.
- **JSON from more places.** The answer itself, a web page's JSON-LD, or the JSON inside a script of a page (`__NEXT_DATA__`, `window.X = {...}`). ScrapeDesk lists the scripts that hold data and reads their text; it never runs a script.
- **A clickable JSON tree** (works with the keyboard). Press "Use as list of items" on the list that holds the rows and "Add as column" on a value; names with dashes or spaces get the right quotes automatically.
- **What the server answered**, on screen: status, time, size, content type and the headers that explain limits and paging (`Retry-After`, `Link`, `X-RateLimit-*`, `WWW-Authenticate`).
- **More ways to ask for the next page:** page number, offset, cursor or the `Link` header, with the page value in the address or in the request body, and an optional "there is a next page" path so no empty extra request is made.
- **"Too many requests".** On HTTP 429 (or 503 with Retry-After) ScrapeDesk waits as long as the site asks (at most `RATE_LIMIT_MAX_WAIT_SECONDS`, default 120), doubles its delay, drops to one request at a time, and stops after `RATE_LIMIT_RETRIES` tries (default 3) with a plain message. A site that asks for longer ends the run at once. A rate-limited request is no longer retried by the general retry rule.
- **Sample rows hide your own login.** If a server echoes the login back in its answer, the rows shown on screen (Auto-detect and Test) and the tree hide it. A column that is merely called `token` stays readable.
- Practice APIs on the built-in website (`/demo/api/search`, `/demo/graphql`, `/demo/api/basic`, `/demo/api/linked`, `/demo/api/nested`, `/demo/embedded`, `/demo/api/limited`, `/demo/api/echo`), used by the tests and by anyone trying the screen.
- New dependency: `graphql-core==3.3.2`.
- `CHECKLIST.md` (every requirement of the plan with a status), `scripts/checklist.py` (keeps it up to date) and `PC_TEST_GUIDE.md` (the checks only the PC can do).
- 227 new automated tests since 2A (650 in total, 642 of them run together with no failure; see `PROGRESS.md`).

Changed

- Error messages for the API screen say what to check: the kind of login, the box to tick, the time to wait.
- `README.md` describes JSON / API mode, the practice APIs and the new limits; `.env.example` lists `RATE_LIMIT_MAX_WAIT_SECONDS` and `RATE_LIMIT_RETRIES`.

### Security, certificates and size limits (finishes the security items of 2A)

Added

- **Fast mode checks HTTPS certificates**, always (`app/tls.py`). There is no setting that turns the check off or accepts a broken certificate. Trust comes from the public authorities in the `certifi` package, plus, only if the owner sets them, `CA_BUNDLE` (a file with extra authorities) or `TRUST_SYSTEM_CERTIFICATES=1` (what the operating system trusts). An expired, wrong-name, self-signed or untrusted certificate is refused with a plain explanation.
- **Browser mode counts every response**, HTTPS included, through Chromium's DevTools interface (`app/engine/browsercap.py`), and closes the page when one passes `MAX_RESPONSE_MB`. Before, the limit only applied to plain HTTP and to the whole run.
- Proxy settings of the environment and of Windows are ignored; only `PROXY_URL` is used.
- New dependency: `certifi==2026.10.18`. 45 new tests (`test_tls`, `test_browser_cap`).

Changed (visible to the user)

- A website with a broken certificate no longer loads in Fast mode (it never did in Browser mode). On a network that inspects HTTPS (many companies and universities) add the inspection certificate with `CA_BUNDLE`; see `.env.example`.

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

### Added, committed (earlier)

- **Advanced pagination** (bcad085, milestone 2D): numbered-page links are followed when a page has no "Next" link; a repeated-page guard stops loops; "Load more" buttons are found automatically, and Auto-detect recommends how many times to scroll on infinite-scroll pages. New demo page `/demo/shop-scroll`.
- **Smart Mode** (cdbac13, milestone 2C): the wizard looks at the address once, chooses Fast or Browser mode and explains why. JSON and downloadable files are recognised and reported. A blocked or CAPTCHA page stops the run and never causes a switch of engine.
- **Deep scraping** (e2bdb8f, milestone 2B): a scraper can open each item's own page and merge those fields into the row (one level, same site only). Rows get `source_url` and `scraped_at`. Email and phone field types (phone numbers are normalised with `phonenumbers`). The preview also opens a few detail pages. New demo business directory.
- Dependencies: `phonenumbers==9.0.45`, `jmespath==1.1.0`.

### Fixed, committed (earlier)

- Deleting a scraper while it was running left its log file behind (460c916, milestone 2A).
- A scheduled run that overlapped the previous one pushed the next run time forward and could skip a run (460c916, milestone 2A).

### Started earlier, finished in milestone 2E (saved as a work-in-progress commit 0768db6 after a PC shutdown on 2026-12-16)

- JSON / API extraction: GET requests, request headers and query parameters, nested JSON read with JMESPath paths, JSON-LD in HTML pages, page / offset / cursor pagination, auto-detect and preview, a "JSON/API" choice in the wizard.
- New files: `app/engine/api_extract.py`, `app/engine/api_spider.py`, `tests/test_api_extract.py`. New demo API endpoints `/demo/api/businesses` and `/demo/api/businesses-cursor`.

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
- Properties can import and deduplicate an existing Apify dataset and download a separate CSV per pull.
