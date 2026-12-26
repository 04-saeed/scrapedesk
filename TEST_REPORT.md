# ScrapeDesk Windows verification, 2026-12-25

## FSBO review on Windows

The initial targeted run had 29 passes and one review dialog failure.
The corrected listing panel suite passed 5/5 including Chromium, manual
evidence and filtered Excel export. A separate live RentCast test (#12)
read one page of 100 Los Angeles multifamily listings. All 100 reported
representation and MLS numbers. The local API returned 100 agent-listed
rows, zero after exclusion, and 500 Unknown rows for unchanged run #11.
No other live pages were requested. No full regression rerun for this change.

## Web components and news records: Linux run, not a Windows run (2026-12-25)

This section is a Linux result. This session ran nothing on Windows and contacted no live site.

Environment: Ubuntu 24.04 container, two cores, no internet, CPython 3.14.6, Playwright 1.63.0 with its Chromium,
scrapy 2.20.0, scrapy-playwright 0.0.48, parsel 1.12.1 and lxml 6.1.3 (`requirements.txt` pins 6.2.1).

**Full suite: 1,938 passed, 0 failed, 2 skipped in 1,689.78 s (28m 09s).** Command:
`python -m pytest -q --tb=short -p no:cacheprovider -rs`, run once. Both skips say "needs a Git checkout" (the cloud
copy is not a Git repository); they run on the PC. After that run one test
(`test_the_copy_runs_no_script_calls_no_constructor_and_fetches_nothing`), a few lines of documentation and the
wording of two guide sentences were added. `tests/test_components.py` (11 tests) and `tests/test_docs.py` (18 tests)
were run again and pass. `ruff check --select F,E9` is clean for every changed file; the two older unused imports in
`app/clean.py` and `tests/test_browser_guard.py` are not part of this change.

The new tests against the code before the change (60edb09 with the practice page and the new tests added):

- `tests/test_component_pages.py`, 10 tests: 10 failed before, 10 pass now. Before: Smart Mode gave no suggestion for the
  catalogue, the plain snapshot held none of the cards, the first-page preview found 0 records instead of 6, and every wait
  or click on a list answered "Step 1 (wait) failed. Check the selector and timeout." (it was not a timeout).
- `tests/test_adjacent_rows.py`, 11 tests: 8 failed before, 3 passed before (they guard what must not change), 11 pass
  now. Before: the headline of the Hacker News shaped page was the vote address
  (`https://news.example.org/vote?id=1001&how=up&goto=news`) and the columns were only title, link, rank, sitebit and
  sitestr.
- `tests/test_components.py`, 11 tests, new module: 11 pass.

What the new tests cover: the practice page `/demo/components` read by a real Chromium through the API (three nested
open roots, a closed root that stays unread, late drawing, Smart Mode, the visual sample, Load more, a Next button,
deep scraping into component detail pages, first-page preview, workflow waits and clicks with their three explanations),
size and depth limits that refuse instead of truncating, a challenge marker that a component hides, a page that cannot be
read at that moment, a disabled Load more button inside a component, an inert copy (no script runs, no custom element is
built, nothing is requested), and a Hacker News shaped page (headline, relative and `<base>` links, the row below each
story, requested columns kept, missing and partly empty columns explained).

Not shown by this run:

- Windows. The earlier Windows session (its log was supplied by the user) reported the live results below; they were not
  repeated here and are not in `LIVE_RESULTS.md`: the robots.txt of data.wake.gov allows `/search` with a 60 second crawl
  delay; the Wake County search page showed 12 of 108 datasets and the Windows check found 12 cards with title, link and
  snippet, and the visual sample worked; the headline links sampled began with `/maps/`, so a path filter for `/datasets/`
  matched nothing; Hacker News returned 30 stories with six columns.
- The new tests on Windows and the live checks of this change: commands G6b and G6c in `PC_TEST_GUIDE.md`.

## Final Windows run including subprocess isolation

**1,896 passed, 0 failed, 13 skipped in 1,511.33 s (25m 11s).**
The same full pytest command and skip reasons as below apply. After the
first passing run a backup comparison identified a refreshed generated TLS
bundle containing a fixture certificate. The test helper set Python paths
but a child interpreter inherited the default data directory. Restored
the original bundle from backup. The fixture now sets DATA_DIR in the
environment and isolates SCREEN_DIR. A real TLS probe checks where its
bundle was written. Targeted run had 114 passes and one skip. After the
full rerun all 26 original files, including the database and .env, matched
the backup byte for byte. SQLite also created shared-memory and empty
WAL files. Integrity check returned ok and foreign key check had no rows.

## Final Windows regression after package review

On feature/scrapedesk-v2 with the verified 528f7e7 update and review fixes,
`.venv\Scripts\python.exe -m pytest -q --tb=line -rs` exited 0.
**1,895 passed, 0 failed, 13 skipped in 1,543.39 s (25m 43s).**
Eight skips require optional Tesseract. Five cover Unix permissions,
SIGKILL and graceful worker termination unavailable on Windows. All six
original failures passed. The final isolated Windows installation passed
both checks again in 85.88 s with the revised launcher.

The separate [public cases](LIVE_RESULTS.md) total 17 passes, one robots
skip and one service failure. USDA FoodData Central detected fields and
returned 50 records with its public demo credential. The NASA metadata
request encountered a timeout and HTTP 503. Its disposable test harness
also encountered a temporary Windows log lock during cleanup. The test
worker exited. No success is claimed for that source. The USDA harness
waited for the worker record to retire before shutting down.

## Windows package evaluation after 528f7e7

Windows 11, Python 3.14.0, existing project virtual environment. All
95 entries passed size and SHA-256 checks. Original ZIP SHA-256
309d144398cd4065dc5965ca8e2b1027dadd6c3308dd0aaece9e47b4e8667453.
The initial full suite had 1,883 passes, six failures and 13 skips
in 1,568.49 s. Missing OCR path, three Linux font assumptions, Windows
ZIP normalization and the monitor's 5 s assertion were addressed.
219 targeted checks passed, seven skipped in 70.61 s.

- G2 through G5. 60 initial security passes. Git ignored private paths.
  Clean installation passed both tests in 94.54 s after a Chromium
  connection reset on the first attempt. pip check passed. The PyPI
  scan exited 1 with 89 checked, one Pillow advisory and zero unverified.
  The launcher refused HOST=0.0.0.0 before starting.
- G6. [Live report](LIVE_RESULTS.md) includes six passes and a robots
  skip in 65.54 s, five more data and pagination cases in 40.64 s,
  two NYC classification cases in 22.98 s and three saved public examples
  in 28.33 s. No identifying fields were requested from NYC.
- G7 through G9. Disposable startup and real Chromium dashboard. Eleven
  examples listed, eight offline saves and eight repeat skips. Fast shop
  had 18 rows in three pages without a picture. Load More had 18 rows
  and a rendered 1280 px image (HTTP 200). The original scripted image
  wait failed and direct image inspection passed on a fresh run. Ten
  demonstration PNGs were regenerated outside Git.
- Generated CSV 50,000 rows in 3.215 s, JSON 50,000 in 3.678 s and
  XLSX 20,000 in 4.488 s. Sampled peak RSS was 92.8, 99.7 and 103.9 MiB.
  One local trial each, concurrent with the regression run. No extrapolation.

## Final Linux regression of the 2.0 tree after 528f7e7 (Linux, not Windows)
Ubuntu 24.04.5, CPython 3.14.6, SQLite 3.53.1, pytest 9.1.1, Playwright
1.63.0 with Chromium 158, Scrapy 2.20.0, FastAPI 0.168.0, Pillow 13.0.0
(the requirements-dev.txt pins), two cores. The tree is commit 528f7e7 plus
the uncommitted work listed in PROGRESS.md, section 'Phase 7 finishing work
after 528f7e7'. One full run, `python -m pytest -q --tb=short -rs`, started
at 22:07:57 UTC on 2026-12-24: 1,898 tests collected (1,605 at 528f7e7, so
293 more), **1,894 passed, 2 skipped, 2 failed in 1,311.52 s (21 min 52 s)**.

Skipped: two cases in tests/test_security_basics.py that need a Git
checkout (the cloud copy has no .git folder). They run on the PC
(PC_TEST_GUIDE.md G2). I checked by hand with `git check-ignore` in a
scratch repository that none of the new files (pictures, examples,
documents, scripts) is hidden by .gitignore.

Failed, both of them tests and not the application:

1. tests/test_checklist_tool.py::test_summary_and_next_describe_the_state
   asserted that after 2F was set to In progress the next milestone
   starts with "2". That held only while no earlier milestone was In
   progress; once the checklist was brought up to date, P2 was named
   first. The test now builds its own state in a copy: every milestone
   Completed, then one open row in 2F, one in 2E; it checks that 2F is
   named alone, that the earlier milestone in plan order wins, and that
   work under way comes before a milestone not started. This is stricter
   than before, not looser.
2. tests/test_security_basics.py::test_no_project_file_holds_something_shaped_like_a_key_or_a_private_key
   flagged tests/test_demo_workflows.py line 211: a made-up value that
   began with the three characters of a real key prefix. The scan is
   unchanged; the made-up value no longer has that shape (the test only
   needs a value to see it blanked).

After the run, with the two fixes: test_security_basics.py,
test_demo_workflows.py and test_checklist_tool.py passed again, 83 passed
and 2 skipped in 38.63 s (test_demo_workflows.py starts the picture tool
for real, a second copy of the application and Chromium).
Then the documents were finished and copied in. test_docs, test_examples,
test_demo_workflows, test_checklist_tool, test_security_basics and
test_no_evasion ran on the final documents: 150 passed, 2 skipped in 66.42 s.
Four tests in test_docs.py did not exist when the full run started (a
section cited by CHECKLIST.md must exist, its self-test, and two on
FINAL_REPORT.md). After the run started only these changed: documents,
those four tests, the rewritten checklist test, the made-up value in
test_demo_workflows.py and one option in scripts/make_screenshots.py
(a Windows file that is busy a moment longer no longer fails the cleanup of
its temporary folder). No code of the application changed.

Not covered: Windows and the project .venv (no Windows interpreter can be
run from the Linux environments used here), any real website (the three
real-source examples are not run by any test), real Tesseract OCR, macOS,
the two Git-checkout cases above, and scripts/check_advisories.py (it
ignores the proxy of the cloud workspace; an equivalent PyPI query was
used earlier, see PROGRESS.md, section 'Phase 2F data files integrated
after 8f4133e'). Commands for the PC: `.venv\Scripts\python.exe -m pip install
-r requirements-dev.txt` then `.venv\Scripts\python.exe -m pytest -q
--tb=line -rs` (PC_TEST_GUIDE.md G1).

## Phase 7C data file import benchmark (Linux)
Opt-in test: `python -m pytest -s tests/benchmark_workflows.py -k data_file`
(tests/benchmark_workflows.py::test_data_file_imports). Ubuntu 24.04,
CPython 3.14.6, SQLite 3.53.1, two cores, no GPU, a cloud workspace shared
with other work; one trial per kind of file. Each file is written by the
test from made-up permit rows (eight columns), uploaded through
/api/files/upload and imported by a real run: the worker starts, reads the
file and saves every row to the database. Nothing is downloaded. The time
is measured from pressing Run until the run reads completed (checked every
0.15 s); memory and processor time are the worker's own, the highest values
among the samples the run reports.

| File | Size | Rows | Time | Rows per minute | Peak worker memory | Worker processor time |
|---|---|---|---|---|---|---|
| CSV | 3.51 MiB | 50,000 | 2.278 s | about 1.32 million | 101.1 MiB | 1.37 s |
| JSON (one list) | 8.37 MiB | 50,000 | 2.639 s | about 1.14 million | 107.1 MiB | 1.67 s |
| Excel (.xlsx) | 0.86 MiB | 20,000 | 4.125 s | about 291,000 | 106.9 MiB | 3.8 s |

The test passed in 12.83 s in total. All three runs ended completed with
the expected number of rows and the first row was P-000000. Memory stayed
near 100 MiB in all three trials. The importer reads one row at a time and
saves batches of 1,000, and the Excel reader streams the sheet, but the
three files are too alike in size to show how memory grows with a much
larger file. These are single measurements, so read them as an order of
magnitude: Excel is several times slower per row than CSV or JSON, and
50,000 rows take seconds, not minutes.
They were not repeated and say nothing about Windows, a spinning disk, a
scanned PDF (needs Tesseract, not exercised) or a file of several hundred
thousand rows (the default row limit is 100,000, `file_row_limit`).
To compare on the PC, run the same command with `.venv\Scripts\python.exe`;
that run has not been made.

## Linux installation test after 528f7e7 (Linux, not Windows)
`python -m pytest -q tests/linux_install.py` (opt-in) ended 3 passed in
18.80 s on Ubuntu 24.04 with CPython 3.14.6, and again on the final tree after the full run (3 passed in 18.06 s). The three cases: the launcher's
exit code is passed on, a missing or too old Python is explained and nothing
is started, and a clean installation (copy of the project in an empty
folder, `start.sh`, a new virtual environment, the pinned requirements, the
dashboard opened in Chromium, the database checked). The installed Chromium
that Playwright already had was reused; the browser download itself was not
exercised (set SCRAPEDESK_FRESH_BROWSER=1 to do so). Not run: macOS, other
Linux distributions, and any Windows installation after 78b1043.

## Data file importer integration after 8f4133e (Linux, not Windows)
Ubuntu, CPython 3.14.6, SQLite 3.53.1, pytest 9.1.1, Playwright 1.63.0
with Chromium 158, requirements-dev.txt pins (pypdf 7.4.2, reportlab
5.0.1, pillow 13.0.0), two cores. The merged tree collects 1,585 tests
(724 new). Full suite before the Smart Mode and explorer changes: 1,584
passed, 1 failed in 19 min 56 s. The failure was
tests/test_migrations.py sending dir where the explorer's API takes
direction; the test was corrected and the file ended 14 passed.

After the explorer got numeric sort and Smart Mode got Data file mode,
test_smart_files, test_smart_sources, test_engine, test_end_to_end,
test_api_ui, test_files_ui, test_explorer, test_single_door,
test_migrations, test_dependency_exceptions and test_api_files ended 254
passed, 1 failed in 397.98 s. The failure was order dependence: a screen
test left an upload behind and a listing test saw it. The fixtures now
clean before and after (tests/filesupport.py). Then
tests/test_files_ui.py with tests/test_api_files.py, in the order that
had failed, ended 100 passed in 183 s, and tests/test_smart_files.py 17
passed in 14 s.

Eight screen tests written for the cloud workspace's results table
(header-click sort, Add a filter on the results, its own empty-state
wording) were rewritten for this branch's dataset explorer with the same
intent: sort as text or by number and reverse, a filter narrows rows and
the download follows, search and an empty filter, paging restarts, the
value box appears only when the condition needs one, the ten-filter
limit on the import filters, and a refused view explained where the rows
would be. No existing test of this branch was removed or loosened.

Advisories. scripts/check_advisories.py could not run here: it ignores
the proxy settings and every one of its 25 lookups ended in a connection
error (api.osv.dev is also blocked). The same PyPI JSON query run
through the proxy checked 25 pins and flagged pypdf 6.17.0 (fixed by the
7.4.2 pin) and pillow 13.0.0 (open, no fixed release, documented as an
exception).

Not run: Windows, the project .venv, live portals, OCR of a scanned PDF
(Tesseract is not installed here, so the OCR path is checked with a
stand-in), a very large file (generated files only), and the advisory
script. To run them on Windows, from the project folder:

    .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .venv\Scripts\python.exe -m playwright install chromium
    .venv\Scripts\python.exe -m pytest -q --tb=line -rs
    .venv\Scripts\python.exe scripts\check_advisories.py

## Recovery order and SQLite isolation after 5b60769 (Linux, not Windows)
Ubuntu, CPython 3.14.6, SQLite 3.53.1, pytest 9.1.1, Playwright 1.63.0 with
Chromium 158, requirements-dev.txt pins, two cores. Recovery race: a copy
of 5b60769 with a real worker told to exit during page two of three ended
completed with six rows and two pages. With the fix the same case ends
interrupted. tests/test_recovery_order.py passed 5 of 5 in about 10 s; the
start-up order, shutdown order and worker-termination cases fail on the old
code. tests/test_process_cleanup.py -k "crash_restart or force_killed"
passed 4 of 4 in 131 s. The API restart case passed 12 of 12 repeats (3 of
12 ended completed before).

SQLite error: classified as test isolation. A pytest process held
connections to the server's database open (with sqlite3.connect() as c:
commits and never closes) and also read scrapedesk.db, -wal and -shm with
plain file reads. On POSIX that drops the process's locks on those files;
the app then recreated the WAL and shared memory files while the leaked
connection kept the deleted ones mapped, and later connections in the test
process shared the stale copy. A standalone experiment with the same
pattern raised 118 disk I/O errors and 444 malformed-image errors only in
the raw-read variant; the clean and the unclosed-only variants raised none.
The application opens and closes one connection per operation and never
reads its database with file reads. After the fix tests/test_explorer.py,
test_secrets_api.py and test_workspaces.py passed together (28 in 29.9 s);
on the old test files the same combination failed twice in about 25 s.

Related files: test_clean, test_dashboard_privacy, test_history,
test_recovery, test_api_e2e, test_api_ui, test_network_engine,
test_end_to_end, test_run_integrity, test_secret_flow, test_migrations,
test_vault and test_profiles ended 219 passed in 355.68 s. Not run:
Windows, the project .venv, live sites, and the whole suite on this commit
alone (it follows the importer integration). On Windows:
.venv\Scripts\python.exe -m pytest -q tests/test_recovery_order.py, then
.venv\Scripts\python.exe -m pytest -s -q tests/test_process_cleanup.py -k
crash_restart, then the full -m pytest -q --tb=line -rs.

## Linux regression on Python 3.14.6 after 9d0c65e (not Windows)
Ubuntu 24.04, CPython 3.14.6, SQLite 3.53.1, pytest 9.1.1, Playwright
1.63.0 with Chromium 158, requirements-dev.txt pins, two cores. pytest -q
--tb=line -rs tests ended 854 passed, 2 failed, 0 skipped in 807.14 s. The
failures, test_secrets_api.py::test_deleting_a_scraper_removes_its_keys and
::test_a_scheduled_run_gets_the_saved_key_too, raised sqlite3.DatabaseError
"database disk image is malformed" when the test opened the running
server's database. Both passed with their file alone (20 passed) and failed
when test_explorer.py ran first. An earlier run ended 848 passed, 8 failed:
those two, five test_workspaces.py tests after test_secrets_api.py, and an
explorer download that failed because the copy under test lacked
USER_GUIDE.md. Cause found later (test isolation; see the first
section); none involves test_process_cleanup.py. No Windows result for these tests exists at this
commit (833 passed at a3c1981). Not run: Windows, the project .venv, live
sites. On Windows: .venv\Scripts\python.exe -m playwright install chromium,
then .venv\Scripts\python.exe -m pytest -s -q tests/test_process_cleanup.py
-k crash_restart, then the full -m pytest -q --tb=line -rs.

## Phase 7C browser restart case after 9d0c65e (Linux, not Windows)
Same Linux setup. Hiding Scrapy from the worker reproduced the reported
first-page timeout: the app starts and answers /api/meta, every worker
exits at once, and the old test waited 62 s without a message. items in
/api/runs/{id} is an integer, so there was no schema mismatch. The new test
stops in about 5 s and prints the run row and worker log (No module named
scrapy). Without Chromium the browser case skips in under 2 s and names the
install command. The practice shop dies with the app, and a browser run
that could not load page two ended itself partial (six rows, one page); an
eight-second page delay still did that in one of three slow starts. The
case now scrapes a local shop held at page two across the restart and
passed 15 of 15 runs (13 timed: restart 4.8 to 6.4 s, resume 14.9 to 20.1
s), six of them with slow Python starts. It checks no checkpoint, 6
duplicates equal to the stored count, page one fetched twice, SQLite
integrity and foreign keys.

## Phase 7C recovery race observed after 9d0c65e (Linux, not Windows)
Same setup, code unchanged. The HTTP case passed 12 of 12 runs. The API
case ended completed with 3 rows and one page, instead of interrupted, in 3
of 12 runs; its passes took restart 4.6 to 5.5 s and resume 8.9 to 12.7 s.
In a failed run the worker's log shows Closing spider (shutdown) and Spider
closed (shutdown) two seconds apart, inside the three seconds the reaper
allows, so the worker wrote its own final status before recover_interrupted
ran. Dispatcher.start reaps leftover workers and then recovers runs;
Dispatcher.shutdown stops workers and then recovers them. Marking runs
first would change what
test_a_force_killed_app_leaves_no_browser_after_the_next_start expects
(failed or stopped), so it needs a decision. Not changed then; fixed after 5b60769 (first section). Windows restarts
took 3.4 to 3.9 s at eb46a93; no Windows run exists at this commit.

## Phase 7C abrupt restart benchmark after eb46a93
Two Windows cases passed in 49.88 s. The test killed only the temporary
app subprocess after page one and restarted against the same folder and
loopback port. HTTP restart took 3.857 s and resume through verification
11.614 s (6 to 18 rows). The local authenticated API took 3.390 s and
11.934 s (3 to 8 rows). Each used a four-second page delay. Both
retired the leftover worker, waited for explicit resume, retained first
page IDs and data, finished three pages with zero duplicates and passed
SQLite integrity and foreign key checks. These are individual observations,
not availability guarantees or tests of power loss.

## Phase 6G completeness after 1e9d2d2
Ten explorer and advanced export checks passed in 16.60 s. Chromium
checked 55 filtered rows across two pages. Unit cases covered absent
fields, nulls, ASCII whitespace, zero, false, selected IDs and no matches.

## Phase 6C service totals after 72b6fe9
Six overview and meter tests passed in 15.54 s. Tested missing and zero
prices, rates saved at different times, mixed service totals, deletion
and the 390 px Chromium layout. No live billing checks.

## Phase 5D API metering after 2c6095d
55 meter, connector, API spider and UI checks passed in 63.20 s.
Two follow-up cases passed in 14.28 s, including one expanded earlier
case. Verified Chromium saving a blank rate, historical pricing, zero
cost, invalid rates and two attempts for a local 429 then success.
No paid calls or provider billing comparisons.

## Phase 5A local assistant after 7e4761e
24 assistant and AI settings tests passed in 11.23 s. Chromium checked
local JSON suggestions and the directory workflow. Unit cases covered
compound names, email versus street address, synonyms and empty selections.
No live AI provider was contacted.

## Phase 2A and 4D saved credentials after 35d0671
Vault, credential API, recovery and API end-to-end tests had 76 passes
and one Unix permission skip on Windows in 122.46 s. One additional
dashboard API test passed in 4.40 s. Checked scheme, port and host changes,
replacement credentials, same-origin paths, failed saves and previews.

## Phase 4D failed job retry after 05ebe1e
13 recovery and scheduling tests passed in 24.02 s. Four concurrent
claims produced one job. Confirmed POST gating, changed source rejection,
retained failure history and navigation to a fresh job in Chromium.

## Phase 7F clean Windows installation after 78b1043
Two opt-in tests passed in 84.88 s. A failing launcher executable triggered
PATH fallback and the batch script preserved exit code 17. Real start.bat
in a fresh folder with spaces installed dependencies and isolated Chromium,
created .env and a temporary database, opened the loopback dashboard through
a headless browser handoff and served /api/meta. SQLite integrity and foreign
keys passed. Default browser association and non-Windows installs untested.

## Full Windows regression at a3c1981
.venv\Scripts\python.exe -m pytest -q --tb=line -rs -x exited 0.
833 passed, 0 failed, 2 skipped in 1003.66 s. The skips were SIGKILL
(test_process_cleanup.py:248) and Unix key permissions (test_vault.py:163).
Browser transfer limits, concurrent teardown, Smart Mode JSON previews
and the workflow picker all passed in this run. Intermittent failures
cannot be ruled out by one successful run.

## Workflow picker follow-up after c1d2e6b
All 16 workflow and workspace tests passed in 46.15 s. The picker test
now waits for the destination heading and verifies the sample URL, HTTP
status and item selector before checking dialog visibility. The earlier
timeout did not establish which step failed. No timeout was extended.

## Windows regression at d2db355
Full pytest -q --tb=line -rs -x stopped at the first failure after 2211.46 s.
825 passed, 2 skipped, 1 failed. Browser cap and Smart Mode passed.
tests/test_workflow.py::test_direct_workflow_and_picker timed out waiting
30 seconds for a visible dialog. Later cases were not run. Windows skips
were SIGKILL in test_process_cleanup.py and Unix permissions in test_vault.py.

## Phase 2C wizard recovery after a623906
30 targeted Smart Mode and end-to-end checks passed in 182.66 s, 36 deselected.
Both wizard sources previewed the expected records. Added a menu plus JSON
fixture and checks for access restrictions and errors on both browser probes.

## Targeted Windows run after a623906 with pending Smart Mode changes
Ran pytest -q --tb=line -rs -x tests/test_browser_cap.py tests/test_smart_sources.py
tests/test_end_to_end.py -k "browser_cap or smart or probe or restriction or repeated_menu or guidance or auto_json".
34 passed, 1 failed, 36 deselected in 211.55 s. Browser cap tests passed.
test_auto_json_wizard_can_preview failed at tests/test_smart_sources.py:91.
The API radio stayed unchecked for 30 seconds after Find data. Cause unknown.
Stopped before a new full regression.

## Phase 4E comparison scaling after dadcb73
41 checks passed in 55.79 s across history, advanced exports, engine and
HTTP run comparisons. Chromium traversed 201 changed API records.
A separate case verified 403 changes sharing a key, 201 additions and
202 removals with stable pairing and page boundaries.

## Phase 4B and 4C workspace previews after 292d05e
Five tests passed in 23.27 s. Checked source cursor order, forward and
backward Chromium navigation through 28 records, suppression and exports.

## Phase 4D duplication after d96b4ab
Six tests passed in 40.53 s. Reloading the list after creating a fixture
outside the tab resolved the stale view. Chromium verified both HTTP
and API copies, original schedules and removal of API secret slots.

## Phase 4D initial duplication check
One failure in 43.38 s. Chromium completed the HTTP copy assertions
then timed out finding the newly created API scraper in the list.
API duplication, workflow and schedule regression checks pending.

## Phase 4A reusable cleaning after 84f6eae
24 tests passed in 74.38 s across cleaning, advanced exports and explorer.
Mobile Chromium saved an encrypted recipe, reloaded it on a second run,
verified preview gating, then deleted it. Original source data was unchanged.

## Phase 3D and 6B workflow checks after 7b5c2fc
16 passed in 139.52 s across workflow, picker, guided and appearance
tests. Chromium verified wait for page load, clearing a checkbox,
refusing an external submit control with a POST override and both
direct editor routes.

## Phase 6B documentation and settings after 6da8b5f
Five targeted tests passed in 50.85 s. Chromium downloaded the guide,
applied JSON Lines and 25-row defaults and restored 50-row pagination.

## Phase 7D installed graph after 4b389ef
The --installed PyPI release scan checked 83 packages, flagged zero and
left zero unverified. Two graph tests passed in 0.62 s covering extras,
cycles, markers, mismatched versions and exclusion of local installs.
Scope excludes browser binaries and OS packages.

## Phase 7D direct dependencies after e021522
scripts/check_advisories.py verified all 19 explicit runtime and development
pins against PyPI release metadata. Zero flagged, zero unknown. This is a
point-in-time check excluding transitive packages, browser and OS components.

## Phase 7D dashboard privacy after 3ea89a3
23 targeted tests passed in 96.89 s covering dashboard privacy, explorer,
advanced exports, secrets UI and outbound call boundaries. Chromium
verified no automatic image load and no URL userinfo in the result table.
pip check found no broken dependency requirements. Advisory review is separate.

## Phase 7B navigation after 84cad33

Both opt-in navigation tests passed in 119.03 s with robots checks.
The [practice source](https://toscrape.com/) permits scraping exercises.

| Source | Engine and fields | Expected | Observed | Job seconds |
|---|---|---|---|---:|
| https://books.toscrape.com/ | HTTP listing title and detail table UPC | One complete merged row | 1 listing, 1 detail, 1 complete row | 62.68 |
| https://quotes.toscrape.com/scroll | Chromium quotation and author | More than 10 after two scrolls | 1 rendered page, 30 complete rows | 18.28 |

Elapsed time includes dispatch. The page counter counts listings only.
The single slow detail observation cannot identify a bottleneck.

## Phase 7B public sources after df65044

Opt-in command `python -m pytest -x -s tests/live_sources.py` passed
3 tests in 44.99 s. Times cover enqueue through completion. The
[practice provider](https://toscrape.com/) invites extraction and the
[USGS feed](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php)
supports programmatic use. All checks kept robots enabled.

| Source | Engine and fields | Expected | Observed | Seconds |
|---|---|---|---|---:|
| https://books.toscrape.com/ | HTTP title, price | two pages, 40 | 2 pages, 40 | 8.34 |
| https://quotes.toscrape.com/js/ | Chromium quotation, author | 10 distinct texts | 1 page, 10 texts, 8 authors | 9.63 |
| https://quotes.toscrape.com/js/ | Chromium author | 10 including duplicates | 1 page, 8 stored, 2 duplicates | 9.39 |
| https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson | API ID, magnitude, place | nonempty feed | 1 page, 236 | 8.14 |

The earlier failure counted unique authors as quotations. No change
to production deduplication. Feed counts vary and results are capped at
500 rows. No scraped records committed.

## Phase 7B first live checks after df65044

Used the [publisher’s scraping sandbox](https://toscrape.com/) with
robots preflight, temporary storage, no proxy and a two-second delay.
Running pytest -x -s tests/live_sources.py stopped on the first failure
after 23.96 s. Timings below cover queue through terminal status.

| Source | Engine and fields | Expected | Observed | Seconds | Result |
|---|---|---|---|---:|---|
| https://books.toscrape.com/ | HTTP title and price | 2 pages, 40 rows | 2 pages, 40 rows | 7.38 | Pass |
| https://quotes.toscrape.com/js/ | Browser author only | 1 page, 10 rows | 1 page, 8 rows | 10.02 | Fail |

The browser job completed. Repeated author values may collapse under
exact-row deduplication. Check duplicate counts and distinguish quote
records before drawing conclusions. USGS was not executed.

## Phase 7A full regression at 13804cf

Windows command `.venv\Scripts\python.exe -m pytest -q --tb=line -rs -x`
completed with exit code 0. **809 passed, 0 failed, 2 skipped in 960.56 s**.
The two skips were tests/test_process_cleanup.py line 248 (SIGKILL)
and tests/test_vault.py line 163 (Unix permissions). The opt-in benchmark
ran separately. This verifies the collected suite only. File imports,
live third-party compatibility and release acceptance remain unverified.

## Phase 7C controlled Windows benchmark after f2952ec

Run `python -m pytest -q -s tests/benchmark_workflows.py` in the project
environment. Two checks passed in 89.96 s. Three trials per engine used
the temporary local server and database. All jobs processed three pages.
Elapsed time includes startup, scheduling and polling. Rates use the
median trial. Memory and CPU are the highest worker-tree samples seen
across trials at roughly 150 ms intervals. Short peaks and exited child
CPU may be missed. Shared memory can be counted more than once.

| Engine | Rows | Seconds by trial | Rows/min | RSS MiB | CPU seconds |
|---|---:|---|---:|---:|---:|
| Static HTML | 18 | 3.727, 2.833, 3.024 | 357.1 | 119.5 | 2.02 |
| Chromium | 18 | 15.519, 9.523, 10.234 | 105.5 | 578.6 | 4.53 |
| Cursor API | 8 | 2.629, 3.019, 3.046 | 159.0 | 119.1 | 1.67 |

The two HTML engines matched on ordered titles and prices at /demo/shop.
The API read names from /demo/api/businesses-cursor. One HTTP pause and
resume with a two-second delay recovered all 18 titles in order in
13.056 s. One trial cannot establish a reliability percentage.

100 batches of 1,100 synthetic records took 10.970 s including generation
and checkpoint writes. SQLite retained 100,000 distinct rows, rejected
10,000 exact duplicates and passed integrity and foreign-key checks.
Filtering to 10,000 matches and sorting descending at offset 5,000
returned the expected first value in 1.265 s. Live sites and file imports
were outside this benchmark. The interrupted regression run at f2952ec
produced no final pytest result.

## Phase 6G dataset views

36 passed in 46.53 seconds across explorer, advanced exports, delivery,
cleaning, library and guided setup. Chromium verified cross-page selection
and exact JSON order. SQLite tests covered literal wildcard characters,
quoted keys, deterministic sorting and isolation across runs.

## Phase 6A label correction

21 passed in 13.21 seconds across appearance, cleaning, connectors and
schedules. The original exact-label check passed with an explicit label.
Chromium verified system changes, manual overrides, persistence, keyboard
focus and mobile navigation at 390 pixels.

## Phase 6A initial browser run

pytest -x tests/test_appearance.py tests/test_clean.py tests/test_connectors.py
tests/test_schedules.py stopped with one failure in 34.97 seconds.
System dark and light transitions passed. Chromium timed out after 30s
on get_by_label("Theme", exact=True). Later checks did not execute.

## Phase 5F corrected fixture

All 165 targeted tests passed in 29.52 seconds using the same four files
below. The private column now has an unambiguous sentinel. Exact payload
assertions cover all three formats. Chromium checked filtered selection
and rejection of a private destination. A local TLS server verified the
POST and redirect behavior. No external delivery or live OAuth test.

## Phase 5F development run after fcaa778

Ran pytest -x on tests/test_delivery.py, tests/test_advanced_exports.py,
tests/test_single_door.py and tests/test_netguard.py. Six passed and one
failed in 1.88 seconds. TLS pinning, certificate failure, non-followed
redirect and private destination cases passed. The Sheets payload test
at test_delivery.py:71 matched the text hidden inside the redaction
marker. Remaining tests did not run. No external recipient contacted.

## Phase 5C after d9c25a7

183 passed in 90.85 seconds across proxy settings, worker proxy cases,
browser guard, netguard and single-door tests. A separate Chromium save
and connection test passed in 5.21 seconds. Local test services only.
The full regression below predates these changes.

## Browser teardown fix and full Windows regression after 4262b4a

Ran `.venv\Scripts\python.exe -m pytest -q --tb=line -rs` with code and
tests unchanged throughout. **777 passed, 0 failed, 2 skipped in 1063.73
seconds (17m 43s)**. Exit code 0. Skips were test_process_cleanup.py
line 248 (SIGKILL) and test_vault.py line 163 (Unix key-file permissions).
All 12 browser-cap tests passed, retaining the original closure, warning
and transferred-byte assertions.

The original 10 tests passed in isolation in 35.73 seconds. During
hardening, a new concurrent test exposed a page-close timeout that
triggered context shutdown and closed a healthy sibling. Waiting for
confirmation alone still timed out. Sending CDP Page.stopLoading before
closure resolved this reproduction. The exact cause of the earlier
intermittent failure remains unproven.

- Two simultaneous 40 MB fixture responses exercise declared and growing
  transfers under a 2 MB cap. The test waits for both close events, checks
  the healthy sibling, drains guard work and checks for lingering processes
  with the test browser token before fallback cleanup.
- Four separate post-suite executions of the concurrent test passed in
  3.25, 2.77, 3.74 and 2.74 seconds.
- A synthetic stalled page and failing context verified escalation to
  browser shutdown and one report despite repeated over-limit events.
  The engine test verified one request for the oversized resource.
- These tests cover controlled local workloads. If a page cannot be
  closed, the fallback can still interrupt sibling tabs to enforce the
  cap. Cross-site frames and workers rely on the aggregate budget.

## Full regression interrupted by failure at 4262b4a

Windows pytest -q --tb=line -x -rs stopped after 159 passes and one failure
in 148.95 seconds. At tests/test_browser_cap.py line 89, Chromium reported
loaded with closed false at 3.764 seconds despite the 2 MB guard warning.
Cause unresolved. Remaining tests did not run. Earlier full results below
apply only to their respective revisions.

## Advanced exports after d91e539

81 targeted tests passed in 26.43 seconds on Windows. These covered
the six formats, spreadsheet safety, a reduced sheet limit for rollover,
XML escaping, SQLite integrity, saved API authentication, failure capture,
comparison filtering and Chromium download of a selected field.

A synthetic writer-only benchmark generated 100,000 JSON Lines rows
with three fields (item, title and amount). Output was 5,467,780 bytes
in 1.46 seconds with 159,250 bytes of peak traced Python allocations.
Every output line was parsed and checked for consecutive item IDs.
This excludes database reads, redaction, HTTP transfer and process RSS.

## Regression at 6c79870

Full Windows pytest with -q --tb=short -rs completed in 995.27 seconds.
727 passed, zero failed. Two platform skips covered SIGKILL in
test_process_cleanup.py and Unix key file permissions in test_vault.py.
The application and test code stayed at the committed revision during
the run. Recovery checks included real worker pause and resume, atomic
rollback and Playwright dashboard controls. Manual verification used
synthetic challenges. This run did not establish live provider compatibility,
clean Windows installation or recovery of any untransferred tests.

## Earlier baseline

Development branch `feature/scrapedesk-v2`. Windows, Python 3.14, SQLite
3.50.4. Installed requirements-dev.txt in the existing virtual environment
after nine modules failed collection because graphql was missing.

| Check | Result |
|---|---|
| Read-only check of local scrapedesk.db | integrity_check ok, zero foreign-key violations |
| Full pytest started at f90e36d | 646 passed, 2 failed, 2 skipped in 1,668 seconds |
| Targeted Windows rerun after fixes | 5 passed, including both failures |
| Combined regression run after fixes | 114 passed in 97.83 seconds |

The full run overlapped edits. Its collected tests predated new tests,
and later subprocesses could load newer code. It is not a clean run of
the final revision. The skip reasons were not captured. Repeat the full
suite at the next integration boundary with `-rs`.

The finished-run deletion test found a worker still holding its log after
reporting completion. Deletion now waits for tracked workers. The TLS
bundle test found that Windows text mode changed the bytes after hashing.
The writer now uses the exact bytes it hashed. Both original assertions
were retained.

Reproduce the combined run from PowerShell at the project root.

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_engine.py tests/test_spider.py tests/test_run_integrity.py tests/test_page_parameter.py tests/test_runtime_limit.py tests/test_ratelimit.py tests/test_tls.py tests/test_end_to_end.py::test_deleting_a_scraper_also_removes_the_logs_of_its_finished_runs tests/test_end_to_end.py::test_deep_scraping_follows_detail_pages_and_merges_fields tests/test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes --tb=line -rs
```

The tests use temporary data, local demo servers, worker processes,
headless Chromium and simulated services. They do not verify live provider
accounts, public website coverage, the missing cloud importer or the
reported intermittent database error. No release certification is implied.
