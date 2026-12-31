# ScrapeDesk - PROGRESS

## Phases 2 and 4 - property card extraction

app/main.py, app/models.py, app/engine/extract.py, app/engine/spider.py,
app/workspace.py and app/static/workspace.js add authorized page previews,
saved HTML extraction, owner-label filtering and property review. Added
tests/test_property_cards.py and updated USER_GUIDE.md and CHANGELOG.md.
72 targeted Windows tests passed including Chromium, offline import and
same-site pagination. Local server preview returned one synthetic match.
No external source or paid call. No migrations. Next validate selectors
against each permitted source. Live Zillow collection remains unverified
and outside this workflow without permission.

## Phases 4 and 5 - FSBO review

app/workspace.py, app/main.py and app/static/workspace.js add scoped manual
reviews in existing SQLite metadata, four statuses, MLS evidence, filters
and exports. No schema migration. tests/test_listing_panel.py passed all five
tests after fixing dialog input bubbling and the status label. Other workspace
and documentation tests passed in the broader run. See TEST_REPORT.md.
Next use a provider explicitly covering owner-listed properties. RentCast
absence of representation is insufficient to confirm seller identity.

## Phases 4 and 5 - US sale listing searches

Properties now creates RentCast jobs through the existing encrypted API
scraper, with city/state or ZIP, price, type and offset pagination. Updated
app/static/workspace.js, app/main.py and app/workspace.py. Property review
keeps listing_id separate from the local Zillow queue. tests/test_listing_panel.py
covers Chromium configuration and simulated results. All 29 targeted tests passed. See SERVICE_SETUP.md.
No live provider run or FSBO attribution. Next verify one authorized page
with a RentCast key and usage allowance.

## Phase 5 - Scrape.do account settings

app/scrapedo.py, app/main.py and app/static/library.js add encrypted
token management and manual usage checks in General settings. Updated
ARCHITECTURE.md, SERVICE_SETUP.md and CHANGELOG.md. Windows targeted
tests (test_scrapedo, test_vault, test_docs) passed 40 with one skip.
Tests use a fake account and isolated vault. No provider traffic or migration.
Next step is a local account check with the user's token. No scraping
transport is connected to this account panel.

## Phase 4 and 6 - property listing dashboard

Properties now reads the local FSBO workbook and review queue by listing ID,
or compatible completed runs. Added filters, sorting, deduplication, paging,
CSV and Excel downloads in app/main.py, app/workspace.py and
app/static/workspace.js. Added tests/test_listing_panel.py and updated
USER_GUIDE.md and CHANGELOG.md. Windows targeted tests passed (32),
including Chromium, synthetic imports and exports. Read-only local validation
found 82 unique listings and four queued multifamily matches in range.
No database migration or paid calls. No automated Zillow collection, contact
lookup or ownership inference. Next step for live updates is a permitted feed.

## Phase 5 - optional enrichment diagnostics

scripts/enrich_phones.py now validates the documented Apify address array,
reports empty/unmapped results without exposing response values, and retries
blank cache entries. tests/test_enrich_phones.py passed 8 offline tests with
the pipeline Python. The single queued sample produced the expected request
under a mocked 201 empty response. Input queue, cache and workbook unchanged.
Live check blocked by missing environment settings and possible per-hit charges.
Address history cannot prove ownership. Batch writes require an independent
verified_business_phone in the queue. Next step is an authorized business
fixture and provider verification before any paid batch. No data committed.

## Web components and news-style lists (branch feature/scrapedesk-v2, after 60edb09)

Reported from the Wake County and Hacker News checks: Browser mode drew the Wake County catalogue (12 of 108
datasets) but detection found nothing, and a workflow wait failed with both `a[href*="/datasets/"]` and
`arcgis-hub-card`. On Hacker News the automatic detection chose voting links and dropped requested fields.

Findings (reproduced on the practice page, not assumed):
- `page.content()` ends at the first shadow root. Every consumer of the browser snapshot (Smart Mode, detection,
  visual sample, preview, Load more, deep scraping, item and column selectors) therefore saw no cards.
- A workflow `wait` used a strict single-match locator, so a list with many matches failed with the generic
  "Step 1 (wait) failed. Check the selector and timeout." It was not a timeout.
- On the Wake page the headline links start with `/maps/`, so `a[href*="/datasets/"]` legitimately matches
  nothing in the first page of results (reported from the Windows check).
- Link ranking preferred the shortest selector, which picked `center > a` (vote links); metadata that sits in
  the row after a record was ignored; the column cap dropped requested columns; relative links were not always
  resolved against `<base>`; a missing column was only named, never explained.

Changed:
- Bounded, inert, flattened copy of every open shadow root (`app/engine/rendered.py`), used by the browser
  handler, `PAGE_HELPERS` (`find`, `settle`), the Next-button path and detection. A failed snapshot falls back
  to the plain content. Closed roots, frames and unslotted content are not read; limits 250,000 elements, 250
  levels, the response byte limit. No `attachShadow` patching, no evasion.
- `workflow.py`: waits need one visible match, interactions exactly one, and failures say which of three things
  happened (`explain()`).
- `spider.py`: Load More stops on a disabled, inert or hidden button inside a component.
- `detect.py`, `assistant.py`, `main.py`, `app.js`, `extract.py`, `smart.py`: custom-element candidates, headline
  ranking, adjacent-row fields, base-relative links, requested columns kept, missing and partly empty columns
  explained (review and first-page preview), Smart Mode reason for empty components.
- `/demo/components` (open roots three levels deep, Load more or Next button, late drawing, detail pages, a
  closed component) and `tests/test_component_pages.py`, `tests/test_adjacent_rows.py`, `tests/test_components.py`.
  `tests/live_shadow.py` is the opt-in live check (60 s Wake crawl delay, one page, no dataset pages).
- Documents: USER_GUIDE, README, LIMITATIONS, SECURITY, ARCHITECTURE, API_DOCUMENTATION, PC_TEST_GUIDE, CHANGELOG,
  TEST_REPORT. No database or configuration migration; no data touched.

Evidence is in TEST_REPORT.md ("Web components and news records: Linux run"): on Linux the full suite passed (1,938
passed, 2 skipped that need a Git checkout, 28m 09s); the new page tests fail on the code before the change (10 of 10,
and 8 of 11 for the news-list tests) and pass after it. The Windows and live results for
Wake County and Hacker News are those reported by the earlier Windows session; this session ran no Windows
command and no live request.

Open: run the commands in PC_TEST_GUIDE.md (G6b, G6c) on the Windows computer to confirm the new tests there and
the live check (observe the 60 s Wake delay). Nothing is pushed, merged or tagged.

## Phase 7 final isolation verification
tests/conftest.py and tests/test_tls.py now isolate child interpreter
certificate caches and screenshots. Restored the original generated TLS
cache from the private backup. All 26 original files matched after the
full rerun. 1,896 passed, 13 skipped. This supersedes prior test counts.
Next steps require authorized login access or external verification
as described in FINAL_REPORT.md. No tags, publication or merge.

## Phase 7 verification checkpoint for recovered Windows build
Final offline suite passed 1,896 checks with 13 documented skips.
Final clean installation passed both checks in 85.88 s.
Public checks had 17 passes, one Overpass restriction and one NASA
service failure. See LIVE_RESULTS.md, TEST_REPORT.md, SECURITY.md,
CHECKLIST.md, FINAL_REPORT.md, LIMITATIONS.md and GRADUATION_REPORT.md.
The phase notes below are historical. Next verify permitted manual
sign-in with an authorized test account, then assess remaining external
and accessibility checks. No release authorization or tag.

## Phase 7 Windows integration and review after 528f7e7
Recovered all 95 verified manifest files at the exact clean base. Private
backup and SQLite integrity checks succeeded. Added tests/live_datasets.py
and LIVE_RESULTS.md. Reviewed startup, file imports, access checks and
browser pictures. Updated app/files, app/netguard.py, app/main.py, run.py
and regression tests. The initial six Windows failures were addressed.
219 targeted passes, seven skips. G2 through G9 results in TEST_REPORT.md.
Next run final regression and reconcile CHECKLIST.md and FINAL_REPORT.md.
Optional external providers and live sign-in still lack authorization or accounts.

## Phase 7 finishing work after 528f7e7
What this step added, all of it local on feature/scrapedesk-v2 (nothing
pushed, merged or tagged):

- Browser view. A Browser-mode run keeps one small picture of the page the
  browser last loaded (data/screens, one file per run, never taken for a
  run that uses a saved sign-in session) and the run page shows it. New:
  app/engine/snapshot.py, GET /api/runs/{id}/screenshot.
- A step for the page counter (html_page_step): a listing that counts by
  position (`offset=0`, `offset=6`, ...) can be followed like one that counts
  pages. /demo/shop-offset is the practice page for it.
- Workflow map on the workflow builder page, and a fix found by taking its
  picture: the page opened scrolled past the map because the address box
  grabbed the focus with a scroll. test_workflow_map covers it and fails
  without the fix.
- Find data and the assistant say when a page is only a menu of links to other
  pages; the Businesses page exports for a customer system (generic and
  HubSpot columns); failures of a Data file run get their own guidance;
  session states have plain labels and a legend; the practice site has
  /demo/places.
