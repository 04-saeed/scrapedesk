# ScrapeDesk security and privacy

Saved API headers and parameters are scoped to the scraper's URL scheme,
host and effective port. Preview, detection, edits and workers check the
destination against the configuration read alongside the encrypted slots.
Changing the destination requires removing or replacing every saved value.
Jobs using the original destination cannot use replacement keys for another
origin. Paths on one origin share this boundary, so review endpoint changes
and use separate scrapers for credentials with different permissions.

## Operating boundary

Dashboard result cells display remote images as links. Opening a link
contacts the destination in your regular browser and can use that
browser's session. Inspect the destination first. The dashboard limits
image sources to its origin, suppresses referrers and marks API responses
no-store. These controls do not erase downloaded files or browser history.

Use the desktop application on a trusted, single-user computer. Keep HOST
at 127.0.0.1 and retain the local host allowlist. The dashboard has no
user accounts. Anyone able to reach the server with a local client can
read results and request actions. Do not forward the port, publish a
tunnel or attach an untrusted reverse proxy. Close the server when finished.

Use sources you have permission to process. Review robots rules, account
terms, source licenses and retention obligations. Do not extract private
contact information. Stop on denial. Use an official API or authorized
dataset where appropriate. Manual session access does not establish
permission to collect or redistribute records.

## Boundaries to verify

Run `python scripts/check_advisories.py` to check public direct pins
against [PyPI release metadata](https://docs.pypi.org/api/json/#get-a-release).
It queries package names and versions from both requirements files.
Exit 1 indicates a flagged version and exit 2 indicates incomplete coverage.
Use `python scripts/check_advisories.py --installed` in the development
environment to include transitive dependencies active on that platform.
It uses packaging from the test environment and checks installed versions
against requirements before querying PyPI. Direct URL or local builds
require separate review. Chromium and OS libraries remain outside scope.

| Boundary | Controls in the current code | Review evidence |
|---|---|---|
| Other browser origins | Trusted host middleware, custom write header, dashboard content policy, DOM text rendering | app/main.py, app/static/app.js, test_end_to_end |
| Source addresses | HTTP(S) validation, address checks, guarded direct resolution and redirects, limited demo exceptions | netguard.py, engine/guard.py, test_netguard, test_network_engine |
| Browser requests | Local guard proxy, response and run budgets, resource controls, restricted signed-in origin | engine/browserguard.py, browsercap.py, test_browser_guard, test_browser_cap |
| Transport | HTTPS certificate checking and explicit additional CA trust | tls.py, test_tls |
| API secrets | Encrypted slots, marker substitution, redaction and cross-origin controls | vault.py, redact.py, test_secret_flow, test_secrets_api |
| Manual login | Separate Chromium process, origin-bound encrypted cookies and explicit renewal | login.py, profiles.py, test_profiles |
| SQL and jobs | Bound values, fixed sort expressions, job-state guards, atomic page commits | db.py, clean.py, test_run_integrity, test_recovery |
| Files leaving the app | Escaped CSV cells, text-only Excel cells, XML escaping, fixed SQLite output schema | export.py, test_advanced_exports |
| AI | Local path available, structural page summary, validated selector schema, bounded reply, no model-supplied actions | engine/ai.py, test_assistant, test_ai_settings |
| Data files | File kind decided by content, archive limits (members, size, ratio, paths, links, repeated names), defusedxml for XML and workbooks, formulas never run, size caps while a file arrives, import in its own limited process, address checks and robots.txt for web files | app/files/, test_files_safezip, test_files_xml, test_files_fetch, test_files_guards, test_files_worker, test_single_door |
| Resource limits | Bounded page count, download budgets, timeouts, worker retirement and process cleanup | test_runtime_limit, test_process_cleanup, test_ratelimit |

The table identifies review and test locations. It is not an independent
audit or a guarantee that hostile inputs cannot cause damage.

## Credentials and local files

- Prefer the OS vault. The file fallback stores a key beside the database.
  Protect the entire folder with user-only permissions. Do not copy keys
  into reports. Losing the master key can prevent session or checkpoint
  recovery. See [database guidance](DATABASE_SCHEMA.md).
- The database, run rows, logs, downloads, browser memory and temporary
  files can contain sensitive data. Ordinary rows are readable. Encryption
  covers specific secrets. Redaction cannot recognize every identifier.
  Never enter passwords into URLs, selectors, workflow steps or prompts.
- Put private files in an ignored folder such as private/ or datasets/.
  Inspect staged files before every commit. An ignore rule cannot protect
  already tracked files or an arbitrary JSON file elsewhere.
- Suppression lists only affect the business workspace request using them.
  Check the resulting file before external use. Remove stale copies under
  the applicable retention policy.
- A provider may receive page structure and user descriptions. Class names
  can be identifying. Use local suggestions when disclosure is inappropriate.
  Usage limits operate per installation. They do not control provider billing.

## Findings and pending review

1. Proxy routing adds another trust boundary. The upstream can resolve a
   hostname independently. A local DNS check cannot prove its final target.
   Review provider policy and upstream transport before sending any data.
   Never set SCRAPEDESK_TEST_ALLOW_LOCAL during normal use.
2. Interactive comparison still materializes two runs. Large inputs and
   simultaneous previews can exhaust memory or temporary storage.
3. Prior to the Phase 5B fixture change, tests supplying a mock service
   address could inherit AI credentials. The fixture explicitly selects
   the local compatible service and supplies an empty credential now.
   No actual disclosure has been established.
4. The data file importer (ZIP extraction, XML and workbook parsing, PDF
   reading) has hostile-file tests but no independent review, and it has
   not run on Windows. Live authenticated workflows are also outstanding.
5. Pillow 13.0.0, the latest release on 2026-12-24, has an open advisory
   (GHSA-rr9w-vmjp-9cg9) with no fixed version: only PIL.ImageMath can be
   crashed. Nothing here uses ImageMath, and
   tests/test_dependency_exceptions.py fails if that changes. Re-run
   `python scripts/check_advisories.py` when Pillow releases a fix; the
   script could not reach PyPI from the cloud workspace, where the same
   query was made through its proxy.

## If you suspect exposure

Stop the affected job and server. Revoke affected provider credentials or
sessions through their official controls. Preserve sanitized timestamps,
run IDs, version and reproduction steps. Contact the maintainer privately.
Do not attach environment files, databases, session material, private
records, copied request headers or unreviewed logs to public issues.
