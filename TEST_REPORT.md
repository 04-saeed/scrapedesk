# ScrapeDesk Windows verification, 2026-12-19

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
