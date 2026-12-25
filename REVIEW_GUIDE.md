# Independent review guide

Review the current local feature/scrapedesk-v2 branch. Record the actual
commit ID and working-tree state. Do not push, merge or tag. Use a clean
copy with temporary data and no credentials. Check [progress](PROGRESS.md)
before assuming that cloud-only work is present.

## Trace a run

1. Start with start.bat, launch.py and run.py. Confirm the selected host,
   setup behavior, database startup and single-instance handling.
2. Follow app/static/app.js to app/main.py. Compare model validation,
   stored snapshots and the redacted API responses.
3. Trace app/jobs.py into app/engine/worker.py and each spider. Review
   app/netguard.py, engine/guard.py, browserguard.py and tls.py before
   evaluating new request paths. Review [security notes](SECURITY.md).
4. Follow app/db.py through commit, interruption and replay. Verify the
   [schema](DATABASE_SCHEMA.md) against a disposable SQLite database.
5. Inspect app/compare.py, clean.py, workspace.py and export.py. Check that
   filtering, duplicate rules and output counts agree between UI and API.
6. Inspect engine/assistant.py, engine/ai.py and vault.py. Check that
   descriptions, credentials and session material never appear in logs
   or provider responses unexpectedly.

## Important source files

| Area | Files |
|---|---|
| Start and settings | run.py, launch.py, start.bat, start.sh, app/config.py (the host rule, `bind_check`), app/migrations.py |
| API and validation | app/main.py, app/models.py |
| Jobs and recovery | app/jobs.py (dispatcher and start-up recovery), app/processes.py (worker families and cleanup), app/db.py |
| Network safety | app/netguard.py, app/engine/guard.py, app/engine/browserguard.py, app/engine/browsercap.py, app/tls.py, app/engine/ratelimit.py, app/engine/proxy.py |
| Secrets and sessions | app/vault.py, app/redact.py, app/profiles.py, app/login.py |
| Extraction | app/engine/spider.py, api_spider.py, extract.py, detect.py, details.py, workflow.py, picker.py, smart.py, assistant.py, ai.py, snapshot.py |
| Data files | app/files/ (importer.py, safezip.py, xmlfile.py, xlsxfile.py, pdffile.py, fetch.py, store.py, guards.py, sniff.py) |
| Data preparation | app/clean.py, compare.py, workspace.py, export.py, explorer.py, itemquery.py, delivery.py |
| Dashboard | app/static/*.js (no build step), index.html, styles.css |
| Practice pages | app/demo/routes.py (shop, offset shop, load-more and scroll pages, directory, places, cursor API, data files, the two refusal pages) |
| Examples and pictures | examples/scrapers/*.json (eleven saved configurations), scripts/load_examples.py (saves them on this computer only), scripts/make_screenshots.py (starts a throw-away copy and takes the pictures in docs/screenshots/), DEMO_WORKFLOWS.md |
| Checks | tests/, scripts/check_advisories.py, scripts/checklist.py, CHECKLIST.md; tests/test_examples.py and tests/test_demo_workflows.py hold the examples and the demonstration to their promised numbers |

## Recent changes worth comparing

| Commit | Independent review focus |
|---|---|
| eb46a93 | Completeness counts across filtered pages and blank fields |
| 1e9d2d2 and 72b6fe9 | API retry metering, missing rates and historical costs |
| 2c6095d | Local field exclusions and limits of keyword matching |
| 7e4761e | Scheme, host and port checks for stored API keys |
| 35d0671 | Atomic retry claims and configuration changes |
| 05ebe1e | Windows launcher fallback and isolated installation |
| d2db355 | Restricted browser probes and embedded JSON |
| e0d27d4 | Concurrent oversized responses and Chromium shutdown |
| 6c79870 | Pause and crash recovery, encrypted request state and manual verification |
| 96c28e5 | UTC one-shot schedules and atomic claims |
| d91e539 | Selection of historical baselines and field changes |
| a85a929 | File response cleanup, spreadsheet safety and uncapped change exports |
| 1373ea4 | Conversion failures, provenance and preview parity |
| b661a8c | Mapping, suppression, duplicate identity and contact scoring |
| 2cc2f02 | Local suggestions and model output constraints |
| 4262b4a | Credential binding, usage counters, quota races and cache behavior |
| e0d27d4 | Browser cap shutdown, retry suppression and healthy sibling tabs under load |
| 5b60769 and 8f4133e | Order of start-up recovery and worker cleanup, stale workers, isolation of the test databases |
| 528f7e7 | Data file importer: archives, XML and workbooks, size limits, the importer's own limited process |
| The commit after 528f7e7 | Browser pictures of a run, the page-number step, the workflow map (and the scroll fix when its builder opens), advice for a page that is only a menu, customer-system export, the refusal to start on a network address, the examples folder and the demonstration script with its pictures, the rewritten ARCHITECTURE.md and the tests that keep it complete, and the installation test for Linux. See `git log` for its identifier |

## Test commands

Groups for a focused review. Replace `python` with `.venv\Scripts\python.exe`
on Windows. Each group runs on a controlled local server; none needs an
account or the internet.

```
python -m pytest -q tests/test_netguard.py tests/test_network_engine.py tests/test_browser_guard.py tests/test_single_door.py tests/test_tls.py
python -m pytest -q tests/test_vault.py tests/test_secret_flow.py tests/test_secrets_api.py tests/test_redact.py tests/test_profiles.py
python -m pytest -q tests/test_files_safezip.py tests/test_files_xml.py tests/test_files_xlsx.py tests/test_files_guards.py
python -m pytest -q tests/test_security_basics.py tests/test_no_evasion.py tests/test_docs.py
python -m pytest -q tests/test_recovery.py tests/test_recovery_order.py tests/test_process_cleanup.py
python -m pytest -q tests/test_examples.py tests/test_demo_workflows.py tests/test_workflow_map.py
python -m pytest -q
```

Opt-in files are not collected by a plain `pytest`: `tests/windows_install.py`
and `tests/linux_install.py` (clean installation, they download packages),
`tests/live_sources.py` (public websites and APIs; set `SCRAPEDESK_LIVE_REPORT`
to a file name to get a results table) and `tests/benchmark_workflows.py`.
The three real-site examples in `examples/scrapers/` are checked for shape only;
no test runs them (use `python scripts/load_examples.py --all`, then run them
from the dashboard).
`python scripts/check_advisories.py` needs the internet.

## Reproduce on Windows

Use an isolated checkout with no production .env. Install the development
requirements and browser there. Use the temporary fixtures for tests.

```powershell
git status --short --branch
git log -1 --oneline
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest -s -q tests/test_process_cleanup.py -k crash_restart
.venv\Scripts\python.exe -m pytest -q --tb=line -x tests/test_netguard.py tests/test_tls.py tests/test_single_door.py
.venv\Scripts\python.exe -m pytest -q --tb=line -x tests/test_recovery.py tests/test_advanced_exports.py tests/test_workspaces.py tests/test_ai_settings.py
.venv\Scripts\python.exe -m pytest -q --tb=line -x tests/test_examples.py tests/test_demo_workflows.py tests/test_workflow_map.py
.venv\Scripts\python.exe -m pytest -q --tb=line -x -rs
```

Run the complete suite once at a stable boundary. Report OS, interpreter,
SQLite version, commit, elapsed time, exact passes, skips and any first
failure. Compare to [test evidence](TEST_REPORT.md). The local browser
fixtures do not independently verify a paid provider or real account.

## Known security concerns

The full list is in [security](SECURITY.md) (the audit table and the findings).
The ones to look at first:

- The dashboard has no login. It relies on listening on this computer only.
  The refusal to start on another address is in run.py, so a hand-typed
  `uvicorn app.main:app --host 0.0.0.0` bypasses it. The allowed host names
  (127.0.0.1 and localhost) still answer 400 to any other `Host` header.
- A configured proxy can resolve a name differently from the local check.
- The data file importer and the hostile-file tests have had no independent
  review, and the importer has not run on Windows.
- Pillow 13.0.0 has an open advisory with no fixed release. Only
  `PIL.ImageMath` is affected and nothing here calls it; a test guards that.
- Rows in the database are not encrypted. Only keys, passwords and cookies are.

## Known limitations

See [limitations](LIMITATIONS.md). In short: local single-user use, HTTP and
HTTPS proxies only, no container image, connectors only for the five public
sources listed there, and verification on Linux or in controlled local runs
for everything newer than the last Windows regression.

## Questions requiring independent evidence

- Can an interrupted run be recovered on a second Windows installation
  after a backup and authorized key restoration?
- Does an authorized visible login close cleanly if the user closes the
  browser first or the dashboard is reloaded?
- Do mobile controls, focus order and keyboard handling work across the
  wizard, history, data workspaces and service settings?
- Can the historical SQLite issue be reproduced using an isolated copy
  with concurrent writers? Keep original user files untouched.
- Have proxy, live service, packaging, dependency, importer and performance
  claims been verified against this revision? See [limitations](LIMITATIONS.md).
- Do `start.sh` and the Chromium download work on macOS and on Linux systems
  other than Ubuntu 24.04? Only one run on Ubuntu 24.04, with the browser
  already installed, was made.
- Is the host rule still enough if someone starts the application without
  run.py? See the first item under known security concerns.
- Does the data file importer (app/files, Data file screen) hold up against
  hostile files and on Windows? It was integrated from a Linux-only cloud
  implementation; see the PROGRESS.md entry for milestone 2F.

For each issue include a minimal synthetic reproduction, expected behavior,
actual behavior, scope and suggested regression coverage. Keep credentials
and private data out of the review.
