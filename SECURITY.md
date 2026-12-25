# ScrapeDesk security and privacy

## Windows review of the recovered package

Codex reviewed the incoming changes against 528f7e7 using REVIEW_GUIDE.md.
This is a code and test review, not an external certification.

- Direct ASGI startup could skip the launcher bind check. The HTTP middleware
  now checks the peer even for a local Host header. The normal launcher
  disables forwarded client overrides. Keep proxies and network access off
  unless separately secured. The local dashboard still has no accounts.
- A file redirect could reach a path disallowed by the destination's rules.
  The download guard checks each redirect before connecting and refuses
  a rate-limited rules response. Header secrets stay out of rules requests.
- Windows normalizes archive backslashes. ZIP selection now validates the
  original member name. Reviewed extraction to a controlled filename, size
  and ratio bounds, XML entity rejection and the import watchdog. The
  watchdog samples memory periodically and is not a hard OS memory cap.
- Browser pictures remain local and skip signed-in profiles. Treat ordinary
  screenshots and rows as private. Review access to the data folder.
- The installed dependency check flagged Pillow 13.0.0 among 89 packages.
  [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
  covers ImageMath division and modulo. No direct application use was found.
  No patched version was listed at review time. Recheck before release.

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
ScrapeDesk refuses to start when HOST is any address other than this
computer's own (127.0.0.1, ::1 or localhost). Setting
`SCRAPEDESK_ALLOW_REMOTE=1` overrides that refusal and prints a warning at
every start; do that only behind your own login and HTTPS.

Browser pages that contain open web components are read through an inert copy of the page made in the page's own
process (`app/engine/rendered.py`). The copy is built with `importNode` into a document that has no browsing
context, so no script in it runs, no custom element's code is called and nothing is fetched; it is bounded in
depth, element count and size, and it is refused rather than truncated when it is too big. The page itself is not
changed. Closed shadow roots and frames stay closed: ScrapeDesk does not patch `attachShadow` or any other part of
the page to reach them. The original page is also checked for CAPTCHA and bot-check markers, so a component that
hides one cannot hide it from the check. Robots rules, the network guard and the response size limit apply to the
page exactly as before.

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

## Security audit of this build (Phase 7D)

This is a review of the code and tests by the developer's assistant while
building the project. It is not an independent audit (see
[the review guide](REVIEW_GUIDE.md)). Every test named here ran on Linux
unless [the test report](TEST_REPORT.md) says it ran on Windows.

| Area | What the code does | Evidence | What is left |
|---|---|---|---|
| Authentication | The dashboard has no accounts, by design: it is a single-user tool on the owner's computer. Sign-ins to other sites are separate (see Secret storage and Session storage) | test_security_basics | Another program or user on the same computer can use the dashboard. A shared computer or a network is not supported |
| Local exposure | Listens on 127.0.0.1 only and refuses to start on any other address unless `SCRAPEDESK_ALLOW_REMOTE=1`. Other Host names get 400. Pages carry a content policy that forbids inline scripts, framing and other origins | test_security_basics | Port forwarding or a tunnel set up by the owner defeats the loopback limit |
| SSRF | Every server-side fetch goes through one guarded module: only public addresses, one lookup whose answer is the address connected to, every redirect checked. Chromium reaches the network only through a local guard proxy that applies the same rules. A test fails if any other module opens a connection | test_netguard, test_network_engine, test_browser_guard, test_single_door, test_delivery | The upstream of a configured proxy can resolve a name differently (finding 1) |
| URL validation | Only http and https. No user name or password in an address. Fragments dropped, relative and protocol-relative links resolved, other schemes ignored | test_url_normalization, test_netguard, test_network_engine | |
| Redirects | Checked hop by hop before they are followed, limited in number, and saved keys are dropped when a redirect leaves the site | test_netguard, test_network_engine | |
| Secret storage | Keys and passwords are encrypted one by one with a key held in the operating system's vault (or a key file beside the database as a fallback), bound to the address they belong to, passed to workers on standard input and shown only as a marker | test_vault, test_secrets_api, test_secret_flow, test_ai_settings | The file fallback keeps its key next to the data. Rows themselves are not encrypted |
| Session storage | Cookies of a manual sign-in are encrypted, limited to one origin and removed with the scraper. A run that uses a saved session never takes a browser picture | test_profiles, test_browser_view | Real sign-in sites were never tried |
| Log redaction | Known secrets and anything shaped like a key are hidden in logs, errors and screens. Diagnostic reports are built from fixed text and numbers only | test_redact, test_end_to_end, test_diagnostics, test_api_ui | Redaction cannot recognise every identifier a site may print |
| File uploads | The kind of a file is decided by its content, not its name. The size limit applies while the file arrives. Files are stored under generated names, never a name the sender chose | test_files_sniff, test_files_store, test_files_guards, test_imports_ui | Not run on Windows |
| ZIP extraction | Limits on members, size, expansion ratio, paths, links, repeated and overlapping names. Nothing is written under a name taken from the archive | test_files_safezip | |
| XML processing | Parsed with defusedxml: entity bombs and external entities are refused, formulas are never run | test_files_xml, test_files_xlsx | |
| SQL injection | Values are bound parameters. Sort and filter columns are checked against the run's own column list and written from fixed text | test_itemquery, test_run_integrity | |
| XSS | Scraped text reaches the page only as text. No inline script, `innerHTML` or `eval` anywhere in the dashboard code (a test scans for them). Remote images are shown as links and are never fetched by the dashboard | test_security_basics, test_dashboard_privacy | |
| CSRF | Every change needs the `X-ScrapeDesk` header, which a page on another website cannot add. There are no cookies to ride on and no cross-origin access is enabled | test_security_basics | |
| Spreadsheet formulas | CSV cells that start with `=`, `+`, `-` or `@` get a leading apostrophe, Excel cells are written as text, CRM files follow the same rule | test_engine, test_advanced_exports, test_crm_export | A CSV opened in a program that treats the apostrophe differently shows it |
| AI prompt injection | A page is reduced to its structure (no values, links or scripts) before it is sent. The reply may only be simple CSS selectors, which are tested on the page. Nothing a model says is run | test_assistant, test_ai_settings | A hostile page can still make the suggestions worse. No protection against that is absolute |
| Dependencies | `scripts/check_advisories.py` checks the pinned versions, or with `--installed` the whole installed graph, against PyPI release data. One open advisory (Pillow, ImageMath) is explained in finding 5 and guarded by a test | test_advisories, test_dependency_exceptions | Browser binaries and operating-system packages are not covered. The script needs the internet |
| Resource exhaustion | Caps on one response, one download, a whole run, run time, pages, rows, import memory and import time. Compressed bombs stop while they expand. At most two browsers run at once | test_netguard, test_browser_cap, test_runtime_limit, test_files_guards, test_browser_options | Several large previews at once can still use much memory (finding 2) |
| Browser cleanup | Stopping a run stops its whole process family. A browser left by a killed app is found by a secret token at the next start and stopped | test_process_cleanup | One test of a forced kill is skipped on Windows |

What goes into Git is limited by `.gitignore`: environment files, keys,
databases, logs, the data folder, browser sessions and cookies, token and
credential files, private folders, datasets, virtual environments and
traffic captures are all ignored, and `.env.example` is kept. A test checks
the file; a second test asks Git itself and runs only in a checkout.
Check `git status` before every commit anyway: an ignore rule cannot protect
a file that is already tracked.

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
4. Windows importer checks and the recovered package review are recorded
   above. Public demo API authentication passed with USDA. Interactive
   third-party login remains unverified.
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