- Data imports page (app/static/imports.js).
- run.py refuses to start on a network address unless SCRAPEDESK_ALLOW_REMOTE=1
  (the dashboard has no login); venv/ is ignored by Git; a test scans the
  repository for secrets.
- examples/scrapers: eleven saved configurations (eight on the practice site,
  three on real public sources), scripts/load_examples.py, examples/README.md.
- DEMO_WORKFLOWS.md, a ten-scene demonstration script with the numbers each
  scene should show, ten pictures in docs/screenshots and the tool that takes
  them (scripts/make_screenshots.py, a throw-away copy of the app with its
  own data folder). The numbers in the script, the examples and the picture
  files are tested.
- ARCHITECTURE.md was out of date and is rewritten from the modules; a test
  fails when an app module is missing from it. A second test fails when
  CHECKLIST.md cites a section that does not exist, and FINAL_REPORT.md (the
  delivery report; it says the project is not complete) has a test that
  keeps its checklist counts equal to CHECKLIST.md.
- tests/linux_install.py, the Linux counterpart of the Windows install test.
- tests/benchmark_workflows.py::test_data_file_imports (CSV, JSON, Excel).

Tests: one full run on the tree before the last document edits, 1,898
collected (1,605 at 528f7e7), 1,894 passed, 2 skipped (they need a Git
checkout), 2 failed in 21 min 52 s; both failures were tests, were fixed and
their files passed again. Evidence is in TEST_REPORT.md (sections 'Final
Linux regression of the 2.0 tree after 528f7e7', 'Phase 7C data file import
benchmark (Linux)' and 'Linux installation test after 528f7e7'). Everything
ran on Linux with CPython 3.14.6. Not run: Windows or the project .venv, any real website
(including the three real-source examples), real Tesseract OCR, macOS,
Docker (not provided), scripts/check_advisories.py.

Resume here. 1. `git status -sb`: only the two files that differ in line
endings only (scripts/check_advisories.py, tests/test_spider.py) may be
modified besides this step's files; never commit those two. 2. On the PC run
PC_TEST_GUIDE.md section G (G1 whole suite, G3 clean install, G4 advisory
check, G6 public sources, G8 examples, G9 pictures) with .venv\Scripts\python.exe.
3. Still open and needing you: provider connectors (5D-07 to 5D-11, paid or
account-bound, not built), the independent review (7G-10), the release tag
and any push (7H-15), real-site cases (7B rows marked Not started),
Windows repeats of the install and recovery tests (7F-17, 7C-10). Open and
decided against for now: SOCKS (5C-06, it would need its own address-pinning
review), Docker (7F-11, no container runtime to test it). CHECKLIST.md is
current: `python scripts/checklist.py next` lists what remains, and
FINAL_REPORT.md says what is open and why.

## Phase 2F data files integrated after 8f4133e
The milestone 2F importer was not in this repository: no branch, stash
or reflog entry held it, only uncommitted files of the earlier cloud
workspace (kept as scrapedesk-2F-cloud-backup.tar.gz next to the project
folder, outside the repo, not committed). They are merged in now, file
by file. Data file mode is a fourth engine beside Fast, Browser and
JSON/API. It reads an uploaded or downloaded CSV, TSV, Excel, JSON, JSON
Lines, GeoJSON, XML, ZIP or PDF file (app/files, 18 modules), previews
it, and applies the person's choice of columns (keep, rename, order), up
to ten row filters, de-duplication and a row limit. A page that only
links to files is listed instead of scraped. An import runs in its own
process with memory and time limits; the ZIP, XML, size, address and
spreadsheet-formula protections have their own tests
(tests/test_files_*.py).

Merge notes. New: the files table and /api/files endpoints (upload,
list, delete, inspect, OCR check), FileSettings in app/models.py,
app/itemquery.py, app/demo/datafiles.py with an open-data practice
portal at /demo/data, and app/static/file-tools.js. The importer also
stops cleanly when a run is stopped (RunNotRunning). The dataset
explorer gained Sort numbers by value (numeric=true) and shows a refused
view where the rows would be. Smart Mode now picks Data file mode for a
file address or a page of download links and says why. Left out on
purpose: the cloud streaming export (this branch's export stays) and the
update-package scripts with their test.

Dependencies. New pins: pdfplumber, pillow, defusedxml and
charset-normalizer (runtime); reportlab and pypdf 7.4.2 (tests; 6.17.0
carried about 35 advisories). Pillow 13.0.0 is flagged GHSA-rr9w-vmjp-9cg9 and
has no fixed release. Only PIL.ImageMath is affected and nothing here
uses it; tests/test_dependency_exceptions.py fails if app/ ever does,
and SECURITY.md records the exception. scripts/check_advisories.py could
not run in the Linux sandbox (it ignores the proxy), so an equivalent
PyPI query was used. Run it on the PC.

Tests, Linux with CPython 3.14.6 only. 724 tests were added (1,585
collected, 861 before). The full suite on the merged tree ended 1,584
passed and 1 failed (tests/test_migrations.py still sent the old results
parameter; fixed, the file then passed). After the Smart Mode and
explorer changes the affected files ran again: 254 passed and 1 failed
(a leftover upload from a screen test; fixed by cleaning before and
after), then 100 passed in the order that had failed, then 17 Smart Mode
file tests. Not run: Windows, the project .venv, live portals, OCR of a
scanned PDF with a real Tesseract.

Resume here. Before the next Windows test run, execute
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt for the
new pins. CHECKLIST.md rows of Phases 3 to 7 still read Not started
although that work exists; reconcile them phase by phase against the
code, then close the real gaps: 2B-13 explicit external domains, 2C-11
to 2C-13 forms and filters, 2C-17 and 2C-21 in Smart Mode, several
filters in the explorer, streaming export. Phase 2 stays open until
then.

## Phase 7C recovery order and test isolation after 5b60769
Dispatcher.start and Dispatcher.shutdown now mark running runs interrupted
before they ask workers to exit, so a worker that finishes its page while
it shuts down can no longer record a cut-short crawl as completed. The
worker also notices that it was told to exit (ExitAwareCrawlerProcess in
app/engine/worker.py) and leaves the run resumable instead of reporting a
verdict. tests/test_recovery_order.py adds five cases, three of which fail
on the old code. The force-killed-app browser case now expects interrupted
with no rows, because the app marks the run before the worker can finish
it. The SQLite error "database disk image is malformed" was a test
isolation fault, not application corruption: a pytest process left
connections open and also read the live -wal and -shm files, which makes
POSIX drop SQLite's locks. tests/conftest.py now closes its connections
(database, Server.connect, Server.stored_bytes) and fails any test that
leaves the server database open. Linux with CPython 3.14.6 only: five
recovery-order passes, four crash-restart passes, the API restart 12 of 12
(3 of 12 failed before), 28 passes for the three files that used to fail
together and 219 across thirteen related files. Windows not run: the
project .venv cannot be executed from the Linux environments used here. The
full suite follows the importer integration. Importer recovery pending.

## Phase 7C browser restart case and recovery race after 9d0c65e
tests/test_process_cleanup.py now crashes and restarts a browser run too,
scraping a local shop that outlives the app and holds page two. A
first-page timeout prints the run and its worker log. The reported timeout
was no schema mismatch (items is an integer); a worker that cannot import
Scrapy reproduces it, and Codex's environment was not inspected. The
browser case skips without Chromium. No application code changed. Linux
with Python 3.14.6 only: 854 passes, two SQLite errors in
test_secrets_api.py, and an API case that ended completed instead of
interrupted in 3 of 12 runs. Dispatcher.start reaps workers before it marks
runs interrupted (fixed in the entry above). Windows run pending. Importer recovery remains pending.

## Phase 7C crash recovery after eb46a93
tests/test_process_cleanup.py now exercises abrupt process loss and restart
for static HTTP and an authenticated cursor API. Both passed in 49.88 s.
REVIEW_GUIDE.md includes reproduction and recent review targets.
Windows tested with local fixtures only. Local branches and stashes
still show no importer. Next review independent browser recovery and
platform-specific coverage while importer recovery remains pending.

## Phase 6G completeness after 1e9d2d2
app/explorer.py and app/main.py scan filtered rows on demand and return
counts. app/static/explorer.js and app/static/app.js display per-column
coverage. Updated tests/test_explorer.py, USER_GUIDE.md and API_DOCUMENTATION.md.
Ten passes. Completeness does not verify accuracy. Next assess remaining
dashboard and verification requirements. Importer recovery pending.

## Phase 6C service totals after 72b6fe9
app/db.py aggregates API attempts and estimates using retained run rates.
app/static/app.js shows unpriced attempts and service costs. Updated
tests/test_overview.py and API_DOCUMENTATION.md. Six passes. Older
unmetered runs and previews are excluded. Next review remaining dashboard
gaps independently of the unrecovered importer.

## Phase 5D API metering after 2c6095d
app/models.py and app/static/app.js accept an optional flat rate.
app/engine/api_spider.py and meter.py count API attempts. app/main.py
uses the run snapshot. Updated tests/test_meter.py, tests/test_api_e2e.py,
USER_GUIDE.md and API_DOCUMENTATION.md. 55 passes and two follow-up passes.
Estimates exclude previews and tiering. Next review remaining integration
and dashboard acceptance gaps. Importer recovery pending.

## Phase 5A local assistant after 7e4761e
app/engine/assistant.py handles compound names and trailing exclusion
phrases for field suggestions and their sample rows. tests/test_assistant.py
and USER_GUIDE.md cover behavior and limits. 24 checks passed. Exclusions
do not filter the underlying tree. Next inspect connector usage reporting.
The missing cloud importer remains deferred.

## Phase 2A and 4D origin checks after 35d0671
app/db.py reads the destination and encrypted slots together. app/vault.py
rejects cross-origin saved values in edits, previews and worker dispatch.
Updated SECURITY.md and tests/test_vault.py and tests/test_secrets_api.py.
77 passed across two targeted runs, one Windows skip. Same-origin paths
share a credential boundary. No migration. Next audit remaining Phase 5
integration gaps. Cloud importer recovery still pending.

## Phase 4D failed job retry after 05ebe1e
app/db.py and app/main.py check settings and active jobs atomically for
failed retries. app/static/app.js confirms repeat actions. Updated
USER_GUIDE.md, API_DOCUMENTATION.md and tests/test_recovery.py. 13 tests
passed. Credentials use the current store. Even schedule edits require a
new run. Next check remaining Phase 4 recovery and Phase 5 integration
gaps independently of the missing cloud importer.

## Phase 7F Windows startup after 78b1043
start.bat now falls back to python when py fails and propagates the exit
code. Added tests/windows_install.py and INSTALLATION.md instructions.
Two isolated Windows checks passed, including a clean install in 84.88 s
combined. No user database changes. Next audit open mandatory gaps and
portable startup. Default browser association and importer recovery pending.

## Phase 7 Windows regression at a3c1981
Full suite passed, 833 passes and two Windows skips in 1003.66 s.
Updated TEST_REPORT.md, PROGRESS.md and CHANGELOG.md. No current
reproduction of the previous picker or browser cap timeouts. Next
review installation verification and outstanding mandatory features.
Cloud importer recovery remains pending.

## Phase 7 picker follow-up after c1d2e6b
tests/test_workflow.py now distinguishes two forms with the same address
label and checks the picker response. 16 workflow and workspace tests
passed. A navigation race was possible but unproven. Next verify the
full suite under load. Importer recovery remains pending.

## Phase 7 regression at d2db355
Updated TEST_REPORT.md, PROGRESS.md and CHANGELOG.md. Browser cap and
wizard recovery passed under suite load. 825 passed, 2 platform skips,
1 failure. Stopped at test_direct_workflow_and_picker. Next trace the
dialog opening action and response in tests/test_workflow.py before
rerunning remaining checks. Cause unknown. Release verification incomplete.

## Phase 2C wizard recovery after a623906
Resolved the wizard failure below. app/engine/smart.py excludes menu items
from list detection without skipping embedded records. app/main.py stops
on restricted or failed browser probes. tests/test_smart_sources.py covers
both cases. 30 targeted passes. Next run the Windows regression suite.
Cloud importer recovery remains outstanding.

## Phase 2C after a623906, paused on wizard failure
Pending app/main.py, app/engine/smart.py and tests/test_smart_sources.py
stop Smart Mode on restricted or failed browser probes and refine menu
detection. Browser cap checks passed. Targeted run stopped after 34 passes
and one failure. Investigate the JSON wizard selection at line 91 by
checking the Find data response and browser errors before committing.
Current tree has no new full-suite result.

## Phase 4E comparison scaling after dadcb73
Updated compare.py, main.py, static/app.js, test_history, limitations,
API and user guides. 41 passes. Temporary SQLite indexes bound memory
but are rebuilt per page. Next assess outstanding data-source requirements
and deferred importer recovery.

## Phase 4B and 4C preview navigation after 292d05e
Updated main.py, workspace.js, test_workspaces and USER_GUIDE. Five passes.
Each preview page reruns the merge. Next review remaining advanced exports
and historical comparisons. File import remains deferred.

## Phase 4D configuration duplication after d96b4ab
Updated static/app.js, test_duplicate and USER_GUIDE. Six targeted passes.
The stale list fixture is resolved. Next enable workspace preview paging.

## Phase 4D duplication in progress after d96b4ab
Uncommitted app/static/app.js and tests/test_duplicate.py extend copies
to HTTP and API, clearing schedules, credentials and POST consent. HTTP
case completed but API row lookup timed out. Stop at first failure.
Next reload the scraper list after fixture creation because navigating
to the same hash may leave the previous list unchanged. Recheck API,
workflow and schedule tests. Workspace previews still show only 25 rows.

## Phase 4A reusable recipes after 84f6eae
Updated db.py, main.py, static/clean.js, test_clean, schema, API and user
guides. 24 targeted passes. One recipe per scraper and one filter per
saved recipe. No automatic external delivery. Next review remaining
integration and data management requirements.

## Phase 3D and 6B workflow controls after 7b5c2fc
Updated engine/workflow.py, static workflow.js, app.js, library.js and
index.html, test_workflow and USER_GUIDE. 16 passes. Forms with method,
target or action overrides are conservatively excluded. Next audit
saved transformation and export workflow integration.

## Phase 6B settings and help after 6da8b5f
Added documentation and general settings routes in main.py and static
app.js, library.js and index.html. Updated USER_GUIDE and test_explorer.
Five tests passed. No importer path in Git history or stashes found.
Next audit remaining workflow and integration gaps.

## Phase 7D installed dependency review after 4b389ef
Updated scripts/check_advisories.py, SECURITY, TEST_REPORT and added
tests/test_advisories.py. 83 active packages checked and two tests passed.
No flagged advisories. Next audit remaining functional requirements and
import recovery evidence.

## Phase 7D direct pins after e021522
Added scripts/check_advisories.py, SECURITY and TEST_REPORT updates.
19 versions checked, zero flagged. Next review transitive coverage and
remaining acceptance gaps.

## Phase 7D dashboard privacy after 3ea89a3
Updated main.py, static/app.js, SECURITY, TEST_REPORT and
tests/test_dashboard_privacy.py. 23 checks passed. Automatic remote
thumbnail requests removed. Next review dependency advisories.

## Phase 7B navigation after 84cad33
tests/live_sources.py and TEST_REPORT cover two additional successful
live tests in 119.03 s. The single detail run took 62.68 s. Next review
security controls and remaining live/source coverage including imports.

## Phase 7B live verification after df65044
tests/live_sources.py and TEST_REPORT record three passing live checks
in 44.99 s. The author-only discrepancy was two expected duplicates.
Next test detail extraction and scrolling. File import remains pending.

## Phase 7B live source checks after df65044
Uncommitted tests/live_sources.py and TEST_REPORT.md. Stopped on the first
failure. Books passed, JavaScript Quotes produced 8 stored author rows
against 10 expected. Check duplicate counts and use a distinguishing field
to verify all ten items. USGS and remaining live cases pending.

## Phase 7A Windows regression at 13804cf
Full pytest exited successfully after 960.56 s. 809 passed, 2 platform
skips and no failures. Updated TEST_REPORT, CHANGELOG and this ledger.
No code changes during the run. Next verify authorized real-world sources
under 7B and continue the security and feature gap audit. File import
coverage remains pending. No release action authorized.

## Phase 7C controlled benchmarks after f2952ec
Added tests/benchmark_workflows.py and updated TEST_REPORT and LIMITATIONS.
Two checks passed in 89.96 s including engine parity, cursor API, recovery,
100k unique records and integrity checks. File benchmark pending recovery.
The full regression was interrupted without a verdict. Next restart 7A.

## Phase 6G explorer after 5216ad7
Added explorer.py and explorer.js, updated main, delivery backend and UI,
static app/index/styles, API and user guides, TEST_REPORT and explorer tests.
36 targeted passes. Selection capped at 100. Sorting is textual, case
folding ASCII only. Next run full regression and audit outstanding work.

## Phase 6F run diagnostics after c083757
Added app/diagnostics.py, routes and run UI in main.py and static/app.js,
tests/test_diagnostics.py and API/user guide entries. 11 passes including
Chromium download and robots refusal. Classification uses known messages
and statuses with a generic fallback. Source-specific navigation and
dataset hints remain open. Next 6G dataset exploration.

## Phase 6E monitor after 43f00cb
Updated db, engine meter/spider, main, dashboard JS/CSS, API and user
guides, test_meter and test_recovery. 13 targeted passes plus a successful
worker rerun with active sample and resume assertions. Origin only for
privacy. Snapshots can undercount around stops. Time estimate projects
the page cap only. Next add sanitized diagnostics.

## Phase 6B history navigation after 6944209
Added run-index in db.py/main.py, dashboard library.js and navigation
in app.js/index.html. Updated API and user guides. tests/test_library.py
and companion suites passed 10 checks including Chromium. Logs refresh
while active. Full live telemetry, documentation navigation, settings
and remaining data tools still open. Next inspect worker metrics.

## Phase 6D web and API setup after 7a8037e
Added guided stages in static index.html, app.js and styles.css, documented
in USER_GUIDE and tested via tests/test_guided.py. 22 targeted passes
including Chromium practice job and changed-field preview invalidation.
File mode remains deferred for Claude recovery. Next add navigation
destinations for stored datasets, schedules and logs.

## Phase 6C overview after f403736
Updated db.stats and static app.js/styles.css, tests/test_overview.py
and API_DOCUMENTATION.md. 16 targeted passes including Chromium at 390px.
Costs include priced observations only. API pages are not billed request
counts. No known test failure. Continue 6B navigation and 6D guided setup.

## Phase 6A appearance after 762bf50
Fixed the exact Theme label in index.html. Committed appearance.js,
styles.css, the browser test and user/test guides. 21 targeted passes.
No known remaining theme test failure. Next expand Overview metrics and
navigation destinations.

## Phase 6A in progress after 762bf50
Uncommitted app/static/index.html, appearance.js, styles.css and
tests/test_appearance.py add system/light/dark modes and responsive
keyboard-controlled navigation. System changes passed in Chromium.
Stopped at first failure in 34.97s. Theme exact label lookup timed out.
Next separate label text from select options with for="theme" and rerun
the tests in TEST_REPORT. Manual theme persistence and navigation pending.

## Phase 5F after fcaa778
Completed one-time external delivery in the files listed below. Added API
and service documentation and updated TEST_REPORT. Replaced ambiguous
test sentinel and verified complete payload structures. 165 targeted passes.
Live accounts untested. No remaining fixture failure. Next dashboard
theme, navigation and database-backed analytics.

## Phase 5F in progress after fcaa778
Uncommitted app/delivery.py, main.py, netguard.py and static delivery.js,
index.html and app.js add confirmed external transfers and connection tests.
tests/test_delivery.py and tests/test_advanced_exports.py cover the new flow.
Stopped at first failure per user instruction. Six passes and one assertion
failure at test_delivery.py:71 in 1.88s. The private fixture value hidden
also matches the expected [hidden] redaction marker. Next use a distinct
private sentinel, check exact output structure and rerun the selection in
TEST_REPORT.md. Browser and remaining regressions pending. No live sends.

## Phase 5E provider evaluation after 4c4561f
SERVICE_SETUP.md compares Bright Data and Places with free options,
covering cost drivers, credentials, licensing and export constraints.
Reviewed five provider documents, checked 22 link formats/local paths
and git diff whitespace. Documentation only. No purchases or live tests.
Paid implementation requires approval. Next 5F authorized exports.

## Phase 5D public connectors after a30fc8c
Added OpenStreetMap, Wikipedia, GitHub, USGS and generic REST drafts to
static/index.html, app.js and connectors.js. Documented sources in
SERVICE_SETUP.md. tests/test_connectors.py and test_api_ui.py passed
19 checks in 75.89s including Chromium saves and sample field extraction.
No known failures. Live compatibility, provider metering, licensed sources
and authorized Meta remain open. Next evaluate external provider terms
under 5E before paid integration decisions.

## Phase 5C after d9c25a7
Encrypted proxy profiles, explicit tunnel test, public endpoint checks,
worker data isolation and resumable download accounting. Changed config,
db, netguard, jobs, main, engine guards/proxy/worker, static dashboard,
proxy and end-to-end tests, service/API/user guides and TEST_REPORT.
184 targeted passes including Chromium. No known failing checks. Provider
billing and live geography unverified. Estimates can miss interrupted
writes. Next verify official connector contracts for 5D. Import work
still deferred pending Claude recovery.

## Phase 7D–G and 5E | Review package after e0d27d4

Reviewed the pending SECURITY, GRADUATION_REPORT, REVIEW_GUIDE, INSTALLATION,
SERVICE_SETUP and ignore patterns. Linked guides in README. All 31 local
Markdown file links resolved and nine sensitive path examples were ignored.
No code changes or migration. Independent review, clean installations,
dependency advisories and live checks remain open. Next 5C proxy settings.
Defer 2F pending recovery while independent work remains.

## Phases 3E and 7A | Browser teardown after 4262b4a

Full Windows regression finished with 777 passed, 2 platform skips and
0 failures in 1063.73 seconds. All 12 browser-cap tests passed in suite
order. Four additional concurrent Chromium runs passed. The verification
hold below is cleared for this issue. See TEST_REPORT for evidence.

Changed app/engine/browsercap.py, app/engine/spider.py, app/login.py,
tests/test_browser_cap.py and added app/engine/browser_handler.py.
Track popup and close tasks, interrupt loading, bound page/context/browser
escalation, drain before shutdown and prevent retries of capped requests.
Updated CHANGELOG and TEST_REPORT. No migration. Review private handler
hooks when upgrading scrapy-playwright. Next project work remains Phase
5C and 5D, pending documentation review and independent verification.
Keep the Claude importer recovery hold. No push, merge or release tags.

## Phase 7A | Stop on first failure at 4262b4a

Full Windows pytest -q --tb=line -x -rs stopped at tests/test_browser_cap.py
line 89. 159 passed, 1 failed in 148.95s. Guard logged oversized localhost
response at the 2 MB cap. Result was loaded, closed false, 3.764 seconds.
Cause unknown. No retry or test modification. User requested a clean stop
on failure. Next investigate response-cap enforcement and browser closure
before further milestones. Do not assume a timing issue or weaken the test.

Pending uncommitted review work during the run includes .gitignore,
SECURITY.md, REVIEW_GUIDE.md, GRADUATION_REPORT.md, INSTALLATION.md and
SERVICE_SETUP.md. Nine representative ignored paths verified and pip check
found no broken requirements. Documentation review remains incomplete.
No release tag, push or merge. All tested implementation milestones through
AI usage controls are committed. Phases 2–7 still have outstanding work.

## Phase 5B | AI provider controls after 2cc2f02

Updated config, engine/ai, main, static app/index, .env.example and
tests/conftest.py. Added static/ai-settings.js and tests/test_ai_settings.py.
Updated SERVICE_SETUP, API_DOCUMENTATION, DATABASE_SCHEMA and LIMITATIONS.
Fixed endpoints verified against official docs, custom .env endpoint,
encrypted key binding, daily atomic quota, token and cost display, bounded
memory cache and synthetic connection test. 100 targeted passes including
Chromium on isolated fake service. Real providers and charges untested.
Test fixture now explicitly overrides environment keys. No migration.
Next 5C inspect proxy accounting and 5D official connectors. Other phases
and file recovery still open. No tag, merge or push.

## Phase 5A | Local suggestions after b661a8c

Added engine/assistant.py and tests/test_assistant.py. Updated main,
models, engine/ai, static/app.js, USER_GUIDE and API_DOCUMENTATION.
English field matching, observed navigation and same-origin detail advice,
explicit application, sanitized provider markup and restricted CSS replies.
48 passed including Chromium local suggestions, mock provider success and
refusal, validation and network routing checks. No live account calls.
Local matching is heuristic. Remote suggestions cannot create arbitrary
workflow actions. Next 5B request controls, usage and provider adapters.
Remaining phases and Claude file intake remain open.

## Phases 4B and 4C | Run workspaces after 1373ea4

Added app/workspace.py, static/workspace.js and tests/test_workspaces.py.
Updated main, static app, styles, index, USER_GUIDE and API_DOCUMENTATION.
Authorized business and property mapping, dataset merging, geography and
availability filters, duplicate checks, attribution, business quality and
completeness, text suppression list and six export formats. 27 passed
including both Chromium workflows and real demo directory extraction.
No new tables in the user database. Suppression is per workspace request.
Direct government file intake and CSV/ZIP property sources await 2F recovery.
Next inspect remaining independent Phase 2 and 3 requirements and Phase 5.
No push, merge or tag. Stop on test failure, blocker or usage limit.

## Phase 4A | Cleaning run results after a85a929

New app/clean.py, static/clean.js and tests/test_clean.py. Updated main,
static app, styles and index, USER_GUIDE and API_DOCUMENTATION. Transform
and map fields, validate, deduplicate, filter and sort copies with temporary
SQLite storage. Preview counts and download in six formats. 32 tests passed
including Chromium at 390px, source preservation, export and recovery.
No migration. Draft rules last for the run view. Conservative email syntax,
ISO dates and explicit phone region. Browser clean downloads buffer a Blob.
Next 4B and 4C authorized workspaces on run data. Claude 2F still deferred.

## Phase 4F | Advanced exports after d91e539

Finished app/export.py, db, compare, main, static/app.js, engine spider
and worker changes. Added tests/test_advanced_exports.py and extended
test_history. Updated API_DOCUMENTATION, DATABASE_SCHEMA, USER_GUIDE,
TEST_REPORT, LIMITATIONS and the latest restrictions in CODEX_CONTINUATION.
Six disk-backed formats, selected and filtered rows, sanitized rules,
failed addresses and uncapped changed records. No migration. 81 tests
passed and 100k JSON Lines rows verified. Signed-in failures retain origin
only. No backfill for earlier runs. Temporary disk space required.
Next 4A run transformations. Defer Claude importer while independent
work remains. No push, merge or tag. Stop on test failure or blocker.

## Phase 4E | Historical comparisons after 96c28e5

Updated compare, db, main, static/app.js, API_DOCUMENTATION and USER_GUIDE.
New tests/test_history.py. Compare earlier completed snapshots of one
scraper, select multiple fields including price, display counts and cap
warnings. 32 passed including Chromium and real worker price changes.
Raw price comparisons include formatting differences. Full runs are loaded
in memory and the menu shows up to 500 snapshots. No migration.
Next independent 4A non-destructive transforms on run rows. Keep Claude
file importer and its dashboard on hold. Other phases remain open.

## Phase 4E | Scheduling after ddc3051

Added UTC one-shot and custom interval editing in models, main and static/app.js.
db.queue_due and jobs now claim and advance schedules atomically. No migration.
Updated USER_GUIDE and API_DOCUMENTATION. tests/test_schedules.py covers
competing claims, forced rollback, paused deferral, validation and Tokyo time
in Chromium. 36 passed and one ambiguous test locator failed. After narrowing
to the Repeat combobox all four schedule tests passed. Server must stay open.
Preserved separate 2d03b92 including _smoke_check.py. Next historical field
and price comparison. Other phases and 2F recovery remain open.

## Phase 7A and 7E | Regression and documentation at 6c79870

Full Windows suite 727 passed, 2 platform skips, zero failures (995.27s).
Updated TEST_REPORT, README and ARCHITECTURE. Added API_DOCUMENTATION,
DATABASE_SCHEMA, INSTALLATION, USER_GUIDE, SERVICE_SETUP and LIMITATIONS.
Checked 27 API method/path pairs with normalized ID placeholders and column
names against SQLite in memory. No live service or clean install assertion.
Open issue: scheduled creation and advancement need one transaction.
Next 4E scheduling and comparisons. Graduation diagrams, external checks,
other implementation and 2F recovery still open.

## Phases 4D and 3B | Run recovery after 671ffa9

Updated db, jobs, engine spiders and worker, vault, profiles, login, main,
static app and sessions, README and tests/test_recovery.py. Added atomic
encrypted HTTP/API page checkpoints, pause, explicit resume, interruption
handling, cancellation, manual verification with one retry and session renewal.
Existing meta table only. No migration. 52 targeted passes, then 18 including
POST and GraphQL, then 6 recovery passes including Chromium controls and
real worker 6 to 18 rows. Synthetic verification only. No live account tests.
Browser, detail and no-store runs replay with exact row deduplication.
Next run full regression, review scheduling and change comparison. Continue
holding 2F pending recovery. Remaining Phases 2–7 are open.

## Phase 3A | Cookie sessions after 17bb9aa

Added app/login.py, profiles.py, static/sessions.js and tests/test_profiles.py.
Updated vault, jobs, models, main, worker, guard, browserguard, browsercap,
spider, wizard, navigation and README. Encrypted profiles use existing meta
keys, no schema migration. Manual window, renew, delete, status checks,
encrypted preview payloads, same-origin guard and session picker. 63 passed
and 1 Unix-only permission test skipped. Then 32 passed including mock
HTTPS cookie capture in actual headless Chromium and proxy refusal. No real
account, headed MFA, SSO or paid service tested. Cookies only. Check actual
authorized sign-in separately. Next 4D job checkpoints and 3B manual pauses.

## Phase 3D | Workflow preparation after 186a025

Added engine/workflow.py and static/workflow.js, integrated in models,
jobs, main, browsercap, spider, static app/index/styles, demo routes
and README. Ordered steps, prefix tests, explicit confirmation, copies
without schedules, bounded CSS controls. 17 local tests passed across
workflow, picker and browser options. Rechecked 9 workflow tests after
button restrictions. Demo preview and worker agree. No migration or new
dependencies. Site scripts may have side effects, use only approved
controls. Data transformation/export and dataset steps remain separate.
Next 3A session handling and 3B manual reauthentication.

## Phase 3C | Visual column selection after 2e41a49

Added app/engine/picker.py, /api/pick in app/main.py and PickerRequest
in app/models.py. Wizard integration in static app.js, picker.js,
index.html and styles.css. README describes sample limits. Initial
whole-item XPath failed validation. Fixed and reran tests/test_picker.py
plus JSON tree and saved wizard checks, 5 passed. Chromium selected
a demo price, highlighted six matches and previewed at mobile width.
Sample is a controlled element view, not pixel-accurate. No live sites,
migrations or dependencies. Next phase 3D reusable browser steps.

## Phase 3E | Browser resources after d9e022e

Browser options in app/models.py, engine/spider.py, jobs.py, main.py and
static/app.js support visibility, individual resource blocking, bounded
timeouts and concurrency. app/processes.py reports live RSS, CPU time and
process count. README documents sampling limitations. 38 passed across
tests/test_browser_options.py, browser_guard, button_pages and the browser
cleanup regression. Real local headless worker and wizard tested. Visible
launch configuration checked only. No migrations, dependencies or external
services. Next 3C visual selection, then workflows and sessions.

## Phase 2D | Browser Next buttons after e45898c

app/engine/button_pages.py, detect.py, spider.py, app/models.py, main.py,
static/app.js and demo/routes.py support unique in-place Next buttons.
README explains restrictions. 19 local tests passed including existing
scroll and Load More. After tightening change detection, 25 passed in
tests/test_button_pages.py, test_page_parameter.py and test_smart_sources.py.
Real Chromium worker collected all 18 demo records or stopped at 7.
Results buffer until paging ends, bounded by response size. No new
dependencies or migration. No live tests. 2F remains on hold. Next
browser resource controls and monitoring (3E) before session work.

## Phase 2C | Smart structured sources after 9816fa2

app/engine/smart.py, app/main.py and app/static/app.js reuse a GET probe
for JSON, JSON-LD or embedded records and activate the JSON tree. Added
navigation, directory and API metadata guidance. README and
tests/test_smart_sources.py updated. Local tests initially misclassified
homepage links and JS shells. After JS fix 19/20 passed including Chromium
and demo preview. Corrected body > a heuristic, 9 focused checks passed
including the remaining failure. No schema/dependency changes or live sites.
2F selection remains on hold. Next 2D JS-only Next controls.

## Phase 2B | Multi-level detail extraction after 973f8ab

Added one to three hops, exact HTTPS permissions, detail limits, pending
row accounting and nonempty merges. Updated engine details/extract/spider,
guard/browsercap/worker, jobs, models, main, app.js, demo routes, README
and architecture. tests/test_details.py plus extraction, spider, network
and integration regressions passed 60/60. Chromium initially rejected the
guard proxy. Fixed local challenge handling and verified redirect refusal
and no proxy login forwarded to the test site. Local fixtures only.
No migration, dependencies or user action. Shared field set across levels.
Next 2C Smart JSON and navigation guidance. 2F recovery hold unchanged.
Use git log -1 for the checkpoint commit.

## 2026-12-19 | Current checkpoint, Phase 2A Windows verification

After 64b2145, fixed Windows log lifetime in app/main.py and byte-stable
CA bundle writes in app/tls.py. See TEST_REPORT.md. Baseline finished
646 passed, 2 failed, 2 skipped. Both failures passed after fixes in a
five-test rerun. Combined regression suite 114 passed. No clean final
full run yet. No database migration. No release, push or merge.

Next implement 2B multiple detail levels with explicit host permissions
and redirect checks. Continue 2C recommendations, 2D JavaScript Next,
then phases 3-7. Keep 2F on recovery hold. Cloud integrity cause unknown.
Earlier "underway" notes below are historical. Run git log -1 for HEAD.

## 2026-12-19 | Phase 2B runtime limit

After 17a0f80, optional max_runtime_seconds is enforced by app/jobs.py
using a monotonic deadline on app/processes.py Worker. Updated app/models.py,
app/static/app.js and README.md. Existing configs default to 0 (off).
No migration. 12 passed across tests/test_runtime_limit.py, run_integrity,
page_parameter and browser cancellation cleanup. Real worker timeout tested.
Full baseline still in progress. Next diagnose failures, then multi-level
detail extraction and domain authorization. 2F remains on recovery hold.

## 2026-12-19 | Phase 2 reliability / 4D job state

After 4eb03c2, app/db.py now guards row and page writes against stopped
or deleted runs in SQL. app/jobs.py handles missing runs and OS launch
errors. tests/test_run_integrity.py covers late writes, launch failures,
40 concurrent writes with five unique rows, integrity and foreign keys.
24 passed across that file, test_secret_flow and test_page_parameter.
Temporary databases only, no schema change. This does not establish the
cause of the reported cloud failure. Diagnose the baseline failure next.

## 2026-12-19 | Phase 2D page-number override

After ddb6d41, added html_page_param to app/models.py, app/static/app.js,
app/engine/extract.py and spider.py. Documented in README.md. Existing
configs default to link detection with no migration. 44 tests passed
(test_page_parameter, test_engine, test_spider), including a Windows
worker run with two pages and 12 rows and a Chromium edit-screen check.
Full baseline suite still running with at least one failure. Diagnose
before release. JS-only Next and remaining 2B/2C work still open.

## 2026-12-19 | Phase 2E / 3B rate limits

After 15ce07c, app/engine/ratelimit.py handles non-ASCII numeric headers
and excessively long waits safely and preserves longer downloader delays.
tests/test_ratelimit.py passed 27 tests (simulated downloader). No schema
changes. Full suite and remaining 2D work next. Recovery holds below apply.

## 2026-12-19 | Phase 2 recovery and 2D pagination

Base f90e36d on feature/scrapedesk-v2. See git log -1 for latest commit.
AGENTS.md and CODEX_CONTINUATION.md capture current instructions. No
CONTINUATION_PLAN.md or stash. Preserve untracked _smoke_check.py.
Read-only SQLite 3.50.4 integrity_check returned ok and foreign_key_check
found zero violations. No migration. Intermittent cloud issue unresolved.

Defer 2F pending recovery. No local Data file UI, CSV/Excel/JSON/XML/ZIP/PDF
import pipeline, import previews, mapping, filtering/sorting or corresponding
import tests found. Existing API JSON, exports, worker-related tests,
API end-to-end and browser tests predate the reported cloud work. Cannot
identify cloud-only test deltas, 1,385 passes or remaining failure without
that revision. Do not access Claude's private environment or duplicate 2F.

Installed requirements-dev.txt in .venv after missing graphql blocked
collection. Full suite underway with isolated server. app/engine/extract.py
and spider.py now skip disabled links and Load More controls. 38 tests
passed in tests/test_engine.py and test_spider.py including Chromium.
Next check suite results, URL page parameters and JS Next. 2B, 2C,
2F and phases 3-7 remain open. Older entries below are historical.

## Previous handoff

Last updated: 2026-12-17, at the end of milestone 2E (API and JSON) and of the certificate work that finishes the security items of 2A.

On 2026-12-17 the user approved working through every remaining milestone without waiting for approval after each one ("Full Development Authorization"). **Pushing to GitHub and merging into `main` still need the user's approval**, and nothing has been pushed.

**To resume after an interruption** (computer off, session ended, usage limit): read this file, then run `python scripts/checklist.py next` (the open rows of `CHECKLIST.md`) and `git log --oneline -15` on `feature/scrapedesk-v2`. Section 10 says what to do next. Checks that only the user's PC can do are in `PC_TEST_GUIDE.md`.

## 1. Current phase

**Phase 2 - Core scraping engine improvements (in progress).** Left in Phase 2: 2F (files and datasets), the missing parts of 2B, 2C and 2D, and the Phase 2 acceptance check. Phases 3 to 7 have not started.

Phase 1 (audit and recovery) is closed: 1A is done, and 1B's architecture snapshot is section 13 (`ARCHITECTURE.md` still describes version 1.0 and is rewritten in 7E).

## 2. Current milestone

**2E - API and JSON extraction: finished and committed.** The security items of 2A (certificate checks, size limit in Browser mode) are finished in the same commit. **Next: 2F - File and dataset extraction.**

Branch: `feature/scrapedesk-v2`. The application is local-only (it listens on `127.0.0.1`).

## 3. Features: completed, partly done, remaining

### Phase 2 milestone status

| Milestone | Status | What is true today |
|---|---|---|
| 2A Bug fixes and security | **Done and approved** (ee96e74, plus this commit) | The ten items of the approval message, and the follow-up: Fast mode now **verifies HTTPS certificates**, always, with no switch to turn it off (section 15); Browser mode counts every response, HTTPS included, and cuts off one that is too big. Not tested: anything that only happens on Windows (the user ran the 2A build on their PC and it worked), and any live website. |
| 2B Deep scraping | **Mostly done** (e2bdb8f) | Follows one level of detail links, merges detail fields into the listing row, same site only, visited-URL and loop guards, falls back to the listing row if a detail page fails, preview of detail pages, email and phone field types. Every detail request uses the same network safety check. **Missing:** more than one level, explicitly authorized external domains, maximum run time. |
| 2C Smart Mode | **Done for the two web engines** (cdbac13) | Looks at the address once, picks Fast or Browser mode and explains why. Blocks and CAPTCHAs stop the run and never switch the engine. JSON and downloadable files are recognised and reported only. **Missing:** choosing the API and File engines, "recommend an official API", and the "this is only a homepage / menu / download directory" warning. |
| 2D Advanced pagination | **Mostly done** (bcad085) | Next links, numbered pages, Load more (auto-detected), infinite scroll, repeated-page guard, duplicate rows dropped, page and item limits, live counters. For APIs: page, offset, cursor and Link-header paging (2E). **Missing:** page addresses built from a pattern (`?page=2`) for HTML pages, a disabled "Next" link check, JavaScript-only Next buttons. |
| 2E API and JSON | **Done** (this commit) | POST requests (only after a confirmation box), JSON / form / read-only GraphQL bodies; bearer, API key (header or address), Basic and custom logins; JSON from the answer, from JSON-LD, or from a script inside a page; a clickable JSON tree to pick the list and the columns; status, time, size and headers of the answer on screen; page, offset, cursor and Link-header paging with the page value in the address or in the body; "too many requests" handling (wait, slow down, give up with a reason); credential errors that name the login; request validation. Tested on the practice website only (section 6). |
| 2F Files and datasets | **Not started** | No CSV / XLSX / JSON / XML / ZIP / PDF import yet. Every download must use `netguard.guarded_download`; `tests/test_single_door.py` fails if any other code makes an outgoing request. |

Phases 3 to 7 (browser automation, data management, AI / DataImpulse / official APIs, dashboard redesign, final testing and release) are **not started**.

### Completed features (version 1.0, on `main`, commit 6eecf77)

- Dashboard with a scraper wizard: address, auto-detect, fields, preview, save.
- Fast mode (Scrapy over plain HTTP) and Browser mode (Playwright / Chromium), scrolling and "Load more".
- Runs in the background, at most 2 at a time, with live status, stop button, logs.
- Schedules, and change detection between two runs (added, removed and changed rows).
- Export to CSV, JSON and Excel, with protection against spreadsheet formula injection.
- robots.txt obeyed by default; blocks and CAPTCHAs are reported, never bypassed.
- Optional AI field suggestions (OpenAI-compatible service or Ollama) and optional proxy (DataImpulse), both off unless set in `.env`.
- Built-in practice website for tests, Windows and Linux launchers, 43 automated tests.

### Completed on the branch (committed)

- 460c916: the two 2A bug fixes (orphaned log file, schedule drift).
- e2bdb8f: deep scraping (2B), email and phone field types.
- cdbac13: Smart Mode (2C).
- bcad085: advanced pagination (2D).
- 0768db6: work in progress of 2E, saved after the PC shutdown.
- 747c490: `PROGRESS.md`, `CHANGELOG.md`, `DEVELOPMENT_PLAN.md`.
- ee96e74: milestone 2A security (network safety, process cleanup, encrypted API keys).
- The commit that contains this version of this file (`git log -1 --format=%h -- PROGRESS.md`): certificate verification and the Browser-mode size cap (finishing 2A), milestone 2E, `CHECKLIST.md`, `PC_TEST_GUIDE.md`.

## 4. Modified files

This commit, against ee96e74:

- **New in `app/`:** `tls.py` (which certificate authorities are trusted), `engine/browsercap.py` (size limit per response in Browser mode), `engine/apirequest.py` (POST and GraphQL rules, request bodies, Link header, login messages), `engine/ratelimit.py` ("too many requests" handling), `static/api-tools.js` (response bar, JSON tree, login helper).
- **Changed in `app/`:** `config.py`, `engine/guard.py`, `engine/spider.py`, `engine/worker.py`, `engine/api_spider.py` (rewritten), `engine/api_extract.py`, `models.py`, `jobs.py`, `main.py`, `redact.py`, `vault.py`, `demo/routes.py` (practice APIs), `static/app.js`, `static/index.html`, `static/styles.css`.
- **Changed elsewhere:** `run.py`, `requirements.txt` (`certifi`, `graphql-core`), `.env.example`, `README.md`, `PROGRESS.md`, `CHANGELOG.md`.
- **New project files:** `CHECKLIST.md` (every requirement of the plan with a status), `scripts/checklist.py` (keeps it up to date), `PC_TEST_GUIDE.md`.
- **New tests (9 files):** `test_tls.py`, `test_browser_cap.py`, `test_api_requests.py`, `test_api_spider.py`, `test_json_tree.py`, `test_ratelimit.py`, `test_api_e2e.py`, `test_api_ui.py`, `test_checklist_tool.py`; helper `certs.py`. Changed: `conftest.py`, `netsupport.py` (the test server answers POST), `test_redact.py` (two tests added). No test was removed or weakened.

Not part of any commit: `_smoke_check.py` (a scratch script in the project folder on the PC, to be deleted by the user).

## 5. Database migrations

**No new migration.** The database is still at `PRAGMA user_version` 1 (the 2A migration, `app/migrations.py`, which encrypts saved API keys). The new request settings are optional fields inside each scraper's JSON settings, with defaults that match the old behaviour, so saved scrapers load and run unchanged.

Checked on 2026-12-17 on a copy of the real database from the PC (5 scrapers, 6 runs, 202 rows): every saved scraper passes the new validation with the new fields at their defaults, the app starts on it, `/api/stats` and all five scraper pages answer, and a run exports. The copy was only in the cloud scratch area (deleted after the check); it was never committed or delivered.

Dependencies of the earlier migration (all pinned in `requirements.txt`): `psutil==7.2.2`, `keyring==25.7.0`, `cryptography==50.0.1`. New in this commit: `certifi==2026.10.18` and `graphql-core==3.3.2` (both pure Python, so no Windows wheel problem). The next `start.bat` installs them; this is untested on the PC (`PC_TEST_GUIDE.md`, section B).

## 6. Test results

All numbers are from the cloud copy of the project (Linux, Python 3.13, 2 CPU cores), 2026-12-17. **No test ran on Windows or against a real website.**

- **Complete suite: 642 passed, 0 failed** (535 s, 8 min 55 s), on a snapshot of the code taken before `test_checklist_tool.py` was added. `test_checklist_tool.py` (8 tests) passes on its own, so the suite now has **650 tests**.
- Before this session's work the suite had 423 tests. All of them are still there and pass; none was changed except by adding tests. The original 43 tests of version 1.0 and the 84 that passed before 2A are among them.
- New since 2A (227 tests): `test_tls` 35, `test_browser_cap` 10, `test_api_requests` 46, `test_api_spider` 33, `test_json_tree` 22, `test_ratelimit` 25, `test_api_e2e` 28, `test_api_ui` 18, `test_checklist_tool` 8, and 2 more in `test_redact`.
- What the new tests use: a local test server with a real certificate authority created for the test (expired, wrong-name, self-signed and untrusted certificates), real worker processes, a real headless Chromium (size limits, and the dashboard's JSON / API screen: method, body, logins, tree, saved login), and the practice website's APIs started with the app (a POST search with a bearer token, GraphQL with a cursor, Basic and API-key logins, a Link-header list, awkward names, JSON hidden in a page, "too many requests" with a Retry-After). **They test the code against controlled servers; they do not show how a real service behaves.**
- A browser test found one real problem during this milestone: a server that echoes the login back would have shown it in the sample rows on screen. Fixed (`redact.hide_known`) and covered by tests.
- Syntax checks: `python -m compileall`, `node --check` on both scripts.
- **Not tested, and why:**
  - **Windows.** The Windows certificate store and `TRUST_SYSTEM_CERTIFICATES`, Credential Manager, process-tree cleanup, `start.bat` installing `certifi` and `graphql-core`. Exact steps are in `PC_TEST_GUIDE.md`.
  - **Real websites and real APIs.** Nothing in this milestone went to the internet. The version 1.0 real-site runs (books.toscrape.com, quotes.toscrape.com/js, Wikipedia, and the two directories the user tried) were not repeated on 2.0; the plan schedules real-world tests in 7B. A real public API check (GitHub) is in `PC_TEST_GUIDE.md`, section E.

## 7. Known bugs and security gaps

| Problem | Why it matters | Planned fix |
|---|---|---|
| `.env` holds `PROXY_URL` (with its password) and `AI_API_KEY` as plain text. The file is ignored by Git, and the values are hidden in logs and errors, but the file itself is readable by anyone who can open the project folder. | Local exposure only. | Phase 5 (credentials and connectors). |
| If the computer has no credential store, the encryption key is kept in `data/.secret_key` next to the database. | Anyone who can read the `data` folder can read both. The dashboard says which one is in use. | Documented. Use `SECRET_STORE=os` to refuse the file fallback. |
| Copies of the database made **before** 2A (backups, other disks) and free disk space can still contain API keys that were saved in plain text. | The migration cleans the live database only. | The user should replace keys that matter and delete old copies. |
| Browser mode does not measure responses of frames from other sites and of web workers one by one (Chromium reports them on separate connections). Their bytes still count towards the limit for the whole run. A single response can overshoot the limit by the few megabytes already on the way. | A large file from a third-party frame could be received up to the run limit. | Accepted limit, stated in `app/engine/browsercap.py`. |
| On a network that inspects HTTPS (many companies and universities) Fast mode refuses every HTTPS site until the inspection certificate is added with `CA_BUNDLE` or `TRUST_SYSTEM_CERTIFICATES=1`. The error says so in plain words. | Looks like a ScrapeDesk fault; it is the correct refusal. | Documented in `.env.example` and the error text. |
| NAT64 addresses (`64:ff9b::/96`) are allowed only when the IPv4 address inside is public. | None known. | None. |
| A run interrupted by closing the app is marked "failed" on the next start. It cannot resume. Rows already saved are kept. | Long runs restart from the beginning. | Phase 4 (job management). |
| Smart Mode still only chooses between Fast and Browser. | A JSON or file address is reported but not run by "Smart". | Completed after 2F (Smart Mode for all four engines). |

Closed in this commit (were listed here before): Fast mode did not check HTTPS certificates; Browser mode could not measure HTTPS responses one by one.

## 8. Known limitations

- Local, single-user app: it listens on `127.0.0.1` by default. The `HOST` setting can change this; leave it alone.
- Scrapers cannot target this computer or a private network (on purpose). The only exceptions: the built-in practice website (`/demo` and `/robots.txt` on ScrapeDesk's own port) and the proxy address in `PROXY_URL`. Tests have their own explicit exemption (section 15).
- Browser mode accepts only `http://` and `https://` proxy addresses.
- POST requests exist only in JSON / API mode, only after the person confirms that the request just asks for data, and never for GraphQL mutations. A POST is never sent on to another site after a redirect. Web pages (Fast and Browser mode) are loaded with GET only.
- Same-site check compares the exact host name. Deep scraping goes one level deep, same site only.
- No browser logins, no CAPTCHA solving, no paywall bypass (by design). API logins are bearer tokens, API keys, Basic and custom headers.
- A rate-limited site is waited for at most `RATE_LIMIT_MAX_WAIT_SECONDS` (120 s) at a time and at most `RATE_LIMIT_RETRIES` (3) times; then the run stops and says why.
- No file import yet (2F). JSON and file addresses are detected by Smart Mode but a file address cannot be run.
- `ARCHITECTURE.md` and `README.md` describe version 1.0 plus short notes. The app still reports version `1.0.0`.
- GitHub itself was not checked from here. Whether the repository is public or private is unknown to this file.

## 9. Latest Git commit

The commit that contains this file, on `feature/scrapedesk-v2`: `git log -1 --format='%h %s' -- PROGRESS.md`.

- `main` and `origin/main` are both at `6eecf77` ("ScrapeDesk first version").
- The branch is ahead of `main` by the commits in section 3, and it exists only on the user's PC.

## 10. Next development action

1. **2F - File and dataset extraction** (plan lines 437 to 483): local file upload and authorized remote datasets, through `netguard.guarded_download`. CSV, TSV, XLSX (sheet choice), JSON, XML (no unsafe entities), ZIP (member choice; zip-bomb, path-traversal and memory limits), PDF (text and tables; OCR only flagged and optional). Preview, column choice, search, filter, sort, dedupe, field mapping, export, encoding and delimiter detection, formula-injection guard. Government dataset pages are recognised as download pages, not listings.
2. Then finish **2B** (more than one level, authorized external domains, maximum run time), **2C** (all four engines, official-API recommendation, homepage/menu/download-directory warning) and **2D** (URL-pattern and offset paging for HTML, disabled Next), verify the Phase 2 acceptance criteria, and write the Phase 2 completion report.
3. Continue with Phase 3 onwards in plan order. After every milestone: targeted tests, the full suite at the milestone boundary, `PROGRESS.md`, `CHANGELOG.md`, `CHECKLIST.md`, a local commit.

## 11. Required user decisions

None block the work. Open items:

1. **Keep the GitHub repository private.** The user asked for this "if possible". It is done on GitHub under Settings, General, Danger Zone, Change visibility. It was not changed and cannot be checked from here.
2. **Push to GitHub.** Nothing is pushed without approval. When the user wants it: from the PC, `git push -u origin feature/scrapedesk-v2` (remote `https://04-saeed@github.com/04-saeed/scrapedesk.git`).
3. **Delete the scratch file `_smoke_check.py`** from the project folder on the PC.
4. **Run the PC checks** in `PC_TEST_GUIDE.md` when convenient, and report what happened (never paste a password or key).

Decided: certificate checks in Fast mode are always on, with no per-scraper "allow a broken certificate" switch (the authorization message forbids weakening TLS verification to make a site work).

## 12. Required external credentials and services

None are required for the current work. The core app runs without paid services.

- Optional: a DataImpulse proxy address (`PROXY_URL` in `.env`); an AI service key or a local Ollama (`AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` in `.env`).
- API keys and tokens for sites that need them are typed into the scraper form (JSON / API mode) and stored encrypted. **Nobody should paste a password or key into the chat.**
- Later phases only: keys for official APIs used by connectors (Phase 5; the list with free alternatives and prices will be `SERVICE_SETUP.md`).
- A GitHub sign-in on the PC is needed to push.

## 13. Architecture snapshot (checked against the code, 2026-12-17)

- **Backend:** FastAPI app `app/main.py` with 18 routes under `/api/` (meta, stats, scrapers, runs, run items / changes / log / export, detect, preview, ai-suggest, run, stop). In JSON / API mode `detect` and `preview` also return the answer's status, time, size and headers, and `detect` returns a pruned tree of the answer. Middleware: state-changing API calls need an `X-ScrapeDesk: 1` header; `nosniff` on every response; Content-Security-Policy on the dashboard page. Error responses pass through the redaction module. Settings come from the environment (`app/config.py`). Data shapes are Pydantic models in `app/models.py`.
- **Frontend:** plain JavaScript single page (`app/static/app.js`, `api-tools.js`, `index.html`, `styles.css`). No build step.
- **Database:** SQLite in `data/scrapedesk.db`, WAL mode, `user_version` 1. Tables: `scrapers` (JSON config, schedule), `runs` (status, counters, copy of the config used), `items` (one JSON row per record, duplicates dropped per run by hash), `secrets` (encrypted API keys per scraper), `meta`.
- **Engines:** Scrapy over HTTP and Scrapy + Playwright for Browser mode (`app/engine/spider.py`); API / JSON engine (`api_spider.py` with `apirequest.py` for request rules, `api_extract.py` for reading JSON); field extraction (`extract.py`); auto-detect (`detect.py`); Smart Mode decision (`smart.py`); "too many requests" handling (`ratelimit.py`).
- **Network safety:** `app/netguard.py` (rules, resolver, safe download), `app/tls.py` (trusted certificate authorities), `app/engine/guard.py` (Scrapy middleware, resolver, size budget, redirect rules), `app/engine/browserguard.py` (Chromium goes through a local checking proxy), `app/engine/browsercap.py` (size limit per response in Chromium).
- **Job execution:** a Dispatcher thread (`app/jobs.py`) starts one worker process per run (`python -m app.engine.worker run <run_id>`), at most 2 at a time; `app/processes.py` starts and stops each worker together with its browser. Stop = polite stop of the whole family, then force. On start-up, leftovers of an earlier session are stopped and runs left "queued" or "running" are marked failed.
- **Scheduling:** `schedule_minutes` per scraper and `next_run_at`; due scrapers are queued, and a scraper that is already running is not queued again.
- **Export:** CSV, JSON, XLSX (`app/export.py`) with a formula-injection guard; change detection between runs in `app/compare.py`.
- **AI:** optional OpenAI-compatible selector suggestions (`app/engine/ai.py`); off without a key.
- **Proxy:** optional (`app/engine/proxy.py`); ignores proxy settings of the environment and of Windows; tells proxy errors apart from site errors.
- **Secrets:** `app/vault.py` (encryption, key storage), `app/redact.py` (hiding), `app/migrations.py` (upgrade).
- **Project tools:** `CHECKLIST.md` with `scripts/checklist.py`; `PC_TEST_GUIDE.md`.

## 14. What this milestone checked, and what it did not

Checked: the full test suite; that the five saved scrapers and their data of the real database still load, that the app starts on a copy of it and exports; the practice website's APIs by hand through the dashboard in a browser; the code paths of every outgoing request (`tests/test_single_door.py`).

Not checked: Windows behaviour; `start.bat` on the PC; any live website or API; GitHub; a rewrite of `ARCHITECTURE.md`.

## 15. Security model

**Network rules (one door).** Every outgoing request is checked by `app/netguard.py` before it is made.
- The address must be `http` or `https`, with no user name or password in it.
- A host name is looked up; **every** answer must be a public address. IPv4 and IPv6 are both checked. Refused: loopback (this computer), private networks (documentation ranges included), link-local (where cloud metadata services live), shared (carrier) space, multicast, reserved and unspecified addresses, and IPv6 forms that hide an IPv4 address (mapped, 6to4, Teredo, NAT64). Odd spellings of an IPv4 address (`2130706433`, `0x7f.1`, `0177.0.0.1`, `127.1`) are read the way browsers read them before the check.
- The connection uses the address that was checked (the lookup is pinned), so a host name cannot answer "public" to the check and "private" to the connection (DNS rebinding).
- Every redirect is checked again before it is followed, and the number of redirects is limited (`MAX_REDIRECTS`, default 5).
- The same checks cover Fast mode, Browser mode (Chromium cannot reach the network except through the local checking proxy, which applies the rules to every request, including page scripts and WebSockets), API mode, detail pages of deep scraping, and the page loads behind Test, Auto-detect and AI suggestions. The AI service address and the proxy address are set by the owner in `.env`; they are not checked (a local Ollama is a normal choice).
- Scrapers saved by an older version are checked again when they run; a bad address stops the run with a plain-language message.
- Exceptions, all explicit: the built-in practice site on ScrapeDesk's own port, only below `/demo` and at `/robots.txt`; the host and port of `PROXY_URL`; and for the tests only, `SCRAPEDESK_TEST_ALLOW_LOCAL`.
- `tests/test_single_door.py` scans the code and fails if anything other than the approved modules makes an outgoing request.

**HTTPS certificates.** Fast mode checks the certificate of every HTTPS site (`app/tls.py`); Browser mode has always done so. There is no setting, per scraper or in `.env`, that turns the check off or accepts a broken certificate. Fast mode trusts the same public authorities everywhere (the list of the `certifi` package), plus, only if the owner sets them, the authorities in `CA_BUNDLE` and, with `TRUST_SYSTEM_CERTIFICATES=1`, those the operating system trusts. Those settings only add trust; a certificate that does not verify is never accepted. Proxy settings of the environment and of Windows are ignored; only `PROXY_URL` is used. A refused certificate is explained in plain words (expired, wrong name, self-signed, untrusted issuer).

**Limits.** `MAX_RESPONSE_MB` (default 20) for one page or API response, `MAX_DOWNLOAD_MB` (500) for one downloaded file, `MAX_RUN_MB` (1024) for a whole run, `REQUEST_TIMEOUT` (30 s), `MAX_REDIRECTS` (5). Values are checked while the body is streamed in, so a response with a false `Content-Length` or a compressed "bomb" is cut off; in Browser mode every response, HTTPS included, is counted through Chromium's DevTools interface (`app/engine/browsercap.py`). Bad values in `.env` are ignored with a warning and the default is used.

**Requests with a body (2E).** A POST is only sent when the person has ticked the box that confirms it only asks for data; this is checked when saving, when testing and again when the run starts. GraphQL text is parsed (`graphql-core`) and refused if it contains a mutation or a subscription. A request with a body is never sent on to another website after a redirect, and a login header or parameter is only ever sent to the site the person typed (never after a redirect elsewhere). The page's JSON-in-script reading never runs the script: it only reads its text.

**Too many requests.** On HTTP 429 (or 503 with a Retry-After) ScrapeDesk waits as long as the site asks, up to `RATE_LIMIT_MAX_WAIT_SECONDS`, doubles the delay and drops to one request at a time, and gives up after `RATE_LIMIT_RETRIES` tries with a plain message. A site that asks for longer than the limit ends the run at once. It never tries to get around the limit.

**Processes.** Each worker is started with a private token in its environment and recorded in `data/workers/`. Stopping, deleting a scraper, closing the app, or the next start-up stops the worker and everything started under it (Chromium and its helpers), found by the token and by the process tree. A process that merely looks similar, or a reused process id, is never touched. Chromium is started without API keys or proxy settings in its environment.

**Secrets.** Header and parameter values of API scrapers are secrets. They are encrypted (Fernet) with a key kept in the operating system's credential store, or in `data/.secret_key` when there is none (`SECRET_STORE=auto|os|file`). The settings keep only `********`. A worker receives its keys on standard input; they are never written to a file, a command line or the environment. If the key is lost, the app says so and asks for the values again; it never replaces another program's key.

**Redaction.** `app/redact.py` hides registered secret values (in every spelling: raw, percent-encoded, JSON-escaped, and the token part of `Bearer ...` or the user and password inside `Basic ...`), configured proxy and AI keys, and common patterns (`Authorization`, cookies, `api_key=...`, `Bearer ...`, passwords in addresses, AWS, GitHub, Slack and Google keys, JWTs, private-key blocks). It is used for logs, run messages, error responses, Test output and worker output. Sample rows shown on screen hide only the exact secrets (`hide_known`), so a server that echoes the login back does not show it, while a column that is merely called `token` stays readable. `redact_data` is ready for the diagnostic report of milestone 6F.

**Local testing.** Tests run local servers, so the guard has one explicit test-only exemption: the environment variable `SCRAPEDESK_TEST_ALLOW_LOCAL` (a list of `host:port`). It is read at the moment of each request, only exempts the listed ports, and `run.py` prints a warning on the error stream when it is set. The suite sets it to `127.0.0.1:1` (a port nothing listens on); individual tests add the one server they need. Tests also use `SECRET_STORE=file` and a throw-away data folder, so they never touch the real credential store or the real `data/` folder. The tests that need certificates create their own certificate authority and tell the app to trust it through `CA_BUNDLE`, the way a person would.

## Phase 5 - Apify saved dataset import
app/fsbo_router.py, app/main.py and app/static/workspace.js add background import,
address normalization and CSV downloads. See ARCHITECTURE.md and SERVICE_SETUP.md.
tests/test_fsbo_router.py, listing panel and docs passed (25 tests, mocked provider).
Live proxy Actor excluded. Next verify with an authorized dataset and check field coverage.
