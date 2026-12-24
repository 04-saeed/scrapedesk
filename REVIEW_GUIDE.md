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
.venv\Scripts\python.exe -m pytest -q --tb=line -x -rs
```

Run the complete suite once at a stable boundary. Report OS, interpreter,
SQLite version, commit, elapsed time, exact passes, skips and any first
failure. Compare to [test evidence](TEST_REPORT.md). The local browser
fixtures do not independently verify a paid provider or real account.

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
- Does the data file importer (app/files, Data file screen) hold up against
  hostile files and on Windows? It was integrated from a Linux-only cloud
  implementation; see the PROGRESS.md entry for milestone 2F.

For each issue include a minimal synthetic reproduction, expected behavior,
actual behavior, scope and suggested regression coverage. Keep credentials
and private data out of the review.
