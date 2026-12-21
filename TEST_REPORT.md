# ScrapeDesk Windows verification, 2026-12-19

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
