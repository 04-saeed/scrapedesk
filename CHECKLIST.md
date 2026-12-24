# ScrapeDesk 2.0 - requirements checklist

Every requirement of `DEVELOPMENT_PLAN.md`, in the plan's own words, one row each, with a status. This is the file a new session reads, together with `PROGRESS.md` and `git log`, to see exactly where the work stands.

Keep it current with `python scripts/checklist.py` (summary, next, set, milestone, check). Do not edit rows by hand unless the tool cannot do it.

> **Reconciliation note (2026-12-24).** Milestones 2F and 2C were brought up to date by hand-checking each row
> against the code and the tests. The rows of Phases 3 to 7 were not maintained while those phases were built
> (2026-12-19 to 2026-12-24) and still read "Not started" for work that exists; `PROGRESS.md` and `TEST_REPORT.md`
> describe that work accurately. They are being reconciled phase by phase; until a phase says so here, trust
> `PROGRESS.md`, not its rows.

## Status words

| Status | Meaning |
|---|---|
| Not started | Nothing built. |
| In progress | Part of it works; the Evidence column says what is missing. |
| Implemented | The code or document exists, but no automated test covers it yet. |
| Tested | Built, and automated tests pass. The Evidence column names the tests and says where they ran. |
| Blocked | Cannot continue without something from outside (a key, an account, a decision). The reason is in the Evidence column. |
| Completed | Built, tested, committed, and the milestone's own acceptance rules are met. |

A milestone is marked Completed only when none of its rows is Not started, In progress, Implemented or Blocked.

## Where a test ran

Unless the Evidence says otherwise, a test ran **on Linux in the cloud workspace, against local servers and the built-in practice website**. No row says "real website" or "Windows" unless that test happened. Live-website and Windows checks are listed as exact steps in `PC_TEST_GUIDE.md`, and their results are recorded in `PROGRESS.md` when the user has run them.

---

# Phase 1 - Audit, recovery and stabilization

## Milestone 1A: Recover interrupted work

Status: **Completed** (plan, line 162)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 1A-01 | Inspect current files. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-02 | Inspect previous changes. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-03 | Inspect Git history. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-04 | Run the current test suite. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-05 | Identify completed Phase 2 features. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-06 | Identify incomplete implementations. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-07 | Verify application startup. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |
| 1A-08 | Create PROGRESS.md. | Completed | Recovery report approved 2026-12-16; tree re-checked against the PC by hash on 2026-12-17 |

## Milestone 1B: Architecture verification

Status: **Implemented** (plan, line 173)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 1B-01 | Document the existing: Backend architecture. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-02 | Document the existing: Frontend architecture. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-03 | Document the existing: Database structure. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-04 | Document the existing: Scraping engines. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-05 | Document the existing: Job execution system. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-06 | Document the existing: Scheduling system. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-07 | Document the existing: API routes. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-08 | Document the existing: Export system. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-09 | Document the existing: AI integration. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-10 | Document the existing: Proxy integration. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-11 | Document the existing: Security protections. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |
| 1B-12 | Do not rewrite existing architecture unless necessary. | Implemented | Snapshot in PROGRESS.md section 13; ARCHITECTURE.md still describes 1.0 and is rewritten in 7E |

## P1 - Phase 1 acceptance criteria

Status: **Completed** (plan, line 191)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P1-01 | Current project state is documented. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |
| P1-02 | Existing changes are preserved. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |
| P1-03 | Test results are recorded. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |
| P1-04 | Current development branch is identified. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |
| P1-05 | The next unfinished milestone is identified. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |
| P1-06 | PROGRESS.md exists. | Completed | PROGRESS.md, CHANGELOG.md, branch feature/scrapedesk-v2 |

# Phase 2 - Core scraping engine improvements

## Milestone 2A: Bug fixes and security improvements

Status: **Completed** (plan, line 206)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2A-01 | Fix the confirmed issues if they still exist: Orphaned log files when deleting active scrapers. | Tested | test_end_to_end (log file removed with the scraper) |
| 2A-02 | Fix the confirmed issues if they still exist: Schedule drift when jobs overlap. | Tested | test_end_to_end::test_overlapping_schedule_does_not_drift_or_skip |
| 2A-03 | Fix the confirmed issues if they still exist: Potential orphaned Chromium processes. | Tested | test_process_cleanup (Linux); Windows process-tree check is in the PC test guide |
| 2A-04 | Fix the confirmed issues if they still exist: Incomplete secret redaction. | Tested | test_redact, test_secret_flow |
| 2A-05 | Implement: URL validation. | Tested | test_netguard |
| 2A-06 | Implement: SSRF protection. | Tested | test_netguard, test_network_engine, test_browser_guard, test_single_door |
| 2A-07 | Implement: Safe redirect handling. | Tested | test_network_engine, test_netguard (every redirect re-checked) |
| 2A-08 | Implement: Blocking unauthorized private-network requests. | Tested | test_netguard, test_network_engine |
| 2A-09 | Implement: Request timeouts. | Tested | REQUEST_TIMEOUT; test_network_engine |
| 2A-10 | Implement: Configurable download limits. | Tested | MAX_RESPONSE_MB, MAX_DOWNLOAD_MB, MAX_RUN_MB; test_network_engine, test_browser_cap |
| 2A-11 | Implement: Secure environment variable handling. | Tested | config limits with warnings, keys over stdin, Chromium without keys; test_vault, test_secret_flow; Windows Credential Manager untested |
| 2A-12 | Implement: Safe error messages. | Tested | test_secrets_api, test_secret_flow |
| 2A-13 | Implement: Reliable browser cleanup. | Tested | test_process_cleanup, test_browser_guard (Linux) |
| 2A-14 | Implement: Proper cancellation of active scraping jobs. | Tested | test_process_cleanup, test_end_to_end stop tests |
| 2A-15 | Preserve existing security protections. | Tested | whole suite |
| 2A-16 | Run the full test suite and commit the milestone. | Completed | commit ee96e74 (423 passed); approved by the user 2026-12-16 |

## Milestone 2B: Deep scraping

Status: **In progress** (plan, line 232)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2B-01 | Implement multi-level website extraction. | In progress | listing to detail page works; more levels are still to do |
| 2B-02 | Support: Listing-page extraction. | Tested | test_end_to_end, test_engine |
| 2B-03 | Support: Detail-page link detection. | Implemented | the wizard proposes a link column; checked by hand, not by a test |
| 2B-04 | Support: Individual detail-page extraction. | Tested | test_end_to_end::test_deep_scraping_follows_detail_pages_and_merges_fields |
| 2B-05 | Support: Separate listing and detail selectors. | Tested | item/detail field lists; test_spider |
| 2B-06 | Support: Multiple extraction levels. | In progress | one detail level only (detail_depth 0 or 1) |
| 2B-07 | Support: Configurable crawl depth. | In progress | detail_depth is 0 or 1; needs a configurable depth |
| 2B-08 | Support: URL normalization. | Implemented | links are made absolute and compared; a dedicated normalization test is still to write |
| 2B-09 | Support: Relative URL resolution. | Tested | test_engine::test_extract_rows_with_links_pairs_each_item_with_its_detail_link |
| 2B-10 | Support: URL deduplication. | Tested | test_spider::test_wants_detail_page_prevents_circular_and_duplicate_links |
| 2B-11 | Support: Circular-link prevention. | Tested | test_spider::test_wants_detail_page_prevents_circular_and_duplicate_links |
| 2B-12 | Support: Same-domain restrictions. | Tested | test_spider; detail pages are same-site only |
| 2B-13 | Support: Explicitly authorized external domains. | Not started | needs a per-scraper list of authorized external domains |
| 2B-14 | Support: Maximum pages. | Tested | max_pages; test_end_to_end |
| 2B-15 | Support: Maximum records. | Tested | max_items; test_end_to_end |
| 2B-16 | Support: Maximum runtime. | Not started | there is no maximum run time yet |
| 2B-17 | Support: Failed-page retry handling. | Tested | Scrapy retries; the listing row is kept if a detail page fails: test_spider |
| 2B-18 | Support: Merging listing and detail-page information. | Tested | test_spider::test_parse_detail_merges_fields_into_the_listing_row |
| 2B-19 | Allow users to configure fields such as: Business name. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-20 | Allow users to configure fields such as: Public business phone number. | Tested | phone field type (phonenumbers): test_engine |
| 2B-21 | Allow users to configure fields such as: Public business email. | Tested | email field type: test_engine |
| 2B-22 | Allow users to configure fields such as: Website. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-23 | Allow users to configure fields such as: Address. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-24 | Allow users to configure fields such as: City. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-25 | Allow users to configure fields such as: State. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-26 | Allow users to configure fields such as: ZIP code. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-27 | Allow users to configure fields such as: Country. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-28 | Allow users to configure fields such as: Industry. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-29 | Allow users to configure fields such as: Category. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-30 | Allow users to configure fields such as: Description. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-31 | Allow users to configure fields such as: Product name. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-32 | Allow users to configure fields such as: Price. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-33 | Allow users to configure fields such as: Rating. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-34 | Allow users to configure fields such as: Public business social links. | Implemented | any column name; field types text, attribute, link, email, phone; business templates come in 4B and 6D |
| 2B-35 | Allow users to configure fields such as: Source URL. | Tested | source_url is added to every row |
| 2B-36 | Allow users to configure fields such as: Extraction timestamp. | Tested | scraped_at is added to every row |
| 2B-37 | Never fabricate missing values. | Implemented | missing values stay empty; no test names this rule yet |
| 2B-38 | Add a detail-page extraction configuration to the existing scraper wizard. | Implemented | detail section of the wizard |
| 2B-39 | Provide previews for listing and detail pages. | Tested | preview opens up to 3 detail pages: test_end_to_end |
| 2B-40 | Test and commit the milestone. | In progress | complete after the missing rows above |

## Milestone 2C: Smart Mode

Status: **In progress** (plan, line 291)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2C-01 | Create a new intelligent extraction mode called Smart Mode. | Tested | Smart mode exists for the two web engines: test_engine, test_end_to_end |
| 2C-02 | Use for: Static HTML. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-03 | Use for: Tables. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-04 | Use for: Lists. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-05 | Use for: Product pages. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-06 | Use for: Business directories. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-07 | Use for: Multi-page crawling. | Tested | Fast mode: test_end_to_end, test_spider |
| 2C-08 | Use for: JavaScript-rendered websites. | Tested | Browser mode: test_end_to_end |
| 2C-09 | Use for: Single-page applications. | Tested | Browser mode: test_end_to_end |
| 2C-10 | Use for: Dynamic content. | Tested | Browser mode: test_end_to_end |
| 2C-11 | Use for: Search forms. | Not started | form interaction belongs to 3A/3D |
| 2C-12 | Use for: Dropdown menus. | Not started | form interaction belongs to 3A/3D |
| 2C-13 | Use for: Filters. | Not started | form interaction belongs to 3A/3D |
| 2C-14 | Use for: Infinite scrolling. | Tested | infinite scroll and Load more: test_end_to_end |
| 2C-15 | Use for: Load More buttons. | Tested | infinite scroll and Load more: test_end_to_end |
| 2C-16 | Use for: REST APIs. | Tested | Linux only; an address that returns JSON is sent to the API engine: test_engine, test_smart_sources::test_reuse_first_response |
| 2C-17 | Use for: Authorized GraphQL APIs. | In progress | GraphQL works in JSON / API mode (2E) with a confirmed POST; Smart Mode cannot recognise a GraphQL endpoint from a GET probe, and does not try |
| 2C-18 | Use for: JSON responses. | Tested | Linux only; test_engine, test_smart_sources |
| 2C-19 | Use for: JSON-LD. | Tested | Linux only; JSON-LD found in a page: test_smart_sources |
| 2C-20 | Use for: Embedded structured data. | Tested | Linux only; a list inside a script: test_smart_sources |
| 2C-21 | Use for: Official third-party APIs. | In progress | official connectors are chosen in the guided setup (5D); Smart Mode does not map an address to a connector |
| 2C-22 | Use for: CSV. | Tested | Linux only; a CSV address goes to Data file mode: test_smart_files, test_files_ui |
| 2C-23 | Use for: XLSX. | Tested | Linux only; an Excel address goes to Data file mode: test_smart_files |
| 2C-24 | Use for: JSON. | Tested | Linux only; an address that answers with JSON goes to the API engine (test_engine); Data file mode also reads .json, .jsonl and GeoJSON files and lists .json links on a download page: test_files_json, test_api_files, test_smart_files |
| 2C-25 | Use for: XML. | Tested | Linux only; an .xml address or an XML content type goes to Data file mode: test_smart_files, test_files_xml |
| 2C-26 | Use for: ZIP. | Tested | Linux only; test_smart_files, test_files_safezip |
| 2C-27 | Use for: PDF. | Tested | Linux only; test_smart_files, test_files_pdf |
| 2C-28 | Use for: TSV. | Tested | Linux only; test_smart_files, test_files_csv |
| 2C-29 | Smart Mode should: 1. Analyze the supplied URL. | Tested | app/engine/smart.py: test_engine |
| 2C-30 | Smart Mode should: 2. Check applicable access restrictions. | Tested | app/engine/smart.py: test_engine |
| 2C-31 | Smart Mode should: 3. Identify the content type. | Tested | app/engine/smart.py: test_engine |
| 2C-32 | Smart Mode should: 4. Detect HTML tables and repeated elements. | Tested | app/engine/smart.py: test_engine |
| 2C-33 | Smart Mode should: 5. Attempt lightweight HTTP extraction where appropriate. | Tested | app/engine/smart.py: test_engine |
| 2C-34 | Smart Mode should: 6. Detect whether JavaScript rendering is required. | Tested | app/engine/smart.py: test_engine |
| 2C-35 | Smart Mode should: 7. Switch to browser rendering when technically necessary and permitted. | Tested | app/engine/smart.py: test_engine |
| 2C-36 | Smart Mode should: 8. Identify structured data. | Tested | Linux only; JSON, JSON-LD and embedded lists are reported and selected: test_smart_sources, test_engine |
| 2C-37 | Smart Mode should: 9. Detect downloadable datasets. | Tested | Linux only; a file address or a page of download links switches to Data file mode and says why: test_smart_files, test_files_ui |
| 2C-38 | Smart Mode should: 10. Recommend official APIs when available. | Tested | Linux only; a link to a service description or alternate JSON feed, and the homepage and directory messages, point to the publisher's API: test_smart_sources, test_smart_files |
| 2C-39 | Smart Mode should: 11. Select the appropriate extraction engine. | Tested | Linux only; Fast, Browser, API and Data file engines are chosen: test_end_to_end, test_smart_sources, test_smart_files |
| 2C-40 | Smart Mode should: 12. Explain the selection to the user. | Tested | the wizard shows the reason |
| 2C-41 | Do not switch engines to evade explicit access restrictions. | Tested | blocks and CAPTCHAs stop the run: test_engine |
| 2C-42 | Detect when a page is merely a homepage, navigation menu or download directory instead of an actual data listing. | Tested | Linux only; homepage, menu and download-directory pages are named: test_smart_sources, test_smart_files |
| 2C-43 | Test and commit the milestone. | In progress | rows 2C-11 to 2C-13 (forms, drop-down menus, filters) and 2C-17 and 2C-21 are still open; see their notes |

## Milestone 2D: Advanced pagination

Status: **In progress** (plan, line 365)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2D-01 | Improve pagination support for: Next buttons. | Tested | test_end_to_end |
| 2D-02 | Improve pagination support for: Numbered pages. | Tested | test_end_to_end |
| 2D-03 | Improve pagination support for: Previous and next navigation. | Tested | the next link is followed; a previous link is never followed back |
| 2D-04 | Improve pagination support for: URL page parameters. | Not started | page addresses from a pattern such as ?page=2 |
| 2D-05 | Improve pagination support for: Offset-based pagination. | In progress | offset paging works for APIs (2E); not for HTML pages |
| 2D-06 | Improve pagination support for: Cursor-based API pagination. | Tested | cursor paging for APIs: test_api_spider, test_api_e2e |
| 2D-07 | Improve pagination support for: Load More buttons. | Tested | test_end_to_end |
| 2D-08 | Improve pagination support for: Infinite scrolling. | Tested | test_end_to_end |
| 2D-09 | Improve pagination support for: Dynamic JavaScript pagination. | In progress | Browser mode follows links and Load more; clicking a JavaScript-only Next button is not covered |
| 2D-10 | Implement: Automatic pagination detection. | Tested | next link, numbered pages and Load more are detected |
| 2D-11 | Implement: Manual pagination overrides. | Tested | next_selector |
| 2D-12 | Implement: Repeated-page detection. | Tested | repeated-page guard: test_spider |
| 2D-13 | Implement: Duplicate-record prevention. | Tested | duplicates are dropped per run |
| 2D-14 | Implement: Disabled-button detection. | In progress | the Load more button is checked; a disabled Next link is not |
| 2D-15 | Implement: End-of-results detection. | Tested | no next link / empty page ends the run |
| 2D-16 | Implement: Configurable page limits. | Tested | max_pages |
| 2D-17 | Implement: Configurable record limits. | Tested | max_items |
| 2D-18 | Implement: Pagination progress reporting. | Tested | live page and item counters |
| 2D-19 | Prevent infinite loops and unnecessary requests. | Tested | repeated-page guard and limits |
| 2D-20 | Test and commit the milestone. | In progress | complete after the missing rows above |

## Milestone 2E: API and JSON extraction

Status: **In progress** (plan, line 395)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2E-01 | Create a dedicated API extraction interface. | Tested | wizard JSON/API mode: test_api_ui; practice site only, no live API yet (7B) |
| 2E-02 | Support: GET requests. | Tested | test_api_spider, test_api_e2e; practice site only, no live API yet (7B) |
| 2E-03 | Support: Authorized POST requests. | Tested | test_api_e2e (POST search, page value in the body), test_api_requests; practice site only, no live API yet (7B) |
| 2E-04 | Support: REST APIs. | Tested | test_api_e2e, test_api_spider; practice site only, no live API yet (7B) |
| 2E-05 | Support: Authorized GraphQL endpoints. | Tested | test_api_e2e (cursor paging, mutation never sent), test_api_requests; practice site only, no live API yet (7B) |
| 2E-06 | Support: Nested JSON objects. | Tested | test_api_extract, test_json_tree, test_api_ui (dashed key names); practice site only, no live API yet (7B) |
| 2E-07 | Support: JSON arrays. | Tested | test_api_extract, test_json_tree, test_api_ui; practice site only, no live API yet (7B) |
| 2E-08 | Support: JSON-LD. | Tested | test_api_extract; practice site only, no live API yet (7B) |
| 2E-09 | Support: Embedded structured data. | Tested | __NEXT_DATA__ and window.X = {...} scripts: test_api_extract, test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-10 | Support: Configurable request headers. | Tested | test_api_requests, test_secrets_ui, test_api_spider; practice site only, no live API yet (7B) |
| 2E-11 | Support: Query parameters. | Tested | test_api_spider, test_secrets_ui; practice site only, no live API yet (7B) |
| 2E-12 | Support: Request bodies. | Tested | JSON, form and GraphQL bodies: test_api_e2e, test_api_requests; practice site only, no live API yet (7B) |
| 2E-13 | Support: API keys. | Tested | in a header or in the address: test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-14 | Support: Bearer tokens. | Tested | test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-15 | Support: Supported authentication methods. | Tested | bearer, basic, API key (header or address), custom: test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-16 | Support: Cursor pagination. | Tested | test_api_spider, test_api_e2e (GraphQL cursor); practice site only, no live API yet (7B) |
| 2E-17 | Support: Offset pagination. | Tested | test_api_spider; practice site only, no live API yet (7B) |
| 2E-18 | Support: Page-number pagination. | Tested | test_api_spider, test_api_e2e (page value in the body, Link header); practice site only, no live API yet (7B) |
| 2E-19 | Create a visual JSON tree viewer. | Tested | test_json_tree, test_api_ui; practice site only, no live API yet (7B) |
| 2E-20 | Allow users to select JSON fields and map them into spreadsheet columns. | Tested | test_api_ui (add a value from the tree as a column); practice site only, no live API yet (7B) |
| 2E-21 | Include: API response preview. | Tested | test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-22 | Include: Response status. | Tested | test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-23 | Include: Response time. | Tested | test_api_e2e, test_api_ui; practice site only, no live API yet (7B) |
| 2E-24 | Include: Rate-limit handling. | Tested | Retry-After, backoff, give up: test_ratelimit, test_api_e2e; practice site only, no live API yet (7B) |
| 2E-25 | Include: Authentication errors. | Tested | 401/403 stop the run as blocked with a message that names the login: test_api_e2e, test_api_spider; practice site only, no live API yet (7B) |
| 2E-26 | Include: Request validation. | Tested | test_api_requests, test_api_e2e (422 answers); practice site only, no live API yet (7B) |
| 2E-27 | Include: Export support. | Tested | CSV, JSON, XLSX of an API run: test_api_e2e; practice site only, no live API yet (7B) |
| 2E-28 | Keep API credentials secure and out of logs. | Tested | login absent from logs, database, exports, samples: test_api_e2e, test_redact, test_api_ui; practice site only, no live API yet (7B) |
| 2E-29 | Test and commit the milestone. | In progress | commit pending |

## Milestone 2F: File and dataset extraction

Status: **Tested** (plan, line 437)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2F-01 | Implement local file uploads and authorized remote dataset imports. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: uploads: test_files_store, test_api_files; web files: test_files_fetch, test_files_discover; screens: test_files_ui |
| 2F-02 | Support: CSV. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_csv, test_files_importer, test_api_files |
| 2F-03 | Support: XLSX. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_xlsx, test_files_importer |
| 2F-04 | Support: JSON. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: JSON, JSON Lines and GeoJSON: test_files_json |
| 2F-05 | Support: XML. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_xml |
| 2F-06 | Support: ZIP. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_safezip, test_files_prepare, test_files_ui (member menu) |
| 2F-07 | Support: PDF. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: text lines and tables: test_files_pdf; scanned pages need the optional Tesseract (not installed here, so the OCR path is checked with a stand-in only) |
| 2F-08 | Support: TSV. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_csv, test_files_prepare, test_files_importer |
| 2F-09 | Provide: File preview. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_prepare, test_api_files (inspect), test_files_ui |
| 2F-10 | Provide: Column selection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: keep, rename, reorder: test_files_models, test_files_importer, test_files_ui |
| 2F-11 | Provide: Search. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: the dataset explorer's search covers a file run: test_api_files |
| 2F-12 | Provide: Filtering. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: up to 10 row filters while importing: test_itemquery, test_files_importer, test_files_ui; the results view has one filter: test_explorer, test_api_files |
| 2F-13 | Provide: Sorting. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: text order, and numbers by value with numeric=true: test_explorer, test_api_files, test_files_ui |
| 2F-14 | Provide: Deduplication. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: none, whole row or chosen columns: test_files_importer, test_itemquery |
| 2F-15 | Provide: Field mapping. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: renaming and reordering columns, name clashes refused: test_files_models, test_files_ui |
| 2F-16 | Provide: Data export. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: the explorer's export in every format follows the view: test_api_files; formulas as text: test_api_files |
| 2F-17 | Provide: Large dataset processing. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: files are read row by row with a row limit and a memory cap: test_files_csv, test_files_importer, test_files_guards, test_files_worker; generated files only, no benchmark of a very large file |
| 2F-18 | Provide: Encoding detection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_prepare, test_files_csv (UTF-8, UTF-16, Windows-1256 and others) |
| 2F-19 | Provide: CSV delimiter detection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_csv |
| 2F-20 | Provide: Multiple worksheet selection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_xlsx, test_files_ui (sheet menu) |
| 2F-21 | Provide: ZIP archive file selection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_safezip, test_files_ui (file inside the ZIP menu) |
| 2F-22 | Provide: PDF text and table extraction. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: test_files_pdf |
| 2F-23 | Protect against: ZIP bombs. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: declared size, real expansion, ratio and entry count: test_files_safezip |
| 2F-24 | Protect against: Path traversal. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: ../, absolute paths, drive letters, links, backslashes, repeated names: test_files_safezip |
| 2F-25 | Protect against: Malicious archives. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: overlapping and self-referencing archives, password-protected files: test_files_safezip, test_files_prepare |
| 2F-26 | Protect against: Oversized downloads. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: cut off while it arrives; an announced size over the limit is refused first: test_files_fetch, test_api_files |
| 2F-27 | Protect against: Unsafe XML processing. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: entity bombs, external entities and DTDs, also inside workbooks: test_files_xml, test_files_xlsx |
| 2F-28 | Protect against: Spreadsheet formula injection. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: formulas are never run and exports write them as text: test_files_xlsx, test_files_csv, test_api_files |
| 2F-29 | Protect against: Excessive memory consumption. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: an import runs in its own process with memory and time limits: test_files_guards, test_files_worker, test_files_importer |
| 2F-30 | Allow importing government datasets without treating download pages as ordinary HTML listings. | Tested | Linux only, practice portal and generated files; not Windows, not a live site: a page of download links or a dataset description lists the files instead of being scraped: test_files_discover, test_files_ui, test_smart_files |
| 2F-31 | Test and commit the milestone. | Tested | full suite of 1,585 tests ran once on Linux: 1,584 passed, the one failure (an old results parameter in test_migrations) was fixed and rerun; after the Smart Mode and explorer changes the affected test files ran again on Linux: 254 passed and 1 failed (a leftover upload from a screen test, fixed by cleaning before and after), then 100 passed in the order that had failed, then the 17 Smart Mode file tests passed; Windows and live portals not run (PC_TEST_GUIDE.md section F) |

## P2 - Phase 2 acceptance criteria

Status: **Not started** (plan, line 484)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P2-01 | Users must be able to: Scrape static websites. | Tested | practice site; real sites were tried with version 1.0 only |
| P2-02 | Users must be able to: Scrape JavaScript-rendered websites. | Tested | practice site; real sites were tried with version 1.0 only |
| P2-03 | Users must be able to: Automatically choose an extraction engine. | In progress | Fast and Browser only |
| P2-04 | Users must be able to: Extract multiple result pages. | Tested | practice site |
| P2-05 | Users must be able to: Follow authorized detail-page links. | Tested | practice site |
| P2-06 | Users must be able to: Merge listing and detail data. | Tested | practice site |
| P2-07 | Users must be able to: Extract nested JSON. | Tested | practice site |
| P2-08 | Users must be able to: Use authorized REST APIs. | Tested | practice site |
| P2-09 | Users must be able to: Import CSV, Excel, ZIP and PDF datasets. | Not started | 2F |
| P2-10 | Users must be able to: Preview and export the extracted information. | Tested | preview and CSV/JSON/XLSX export |
| P2-11 | Stop after Phase 2 and provide a completion report. | Not started | after 2F and the other Phase 2 work |

# Phase 3 - Browser automation and advanced website interaction

## Milestone 3A: Authorized login sessions

Status: **Not started** (plan, line 507)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3A-01 | Implement persistent Playwright browser profiles. | Not started |  |
| 3A-02 | Allow users to: Create a browser profile. | Not started |  |
| 3A-03 | Allow users to: Open a visible browser. | Not started |  |
| 3A-04 | Allow users to: Manually log in to an authorized website. | Not started |  |
| 3A-05 | Allow users to: Complete MFA themselves. | Not started |  |
| 3A-06 | Allow users to: Save the authenticated session locally. | Not started |  |
| 3A-07 | Allow users to: Reuse the session for permitted extraction. | Not started |  |
| 3A-08 | Allow users to: Delete saved sessions. | Not started |  |
| 3A-09 | Allow users to: Reauthenticate when sessions expire. | Not started |  |
| 3A-10 | Support multiple profiles. | Not started |  |
| 3A-11 | Display session status: Active. | Not started |  |
| 3A-12 | Display session status: Expired. | Not started |  |
| 3A-13 | Display session status: Authentication required. | Not started |  |
| 3A-14 | Display session status: Permission denied. | Not started |  |
| 3A-15 | Store session information securely. | Not started |  |
| 3A-16 | Never expose cookies, passwords or authentication tokens in exports, logs or GitHub. | Not started |  |
| 3A-17 | Authentication does not automatically grant permission to scrape a website. | Not started |  |
| 3A-18 | Do not bypass paywalls, MFA or unauthorized access restrictions. | Not started |  |

## Milestone 3B: CAPTCHA and restriction handling

Status: **Not started** (plan, line 539)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3B-01 | Detect: CAPTCHA challenges. | Not started |  |
| 3B-02 | Detect: Cloudflare challenge pages. | Not started |  |
| 3B-03 | Detect: HTTP 401. | Not started |  |
| 3B-04 | Detect: HTTP 403. | Not started |  |
| 3B-05 | Detect: HTTP 429. | Not started |  |
| 3B-06 | Detect: Login redirects. | Not started |  |
| 3B-07 | Detect: Expired sessions. | Not started |  |
| 3B-08 | Detect: Rate limits. | Not started |  |
| 3B-09 | Detect: Access-denied pages. | Not started |  |
| 3B-10 | Detect: robots.txt restrictions. | Not started |  |
| 3B-11 | Detect: Network failures. | Not started |  |
| 3B-12 | When manual verification is required: 1. Pause the job. | Not started |  |
| 3B-13 | When manual verification is required: 2. Explain the reason. | Not started |  |
| 3B-14 | When manual verification is required: 3. Open the visible browser where appropriate. | Not started |  |
| 3B-15 | When manual verification is required: 4. Allow permitted manual verification. | Not started |  |
| 3B-16 | When manual verification is required: 5. Resume only when authorized. | Not started |  |
| 3B-17 | When manual verification is required: 6. Stop safely if access remains restricted. | Not started |  |
| 3B-18 | For rate limits: Respect Retry-After headers. | Not started |  |
| 3B-19 | For rate limits: Reduce concurrency. | Not started |  |
| 3B-20 | For rate limits: Increase delays. | Not started |  |
| 3B-21 | For rate limits: Apply bounded exponential backoff. | Not started |  |
| 3B-22 | For rate limits: Stop repeated unsuccessful requests. | Not started |  |
| 3B-23 | For restricted websites: Explain why extraction stopped. | Not started |  |
| 3B-24 | For restricted websites: Recommend an official API. | Not started |  |
| 3B-25 | For restricted websites: Recommend an authorized dataset. | Not started |  |
| 3B-26 | For restricted websites: Recommend an alternative source. | Not started |  |
| 3B-27 | Do not implement automated CAPTCHA bypass, fingerprint spoofing or proxy rotation intended to evade access restrictions. | Not started |  |

## Milestone 3C: Visual point-and-click selector

Status: **Not started** (plan, line 581)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3C-01 | Build a visual extraction interface. | Not started |  |
| 3C-02 | Allow users to select website elements without writing CSS selectors. | Not started |  |
| 3C-03 | Users should be able to click: Text. | Not started |  |
| 3C-04 | Users should be able to click: Business names. | Not started |  |
| 3C-05 | Users should be able to click: Prices. | Not started |  |
| 3C-06 | Users should be able to click: Phone numbers. | Not started |  |
| 3C-07 | Users should be able to click: Email addresses. | Not started |  |
| 3C-08 | Users should be able to click: Images. | Not started |  |
| 3C-09 | Users should be able to click: Links. | Not started |  |
| 3C-10 | Users should be able to click: Entire listing cards. | Not started |  |
| 3C-11 | Users should be able to click: Table cells. | Not started |  |
| 3C-12 | Users should be able to click: Repeated elements. | Not started |  |
| 3C-13 | Display: Selector. | Not started |  |
| 3C-14 | Display: Matching element count. | Not started |  |
| 3C-15 | Display: Example values. | Not started |  |
| 3C-16 | Display: Field name. | Not started |  |
| 3C-17 | Display: Extraction type. | Not started |  |
| 3C-18 | Display: Data preview. | Not started |  |
| 3C-19 | Support manual selector editing. | Not started |  |
| 3C-20 | Provide a controlled browser or screenshot-based interface where direct website embedding is unavailable. | Not started |  |

## Milestone 3D: Visual workflow builder

Status: **Not started** (plan, line 617)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3D-01 | Create a visual scraping workflow builder. | Not started |  |
| 3D-02 | Support steps such as: Open URL. | Not started |  |
| 3D-03 | Support steps such as: Wait for page. | Not started |  |
| 3D-04 | Support steps such as: Wait for element. | Not started |  |
| 3D-05 | Support steps such as: Enter search text. | Not started |  |
| 3D-06 | Support steps such as: Select dropdown. | Not started |  |
| 3D-07 | Support steps such as: Apply filter. | Not started |  |
| 3D-08 | Support steps such as: Click button. | Not started |  |
| 3D-09 | Support steps such as: Submit search. | Not started |  |
| 3D-10 | Support steps such as: Extract listings. | Not started |  |
| 3D-11 | Support steps such as: Follow detail links. | Not started |  |
| 3D-12 | Support steps such as: Extract details. | Not started |  |
| 3D-13 | Support steps such as: Navigate to next page. | Not started |  |
| 3D-14 | Support steps such as: Scroll. | Not started |  |
| 3D-15 | Support steps such as: Download dataset. | Not started |  |
| 3D-16 | Support steps such as: Transform data. | Not started |  |
| 3D-17 | Support steps such as: Export results. | Not started |  |
| 3D-18 | Allow users to: Add steps. | Not started |  |
| 3D-19 | Allow users to: Remove steps. | Not started |  |
| 3D-20 | Allow users to: Reorder steps. | Not started |  |
| 3D-21 | Allow users to: Edit steps. | Not started |  |
| 3D-22 | Allow users to: Test individual steps. | Not started |  |
| 3D-23 | Allow users to: Save reusable workflows. | Not started |  |
| 3D-24 | Allow users to: Duplicate workflows. | Not started |  |
| 3D-25 | Do not allow unrestricted code execution through workflow definitions. | Not started |  |

## Milestone 3E: Browser performance

Status: **Not started** (plan, line 652)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3E-01 | Implement: Headless and visible browser modes. | Not started |  |
| 3E-02 | Implement: Optional image blocking. | Not started |  |
| 3E-03 | Implement: Optional video blocking. | Not started |  |
| 3E-04 | Implement: Optional font blocking. | Not started |  |
| 3E-05 | Implement: Configurable page timeouts. | Not started |  |
| 3E-06 | Implement: Browser context reuse. | Not started |  |
| 3E-07 | Implement: Proper browser cleanup. | Not started |  |
| 3E-08 | Implement: Resource usage monitoring. | Not started |  |
| 3E-09 | Implement: Configurable concurrency. | Not started |  |
| 3E-10 | Do not block resources required for successful extraction. | Not started |  |

## P3 - Phase 3 acceptance criteria

Status: **Not started** (plan, line 668)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P3-01 | Users can interact with authorized dynamic websites, reuse permitted login sessions, visually select fields, configure browser workflows and understand access-related failures. | Not started |  |
| P3-02 | Test all features and stop for approval. | Not started |  |

# Phase 4 - Data management and job reliability

## Milestone 4A: Data cleaning

Status: **Not started** (plan, line 678)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4A-01 | Implement: Duplicate removal. | Not started |  |
| 4A-02 | Implement: Empty-row removal. | Not started |  |
| 4A-03 | Implement: Whitespace normalization. | Not started |  |
| 4A-04 | Implement: Text normalization. | Not started |  |
| 4A-05 | Implement: Phone number formatting. | Not started |  |
| 4A-06 | Implement: Email syntax validation. | Not started |  |
| 4A-07 | Implement: URL normalization. | Not started |  |
| 4A-08 | Implement: Date formatting. | Not started |  |
| 4A-09 | Implement: Currency formatting. | Not started |  |
| 4A-10 | Implement: Numeric conversion. | Not started |  |
| 4A-11 | Implement: Column renaming. | Not started |  |
| 4A-12 | Implement: Column splitting. | Not started |  |
| 4A-13 | Implement: Column merging. | Not started |  |
| 4A-14 | Implement: Search. | Not started |  |
| 4A-15 | Implement: Filtering. | Not started |  |
| 4A-16 | Implement: Sorting. | Not started |  |
| 4A-17 | Implement: Missing-value handling. | Not started |  |
| 4A-18 | Implement: Custom field mapping. | Not started |  |
| 4A-19 | Allow users to preview transformations. | Not started |  |
| 4A-20 | Preserve the original extracted dataset. | Not started |  |
| 4A-21 | Include source URLs and extraction timestamps. | Not started |  |

## Milestone 4B: Business data workspace

Status: **Not started** (plan, line 707)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4B-01 | Create a specialized workspace for authorized business research and lead generation. | Not started |  |
| 4B-02 | Support fields such as: Business name. | Not started |  |
| 4B-03 | Support fields such as: Industry. | Not started |  |
| 4B-04 | Support fields such as: Category. | Not started |  |
| 4B-05 | Support fields such as: Public business phone. | Not started |  |
| 4B-06 | Support fields such as: Public business email. | Not started |  |
| 4B-07 | Support fields such as: Website. | Not started |  |
| 4B-08 | Support fields such as: Business address. | Not started |  |
| 4B-09 | Support fields such as: City. | Not started |  |
| 4B-10 | Support fields such as: State. | Not started |  |
| 4B-11 | Support fields such as: ZIP code. | Not started |  |
| 4B-12 | Support fields such as: Country. | Not started |  |
| 4B-13 | Support fields such as: Public business social links. | Not started |  |
| 4B-14 | Support fields such as: Source URL. | Not started |  |
| 4B-15 | Provide filters for: Country. | Not started |  |
| 4B-16 | Provide filters for: State. | Not started |  |
| 4B-17 | Provide filters for: City. | Not started |  |
| 4B-18 | Provide filters for: ZIP code. | Not started |  |
| 4B-19 | Provide filters for: Industry. | Not started |  |
| 4B-20 | Provide filters for: Category. | Not started |  |
| 4B-21 | Provide filters for: Website availability. | Not started |  |
| 4B-22 | Provide filters for: Phone availability. | Not started |  |
| 4B-23 | Provide filters for: Email availability. | Not started |  |
| 4B-24 | Include: Contact completeness score. | Not started |  |
| 4B-25 | Include: Data quality score. | Not started |  |
| 4B-26 | Include: Duplicate detection. | Not started |  |
| 4B-27 | Include: Source attribution. | Not started |  |
| 4B-28 | Include: Dataset merging. | Not started |  |
| 4B-29 | Include: CRM-compatible export. | Not started |  |
| 4B-30 | Include: Suppression-list import. | Not started |  |
| 4B-31 | Do not generate guessed emails or phone numbers. | Not started |  |
| 4B-32 | Do not collect sensitive personal information or private contact details. | Not started |  |

## Milestone 4C: Property dataset workspace

Status: **Not started** (plan, line 753)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4C-01 | Support authorized public property datasets. | Not started |  |
| 4C-02 | Potential fields, where permitted: Property address. | Not started |  |
| 4C-03 | Potential fields, where permitted: Property type. | Not started |  |
| 4C-04 | Potential fields, where permitted: Parcel identifier. | Not started |  |
| 4C-05 | Potential fields, where permitted: County. | Not started |  |
| 4C-06 | Potential fields, where permitted: State. | Not started |  |
| 4C-07 | Potential fields, where permitted: ZIP code. | Not started |  |
| 4C-08 | Potential fields, where permitted: Assessed property value. | Not started |  |
| 4C-09 | Potential fields, where permitted: Property classification. | Not started |  |
| 4C-10 | Potential fields, where permitted: Other authorized public fields. | Not started |  |
| 4C-11 | Support: Government dataset imports. | Not started |  |
| 4C-12 | Support: CSV and ZIP processing. | Not started |  |
| 4C-13 | Support: Geographic filters. | Not started |  |
| 4C-14 | Support: Property-type filters. | Not started |  |
| 4C-15 | Support: Dataset merging. | Not started |  |
| 4C-16 | Support: Source attribution. | Not started |  |
| 4C-17 | Support: Export. | Not started |  |
| 4C-18 | Respect applicable privacy, commercial-use and retention requirements. | Not started |  |
| 4C-19 | Do not enrich property records with private personal contact information. | Not started |  |

## Milestone 4D: Job management

Status: **Not started** (plan, line 783)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4D-01 | Implement a reliable background job system. | Not started |  |
| 4D-02 | Job statuses: Queued. | Not started |  |
| 4D-03 | Job statuses: Running. | Not started |  |
| 4D-04 | Job statuses: Paused. | Not started |  |
| 4D-05 | Job statuses: Waiting for authentication. | Not started |  |
| 4D-06 | Job statuses: Waiting for manual verification. | Not started |  |
| 4D-07 | Job statuses: Completed. | Not started |  |
| 4D-08 | Job statuses: Partially completed. | Not started |  |
| 4D-09 | Job statuses: Failed. | Not started |  |
| 4D-10 | Job statuses: Cancelled. | Not started |  |
| 4D-11 | Allow users to: Start jobs. | Not started |  |
| 4D-12 | Allow users to: Pause jobs. | Not started |  |
| 4D-13 | Allow users to: Resume jobs. | Not started |  |
| 4D-14 | Allow users to: Cancel jobs. | Not started |  |
| 4D-15 | Allow users to: Retry failed jobs. | Not started |  |
| 4D-16 | Allow users to: Duplicate scraper configurations. | Not started |  |
| 4D-17 | Allow users to: Edit configurations. | Not started |  |
| 4D-18 | Allow users to: Schedule jobs. | Not started |  |
| 4D-19 | Allow users to: Recover interrupted jobs. | Not started |  |
| 4D-20 | Use the existing database architecture where appropriate. | Not started |  |

## Milestone 4E: Scheduling and change detection

Status: **Not started** (plan, line 817)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4E-01 | Improve existing scheduling. | Not started |  |
| 4E-02 | Support: One-time execution. | Not started |  |
| 4E-03 | Support: Hourly execution. | Not started |  |
| 4E-04 | Support: Daily execution. | Not started |  |
| 4E-05 | Support: Weekly execution. | Not started |  |
| 4E-06 | Support: Custom intervals. | Not started |  |
| 4E-07 | Prevent overlapping executions unless explicitly configured. | Not started |  |
| 4E-08 | Detect: New records. | Not started |  |
| 4E-09 | Detect: Removed records. | Not started |  |
| 4E-10 | Detect: Updated records. | Not started |  |
| 4E-11 | Detect: Price changes. | Not started |  |
| 4E-12 | Detect: Changes in selected fields. | Not started |  |
| 4E-13 | Allow historical comparisons. | Not started |  |

## Milestone 4F: Advanced exports

Status: **Not started** (plan, line 843)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4F-01 | Support: Excel. | Not started |  |
| 4F-02 | Support: CSV. | Not started |  |
| 4F-03 | Support: JSON. | Not started |  |
| 4F-04 | Support: JSON Lines. | Not started |  |
| 4F-05 | Support: XML. | Not started |  |
| 4F-06 | Support: SQLite. | Not started |  |
| 4F-07 | Provide: Selected-column export. | Not started |  |
| 4F-08 | Provide: Filtered-data export. | Not started |  |
| 4F-09 | Provide: Full-dataset export. | Not started |  |
| 4F-10 | Provide: Changed-record export. | Not started |  |
| 4F-11 | Provide: Failed-URL export. | Not started |  |
| 4F-12 | Provide: Scraper configuration export. | Not started |  |
| 4F-13 | Handle large datasets through streaming or chunked exports. | Not started |  |
| 4F-14 | Respect Excel worksheet row limits. | Not started |  |
| 4F-15 | Protect exports against formula injection. | Not started |  |

## P4 - Phase 4 acceptance criteria

Status: **Not started** (plan, line 869)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P4-01 | The application can manage large datasets, clean and deduplicate records, resume interrupted jobs, schedule recurring extraction and export professional datasets. | Not started |  |
| P4-02 | Test all features and stop for approval. | Not started |  |

# Phase 5 - AI, DataImpulse and official API integrations

## Milestone 5A: AI extraction assistant

Status: **Not started** (plan, line 879)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5A-01 | Implement an intelligent natural-language scraping assistant. | Not started |  |
| 5A-02 | The assistant should: Analyze accessible website content. | Not started |  |
| 5A-03 | The assistant should: Identify repeated elements. | Not started |  |
| 5A-04 | The assistant should: Detect tables. | Not started |  |
| 5A-05 | The assistant should: Identify listing cards. | Not started |  |
| 5A-06 | The assistant should: Suggest extraction fields. | Not started |  |
| 5A-07 | The assistant should: Generate CSS or XPath selectors. | Not started |  |
| 5A-08 | The assistant should: Identify detail-page links. | Not started |  |
| 5A-09 | The assistant should: Identify pagination controls. | Not started |  |
| 5A-10 | The assistant should: Identify structured data. | Not started |  |
| 5A-11 | The assistant should: Recommend an extraction engine. | Not started |  |
| 5A-12 | The assistant should: Suggest a scraping workflow. | Not started |  |
| 5A-13 | The assistant should: Explain its recommendations. | Not started |  |
| 5A-14 | Use deterministic extraction whenever possible. | Not started |  |
| 5A-15 | Support: Gemini. | Not started |  |
| 5A-16 | Support: Ollama. | Not started |  |
| 5A-17 | Support: OpenAI-compatible APIs. | Not started |  |
| 5A-18 | Support: Optional Claude API. | Not started |  |
| 5A-19 | Support: Optional OpenAI API. | Not started |  |
| 5A-20 | Support: Non-AI fallback. | Not started |  |
| 5A-21 | Use structured JSON outputs. | Not started |  |
| 5A-22 | Treat website content as untrusted input. | Not started |  |
| 5A-23 | Prevent prompt injection from webpages. | Not started |  |
| 5A-24 | Never execute arbitrary AI-generated code. | Not started |  |
| 5A-25 | Do not send secrets, authentication cookies or unnecessary personal information to external AI providers. | Not started |  |

## Milestone 5B: AI settings and cost management

Status: **Not started** (plan, line 927)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5B-01 | Requirements: Prioritize free and local AI options. | Not started |  |
| 5B-02 | Requirements: Support Ollama. | Not started |  |
| 5B-03 | Requirements: Support Gemini free-tier access where available. | Not started |  |
| 5B-04 | Requirements: Keep Claude API optional. | Not started |  |
| 5B-05 | Requirements: Keep OpenAI API optional. | Not started |  |
| 5B-06 | Requirements: Implement provider-independent architecture. | Not started |  |
| 5B-07 | Requirements: Provide connection testing. | Not started |  |
| 5B-08 | Requirements: Track AI requests. | Not started |  |
| 5B-09 | Requirements: Track token usage when available. | Not started |  |
| 5B-10 | Requirements: Display estimated costs. | Not started |  |
| 5B-11 | Requirements: Support configurable usage limits. | Not started |  |
| 5B-12 | Requirements: Cache reusable AI results. | Not started |  |
| 5B-13 | Requirements: Keep essential scraping features functional without AI. | Not started |  |
| 5B-14 | Do not require an additional paid subscription. | Not started |  |

## Milestone 5C: DataImpulse integration

Status: **Not started** (plan, line 951)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5C-01 | Improve the existing optional DataImpulse integration. | Not started |  |
| 5C-02 | Create a dedicated Proxy Settings dashboard. | Not started |  |
| 5C-03 | Support: DataImpulse. | Not started |  |
| 5C-04 | Support: User-provided HTTP proxies. | Not started |  |
| 5C-05 | Support: HTTPS proxies. | Not started |  |
| 5C-06 | Support: SOCKS proxies where supported. | Not started |  |
| 5C-07 | Support: Direct connections. | Not started |  |
| 5C-08 | Allow configuration of: Hostname. | Not started |  |
| 5C-09 | Allow configuration of: Port. | Not started |  |
| 5C-10 | Allow configuration of: Username. | Not started |  |
| 5C-11 | Allow configuration of: Password. | Not started |  |
| 5C-12 | Allow configuration of: Authorized target country. | Not started |  |
| 5C-13 | Allow configuration of: Connection timeout. | Not started |  |
| 5C-14 | Allow configuration of: Session settings. | Not started |  |
| 5C-15 | Allow configuration of: Bandwidth budget. | Not started |  |
| 5C-16 | Implement: Proxy connection testing. | Not started |  |
| 5C-17 | Implement: Connection health monitoring. | Not started |  |
| 5C-18 | Implement: Bandwidth tracking. | Not started |  |
| 5C-19 | Implement: Estimated cost tracking. | Not started |  |
| 5C-20 | Implement: Per-job usage statistics. | Not started |  |
| 5C-21 | Implement: Connection failure reporting. | Not started |  |
| 5C-22 | Implement: Secure credential storage. | Not started |  |
| 5C-23 | Use proxies for authorized geographic testing, regional data collection and approved network routing. | Not started |  |
| 5C-24 | Do not use proxies to evade IP bans, access restrictions or explicit rate limits. | Not started |  |

## Milestone 5D: Official API connector architecture

Status: **Not started** (plan, line 992)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5D-01 | Create modular connectors for authorized data sources. | Not started |  |
| 5D-02 | Prioritize: 1. OpenStreetMap Overpass API. | Not started |  |
| 5D-03 | Prioritize: 2. Wikipedia or MediaWiki API. | Not started |  |
| 5D-04 | Prioritize: 3. GitHub REST API. | Not started |  |
| 5D-05 | Prioritize: 4. Government open-data APIs. | Not started |  |
| 5D-06 | Prioritize: 5. Generic REST API connector. | Not started |  |
| 5D-07 | Prioritize: 6. Google Places API. | Not started |  |
| 5D-08 | Prioritize: 7. Yelp Places API. | Not started |  |
| 5D-09 | Prioritize: 8. Meta Graph API where authorized. | Not started |  |
| 5D-10 | Prioritize: 9. Other licensed business data providers. | Not started |  |
| 5D-11 | Prioritize: 10. Licensed property data providers. | Not started |  |
| 5D-12 | Each connector should support: Authentication. | Not started |  |
| 5D-13 | Each connector should support: Available endpoints. | Not started |  |
| 5D-14 | Each connector should support: Field mapping. | Not started |  |
| 5D-15 | Each connector should support: Search parameters. | Not started |  |
| 5D-16 | Each connector should support: Pagination. | Not started |  |
| 5D-17 | Each connector should support: Rate-limit handling. | Not started |  |
| 5D-18 | Each connector should support: Error handling. | Not started |  |
| 5D-19 | Each connector should support: Usage monitoring. | Not started |  |
| 5D-20 | Each connector should support: Cost estimation. | Not started |  |
| 5D-21 | Each connector should support: Export. | Not started |  |
| 5D-22 | Verify current official documentation before implementing. | Not started |  |
| 5D-23 | Do not invent endpoints or claim access to unavailable fields. | Not started |  |
| 5D-24 | Respect provider-specific data storage, export, attribution and usage restrictions. | Not started |  |

## Milestone 5E: Optional external data providers

Status: **Not started** (plan, line 1030)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5E-01 | Evaluate optional providers such as Bright Data for authorized datasets or managed data access. | Not started |  |
| 5E-02 | Do not make these services mandatory. | Not started |  |
| 5E-03 | Do not purchase subscriptions. | Not started |  |
| 5E-04 | Explain: What the provider offers. | Not started |  |
| 5E-05 | Explain: Which limitation it addresses. | Not started |  |
| 5E-06 | Explain: Whether an official API or free alternative exists. | Not started |  |
| 5E-07 | Explain: Pricing requirements. | Not started |  |
| 5E-08 | Explain: Required credentials. | Not started |  |
| 5E-09 | Explain: Applicable usage restrictions. | Not started |  |
| 5E-10 | Only implement paid integrations after approval. | Not started |  |

## Milestone 5F: External exports

Status: **Not started** (plan, line 1049)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5F-01 | Add optional authorized integrations for: Google Sheets. | Not started |  |
| 5F-02 | Add optional authorized integrations for: Webhooks. | Not started |  |
| 5F-03 | Add optional authorized integrations for: REST endpoints. | Not started |  |
| 5F-04 | Add optional authorized integrations for: CRM-compatible formats. | Not started |  |
| 5F-05 | Implement connection testing, error handling and secure credential management. | Not started |  |

## P5 - Phase 5 acceptance criteria

Status: **Not started** (plan, line 1060)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P5-01 | Users can configure optional AI providers, receive intelligent extraction suggestions, test DataImpulse connections, use official APIs and export data through supported integrations. | Not started |  |
| P5-02 | Test all features and stop for approval. | Not started |  |

# Phase 6 - Professional dashboard and user experience

## Milestone 6A: Dashboard design system

Status: **Not started** (plan, line 1076)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6A-01 | Implement: Modern professional interface. | Not started |  |
| 6A-02 | Implement: Responsive layouts. | Not started |  |
| 6A-03 | Implement: Light mode. | Not started |  |
| 6A-04 | Implement: Dark mode. | Not started |  |
| 6A-05 | Implement: Collapsible sidebar. | Not started |  |
| 6A-06 | Implement: Consistent typography. | Not started |  |
| 6A-07 | Implement: Accessible controls. | Not started |  |
| 6A-08 | Implement: Loading indicators. | Not started |  |
| 6A-09 | Implement: Empty states. | Not started |  |
| 6A-10 | Implement: Confirmation dialogs. | Not started |  |
| 6A-11 | Implement: Tooltips. | Not started |  |
| 6A-12 | Implement: Persistent error messages. | Not started |  |
| 6A-13 | Implement: Professional tables. | Not started |  |
| 6A-14 | Implement: Clear status indicators. | Not started |  |
| 6A-15 | Avoid unnecessary animations and visual clutter. | Not started |  |

## Milestone 6B: Navigation

Status: **Not started** (plan, line 1097)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6B-01 | Organize the application into appropriate sections: Overview. | Not started |  |
| 6B-02 | Organize the application into appropriate sections: New Scraper. | Not started |  |
| 6B-03 | Organize the application into appropriate sections: My Scrapers. | Not started |  |
| 6B-04 | Organize the application into appropriate sections: Smart Scraper. | Not started |  |
| 6B-05 | Organize the application into appropriate sections: Visual Selector. | Not started |  |
| 6B-06 | Organize the application into appropriate sections: Workflow Builder. | Not started |  |
| 6B-07 | Organize the application into appropriate sections: API Connectors. | Not started |  |
| 6B-08 | Organize the application into appropriate sections: Data Imports. | Not started |  |
| 6B-09 | Organize the application into appropriate sections: Datasets. | Not started |  |
| 6B-10 | Organize the application into appropriate sections: Business Data. | Not started |  |
| 6B-11 | Organize the application into appropriate sections: Property Data. | Not started |  |
| 6B-12 | Organize the application into appropriate sections: Run History. | Not started |  |
| 6B-13 | Organize the application into appropriate sections: Schedules. | Not started |  |
| 6B-14 | Organize the application into appropriate sections: Browser Sessions. | Not started |  |
| 6B-15 | Organize the application into appropriate sections: Proxy Settings. | Not started |  |
| 6B-16 | Organize the application into appropriate sections: AI Settings. | Not started |  |
| 6B-17 | Organize the application into appropriate sections: Logs. | Not started |  |
| 6B-18 | Organize the application into appropriate sections: Documentation. | Not started |  |
| 6B-19 | Organize the application into appropriate sections: General Settings. | Not started |  |
| 6B-20 | Group related sections logically to avoid an overcrowded sidebar. | Not started |  |
| 6B-21 | Every visible button must perform a real function. | Not started |  |

## Milestone 6C: Overview dashboard

Status: **Not started** (plan, line 1125)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6C-01 | Display actual application statistics: Total scraping jobs. | Not started |  |
| 6C-02 | Display actual application statistics: Active jobs. | Not started |  |
| 6C-03 | Display actual application statistics: Completed jobs. | Not started |  |
| 6C-04 | Display actual application statistics: Failed jobs. | Not started |  |
| 6C-05 | Display actual application statistics: Total extracted records. | Not started |  |
| 6C-06 | Display actual application statistics: Success rate. | Not started |  |
| 6C-07 | Display actual application statistics: Average execution time. | Not started |  |
| 6C-08 | Display actual application statistics: Recent activity. | Not started |  |
| 6C-09 | Display actual application statistics: Records collected over time. | Not started |  |
| 6C-10 | Display actual application statistics: Engine usage. | Not started |  |
| 6C-11 | Display actual application statistics: Proxy bandwidth. | Not started |  |
| 6C-12 | Display actual application statistics: API usage. | Not started |  |
| 6C-13 | Display actual application statistics: AI usage. | Not started |  |
| 6C-14 | Display actual application statistics: Estimated operating costs. | Not started |  |
| 6C-15 | Use real database values. | Not started |  |
| 6C-16 | Do not use fake metrics. | Not started |  |

## Milestone 6D: Beginner-friendly scraping wizard

Status: **Not started** (plan, line 1148)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6D-01 | Step 1: Enter a URL or select a data source. | Not started |  |
| 6D-02 | Step 2: Describe the desired data. | Not started |  |
| 6D-03 | Step 3: Select Smart, Fast, Browser, API or File mode. | Not started |  |
| 6D-04 | Step 4: Analyze the website or data source. | Not started |  |
| 6D-05 | Step 5: Select extraction fields. | Not started |  |
| 6D-06 | Step 6: Configure detail-page extraction. | Not started |  |
| 6D-07 | Step 7: Configure pagination. | Not started |  |
| 6D-08 | Step 8: Preview the results. | Not started |  |
| 6D-09 | Step 9: Configure limits and scheduling. | Not started |  |
| 6D-10 | Step 10: Start the job. | Not started |  |
| 6D-11 | Step 11: Monitor progress. | Not started |  |
| 6D-12 | Step 12: Clean and export the results. | Not started |  |
| 6D-13 | Keep manual advanced settings available for experienced users. | Not started |  |

## Milestone 6E: Live scraping monitor

Status: **Not started** (plan, line 1178)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6E-01 | Create a live job execution screen. | Not started |  |
| 6E-02 | Display: Current URL. | Not started |  |
| 6E-03 | Display: Current extraction stage. | Not started |  |
| 6E-04 | Display: Pages visited. | Not started |  |
| 6E-05 | Display: Records collected. | Not started |  |
| 6E-06 | Display: Successful requests. | Not started |  |
| 6E-07 | Display: Failed requests. | Not started |  |
| 6E-08 | Display: Duplicate records. | Not started |  |
| 6E-09 | Display: Elapsed time. | Not started |  |
| 6E-10 | Display: Estimated remaining time. | Not started |  |
| 6E-11 | Display: Request rate. | Not started |  |
| 6E-12 | Display: Current engine. | Not started |  |
| 6E-13 | Display: Bandwidth usage. | Not started |  |
| 6E-14 | Display: Recent extracted records. | Not started |  |
| 6E-15 | Display: Live logs. | Not started |  |
| 6E-16 | Allow users to pause, resume or stop jobs. | Not started |  |
| 6E-17 | Show browser screenshots where useful. | Not started |  |
| 6E-18 | Never display passwords, session cookies or tokens. | Not started |  |

## Milestone 6F: Error diagnosis

Status: **Not started** (plan, line 1205)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6F-01 | Replace generic errors with actionable explanations. | Not started |  |
| 6F-02 | Examples: No repeated elements detected. | Not started |  |
| 6F-03 | Examples: This page appears to be a navigation menu. | Not started |  |
| 6F-04 | Examples: JavaScript rendering is required. | Not started |  |
| 6F-05 | Examples: The selected CSS selector returned no results. | Not started |  |
| 6F-06 | Examples: Pagination could not be detected. | Not started |  |
| 6F-07 | Examples: Authentication is required. | Not started |  |
| 6F-08 | Examples: Your session expired. | Not started |  |
| 6F-09 | Examples: The server requested a lower request rate. | Not started |  |
| 6F-10 | Examples: This URL is restricted by robots.txt. | Not started |  |
| 6F-11 | Examples: This page contains downloadable datasets. | Not started |  |
| 6F-12 | Examples: An official API may be available. | Not started |  |
| 6F-13 | Examples: Manual verification is required. | Not started |  |
| 6F-14 | Each error should explain: What happened. | Not started |  |
| 6F-15 | Each error should explain: Why it happened. | Not started |  |
| 6F-16 | Each error should explain: What the user can do next. | Not started |  |
| 6F-17 | Each error should explain: Relevant diagnostic information. | Not started |  |
| 6F-18 | Provide downloadable diagnostic reports with secrets removed. | Not started |  |

## Milestone 6G: Dataset explorer

Status: **Not started** (plan, line 1233)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6G-01 | Create a professional data exploration interface. | Not started |  |
| 6G-02 | Support: Search. | Not started |  |
| 6G-03 | Support: Filtering. | Not started |  |
| 6G-04 | Support: Sorting. | Not started |  |
| 6G-05 | Support: Pagination. | Not started |  |
| 6G-06 | Support: Column visibility. | Not started |  |
| 6G-07 | Support: Column resizing. | Not started |  |
| 6G-08 | Support: Record selection. | Not started |  |
| 6G-09 | Support: Data transformation. | Not started |  |
| 6G-10 | Support: Export. | Not started |  |
| 6G-11 | Support: Historical comparisons. | Not started |  |
| 6G-12 | Support: Source information. | Not started |  |
| 6G-13 | Support: Data quality indicators. | Not started |  |
| 6G-14 | Handle large datasets efficiently. | Not started |  |

## P6 - Phase 6 acceptance criteria

Status: **Not started** (plan, line 1254)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P6-01 | The application has a polished, responsive and fully functional dashboard that a beginner can use without programming knowledge. | Not started |  |
| P6-02 | Test the complete user journey and stop for approval. | Not started |  |

# Phase 7 - Final testing, security, documentation and release

## Milestone 7A: Automated testing

Status: **Not started** (plan, line 1266)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7A-01 | Preserve the original 43 tests and all new tests. | Not started |  |
| 7A-02 | Add coverage for: Smart engine selection. | Not started |  |
| 7A-03 | Add coverage for: CSS selectors. | Not started |  |
| 7A-04 | Add coverage for: XPath selectors. | Not started |  |
| 7A-05 | Add coverage for: Deep scraping. | Not started |  |
| 7A-06 | Add coverage for: Pagination. | Not started |  |
| 7A-07 | Add coverage for: JSON extraction. | Not started |  |
| 7A-08 | Add coverage for: API authentication. | Not started |  |
| 7A-09 | Add coverage for: API pagination. | Not started |  |
| 7A-10 | Add coverage for: File imports. | Not started |  |
| 7A-11 | Add coverage for: ZIP safety. | Not started |  |
| 7A-12 | Add coverage for: PDF extraction. | Not started |  |
| 7A-13 | Add coverage for: Browser sessions. | Not started |  |
| 7A-14 | Add coverage for: Session expiration. | Not started |  |
| 7A-15 | Add coverage for: CAPTCHA detection. | Not started |  |
| 7A-16 | Add coverage for: Rate limiting. | Not started |  |
| 7A-17 | Add coverage for: robots.txt handling. | Not started |  |
| 7A-18 | Add coverage for: Duplicate removal. | Not started |  |
| 7A-19 | Add coverage for: Job recovery. | Not started |  |
| 7A-20 | Add coverage for: Scheduling. | Not started |  |
| 7A-21 | Add coverage for: Data exports. | Not started |  |
| 7A-22 | Add coverage for: Secret redaction. | Not started |  |
| 7A-23 | Add coverage for: SSRF protection. | Not started |  |
| 7A-24 | Add coverage for: AI output validation. | Not started |  |
| 7A-25 | Add coverage for: Workflow execution. | Not started |  |
| 7A-26 | Add coverage for: Dashboard functionality. | Not started |  |
| 7A-27 | Run all tests and report actual results. | Not started |  |

## Milestone 7B: Real-world website testing

Status: **Not started** (plan, line 1300)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7B-01 | Do not rely exclusively on practice websites. | Not started |  |
| 7B-02 | Use permitted real-world sources covering: Static HTML lists. | Not started |  |
| 7B-03 | Use permitted real-world sources covering: JavaScript-rendered websites. | Not started |  |
| 7B-04 | Use permitted real-world sources covering: HTML tables. | Not started |  |
| 7B-05 | Use permitted real-world sources covering: Numbered pagination. | Not started |  |
| 7B-06 | Use permitted real-world sources covering: Next-button pagination. | Not started |  |
| 7B-07 | Use permitted real-world sources covering: Infinite scrolling. | Not started |  |
| 7B-08 | Use permitted real-world sources covering: Load More buttons. | Not started |  |
| 7B-09 | Use permitted real-world sources covering: Listing and detail pages. | Not started |  |
| 7B-10 | Use permitted real-world sources covering: Public JSON APIs. | Not started |  |
| 7B-11 | Use permitted real-world sources covering: Government CSV datasets. | Not started |  |
| 7B-12 | Use permitted real-world sources covering: Downloadable ZIP datasets. | Not started |  |
| 7B-13 | Use permitted real-world sources covering: PDF extraction. | Not started |  |
| 7B-14 | Use permitted real-world sources covering: Authorized login sessions. | Not started |  |
| 7B-15 | Use permitted real-world sources covering: API authentication. | Not started |  |
| 7B-16 | Use permitted real-world sources covering: Optional DataImpulse connectivity. | Not started |  |
| 7B-17 | Potential sources: Books to Scrape. | Not started |  |
| 7B-18 | Potential sources: Quotes to Scrape. | Not started |  |
| 7B-19 | Potential sources: Wikipedia public tables. | Not started |  |
| 7B-20 | Potential sources: OpenStreetMap Overpass API. | Not started |  |
| 7B-21 | Potential sources: GitHub official API. | Not started |  |
| 7B-22 | Potential sources: US government open-data portals. | Not started |  |
| 7B-23 | Potential sources: Authorized business directories. | Not started |  |
| 7B-24 | Potential sources: Public business license datasets. | Not started |  |
| 7B-25 | Potential sources: Authorized public property datasets. | Not started |  |
| 7B-26 | Include everyday real-world sources in addition to practice sites. | Not started |  |
| 7B-27 | Verify access permissions before testing. | Not started |  |
| 7B-28 | Use controlled local fixtures for CAPTCHA, rate limits, authentication failures and access-denied scenarios. | Not started |  |
| 7B-29 | Do not intentionally trigger protections on third-party websites. | Not started |  |
| 7B-30 | For each test, record: Source URL. | Not started |  |
| 7B-31 | For each test, record: Extraction engine. | Not started |  |
| 7B-32 | For each test, record: Extracted fields. | Not started |  |
| 7B-33 | For each test, record: Pages processed. | Not started |  |
| 7B-34 | For each test, record: Records extracted. | Not started |  |
| 7B-35 | For each test, record: Execution time. | Not started |  |
| 7B-36 | For each test, record: Expected result. | Not started |  |
| 7B-37 | For each test, record: Actual result. | Not started |  |
| 7B-38 | For each test, record: Pass or fail. | Not started |  |
| 7B-39 | For each test, record: Known limitations. | Not started |  |
| 7B-40 | Never claim a successful live test unless it actually occurred. | Not started |  |

## Milestone 7C: Performance benchmarking

Status: **Not started** (plan, line 1357)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7C-01 | Measure: Static HTTP extraction speed. | Not started |  |
| 7C-02 | Measure: Browser extraction speed. | Not started |  |
| 7C-03 | Measure: API extraction speed. | Not started |  |
| 7C-04 | Measure: File import performance. | Not started |  |
| 7C-05 | Measure: Memory consumption. | Not started |  |
| 7C-06 | Measure: CPU usage. | Not started |  |
| 7C-07 | Measure: Records collected per minute. | Not started |  |
| 7C-08 | Measure: Duplicate detection accuracy. | Not started |  |
| 7C-09 | Measure: Large dataset handling. | Not started |  |
| 7C-10 | Measure: Job recovery reliability. | Not started |  |
| 7C-11 | Compare Scrapy and Playwright under appropriate controlled conditions. | Not started |  |
| 7C-12 | Document the results. | Not started |  |

## Milestone 7D: Security review

Status: **Not started** (plan, line 1376)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7D-01 | Perform a comprehensive security audit. | Not started |  |
| 7D-02 | Review: Authentication. | Not started |  |
| 7D-03 | Review: Local application exposure. | Not started |  |
| 7D-04 | Review: SSRF. | Not started |  |
| 7D-05 | Review: URL validation. | Not started |  |
| 7D-06 | Review: Redirect handling. | Not started |  |
| 7D-07 | Review: Secret storage. | Not started |  |
| 7D-08 | Review: Session storage. | Not started |  |
| 7D-09 | Review: Log redaction. | Not started |  |
| 7D-10 | Review: File upload validation. | Not started |  |
| 7D-11 | Review: ZIP extraction. | Not started |  |
| 7D-12 | Review: XML processing. | Not started |  |
| 7D-13 | Review: SQL injection. | Not started |  |
| 7D-14 | Review: XSS. | Not started |  |
| 7D-15 | Review: CSRF where applicable. | Not started |  |
| 7D-16 | Review: Spreadsheet formula injection. | Not started |  |
| 7D-17 | Review: AI prompt injection. | Not started |  |
| 7D-18 | Review: Dependency vulnerabilities. | Not started |  |
| 7D-19 | Review: Resource exhaustion. | Not started |  |
| 7D-20 | Review: Browser process cleanup. | Not started |  |
| 7D-21 | Bind the local application to localhost by default. | Not started |  |
| 7D-22 | Do not expose the dashboard publicly without appropriate authentication and security controls. | Not started |  |
| 7D-23 | Ensure GitHub excludes: .env files. | Not started |  |
| 7D-24 | Ensure GitHub excludes: API keys. | Not started |  |
| 7D-25 | Ensure GitHub excludes: Proxy credentials. | Not started |  |
| 7D-26 | Ensure GitHub excludes: Browser session files. | Not started |  |
| 7D-27 | Ensure GitHub excludes: Authentication tokens. | Not started |  |
| 7D-28 | Ensure GitHub excludes: Private datasets. | Not started |  |
| 7D-29 | Ensure GitHub excludes: Sensitive databases. | Not started |  |
| 7D-30 | Ensure GitHub excludes: Virtual environments. | Not started |  |
| 7D-31 | Ensure GitHub excludes: Sensitive logs. | Not started |  |
| 7D-32 | Update .gitignore and .env.example. | Not started |  |

## Milestone 7E: Graduation project documentation

Status: **Not started** (plan, line 1420)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7E-01 | Create or update: README.md | Not started |  |
| 7E-02 | Create or update: ARCHITECTURE.md | Not started |  |
| 7E-03 | Create or update: INSTALLATION.md | Not started |  |
| 7E-04 | Create or update: USER_GUIDE.md | Not started |  |
| 7E-05 | Create or update: API_DOCUMENTATION.md | Not started |  |
| 7E-06 | Create or update: SECURITY.md | Not started |  |
| 7E-07 | Create or update: TEST_REPORT.md | Not started |  |
| 7E-08 | Create or update: DATABASE_SCHEMA.md | Not started |  |
| 7E-09 | Create or update: LIMITATIONS.md | Not started |  |
| 7E-10 | Create or update: CHANGELOG.md | Not started |  |
| 7E-11 | Create or update: PROGRESS.md | Not started |  |
| 7E-12 | Include: Project introduction. | Not started |  |
| 7E-13 | Include: Problem statement. | Not started |  |
| 7E-14 | Include: Project objectives. | Not started |  |
| 7E-15 | Include: Project scope. | Not started |  |
| 7E-16 | Include: Functional requirements. | Not started |  |
| 7E-17 | Include: Non-functional requirements. | Not started |  |
| 7E-18 | Include: System architecture. | Not started |  |
| 7E-19 | Include: Use case diagrams. | Not started |  |
| 7E-20 | Include: Entity relationship diagram. | Not started |  |
| 7E-21 | Include: Sequence diagrams. | Not started |  |
| 7E-22 | Include: Activity diagrams. | Not started |  |
| 7E-23 | Include: Component diagrams. | Not started |  |
| 7E-24 | Include: Data flow diagrams. | Not started |  |
| 7E-25 | Include: Database design. | Not started |  |
| 7E-26 | Include: Technology justification. | Not started |  |
| 7E-27 | Include: Security considerations. | Not started |  |
| 7E-28 | Include: Testing methodology. | Not started |  |
| 7E-29 | Include: Performance evaluation. | Not started |  |
| 7E-30 | Include: Ethical and legal considerations. | Not started |  |
| 7E-31 | Include: Known limitations. | Not started |  |
| 7E-32 | Include: Future improvements. | Not started |  |
| 7E-33 | Use Mermaid diagrams where appropriate. | Not started |  |
| 7E-34 | Explain the code and architecture clearly enough that I can understand and defend the project in front of university examiners. | Not started |  |

## Milestone 7F: Installation and deployment

Status: **Not started** (plan, line 1464)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7F-01 | Preserve the simple Windows startup experience. | Not started |  |
| 7F-02 | Users should be able to: 1. Clone or download the project. | Not started |  |
| 7F-03 | Users should be able to: 2. Double-click start.bat. | Not started |  |
| 7F-04 | Users should be able to: 3. Install required dependencies automatically. | Not started |  |
| 7F-05 | Users should be able to: 4. Install Playwright browser dependencies. | Not started |  |
| 7F-06 | Users should be able to: 5. Start the application. | Not started |  |
| 7F-07 | Users should be able to: 6. Open the dashboard automatically. | Not started |  |
| 7F-08 | Provide: Windows installation. | Not started |  |
| 7F-09 | Provide: Linux installation. | Not started |  |
| 7F-10 | Provide: macOS installation. | Not started |  |
| 7F-11 | Provide: Optional Docker deployment. | Not started |  |
| 7F-12 | Provide: Dependency version management. | Not started |  |
| 7F-13 | Provide: Database migrations. | Not started |  |
| 7F-14 | Provide: Troubleshooting instructions. | Not started |  |
| 7F-15 | Provide: Backup and restore instructions. | Not started |  |
| 7F-16 | Provide: Secure settings configuration. | Not started |  |
| 7F-17 | Test Windows installation on the actual local environment where available. | Not started |  |
| 7F-18 | Do not claim other operating systems were tested unless they were. | Not started |  |

## Milestone 7G: Independent Codex review

Status: **Not started** (plan, line 1493)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7G-01 | Prepare the project for an independent code review. | Not started |  |
| 7G-02 | Create REVIEW_GUIDE.md containing: Project architecture. | Not started |  |
| 7G-03 | Create REVIEW_GUIDE.md containing: Important source files. | Not started |  |
| 7G-04 | Create REVIEW_GUIDE.md containing: Recent modifications. | Not started |  |
| 7G-05 | Create REVIEW_GUIDE.md containing: Test commands. | Not started |  |
| 7G-06 | Create REVIEW_GUIDE.md containing: Known security concerns. | Not started |  |
| 7G-07 | Create REVIEW_GUIDE.md containing: Known limitations. | Not started |  |
| 7G-08 | Create REVIEW_GUIDE.md containing: Areas requiring independent verification. | Not started |  |
| 7G-09 | Do not assume that you can directly access or control Codex. | Not started |  |
| 7G-10 | Fix confirmed issues identified during the independent review. | Not started |  |

## Milestone 7H: Final release

Status: **Not started** (plan, line 1515)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7H-01 | Prepare the final version of ScrapeDesk 2.0. | Not started |  |
| 7H-02 | Include: Complete source code. | Not started |  |
| 7H-03 | Include: Working application. | Not started |  |
| 7H-04 | Include: Database migrations. | Not started |  |
| 7H-05 | Include: Automated tests. | Not started |  |
| 7H-06 | Include: Real-world test report. | Not started |  |
| 7H-07 | Include: Security report. | Not started |  |
| 7H-08 | Include: Installation scripts. | Not started |  |
| 7H-09 | Include: User guide. | Not started |  |
| 7H-10 | Include: Graduation documentation. | Not started |  |
| 7H-11 | Include: Example scraper configurations. | Not started |  |
| 7H-12 | Include: Demo workflows. | Not started |  |
| 7H-13 | Include: Screenshots of actual functionality. | Not started |  |
| 7H-14 | Verify that no secrets or private datasets will be committed. | Not started |  |
| 7H-15 | Prepare a release commit and version tag. | Not started |  |
| 7H-16 | Do not push or publish the release until I approve it. | Not started |  |
# Requirements added by the Full Development Authorization (2026-12-17)

## A - Requirements from the authorization message

Status: **In progress** (these are not in `DEVELOPMENT_PLAN.md`)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| A-01 | Fast mode verifies HTTPS certificates by default | Tested | app/tls.py, tests/test_tls.py (35); Linux with local certificates; the Windows certificate store is in the PC test guide |
| A-02 | No switch to accept a broken certificate, SSRF protection, secret encryption and log redaction are never weakened to make a site work | Tested | test_tls, test_netguard, test_redact |
| A-03 | Browser mode: HTTPS response-size limit investigated and handled | Tested | app/engine/browsercap.py, test_browser_cap (10); the limit is now per response, through the browser's DevTools |
| A-04 | Rate limits: obey Retry-After, slow down, bounded backoff, then stop with a plain message | Tested | app/engine/ratelimit.py, test_ratelimit, test_api_e2e |
| A-05 | A login or request body is never sent to another website after a redirect | Tested | test_api_e2e (POST and GET redirects) |
| A-06 | Echoed logins are hidden in every sample shown on screen | Tested | redact.hide_known; test_api_e2e, test_api_ui |
| A-07 | Optional paid services are listed with setup steps in SERVICE_SETUP.md | Not started | free alternatives and verified prices; written in Phase 5 |
| A-08 | CHECKLIST.md lists every requirement of DEVELOPMENT_PLAN.md with a status | In progress | this file; scripts/checklist.py keeps it up to date |
| A-09 | PROGRESS.md and CHANGELOG.md are updated at every milestone | In progress | every milestone |
| A-10 | A meaningful local commit after every milestone; nothing is pushed or merged to main | In progress | every milestone |
| A-11 | Targeted tests while working, the full suite at milestone boundaries | In progress | process rule |
| A-12 | Tests that only the PC can run are written down as exact steps (PC_TEST_GUIDE.md) | In progress | started with 2A+/2E |
| A-13 | No fake buttons, fake metrics or placeholder features | In progress | checked at every milestone and in 6B/6C |
| A-14 | No secrets, session files, private datasets or sensitive logs in Git | Implemented | .gitignore and .env.example are hardened; 7D audits it again |
| A-15 | Final delivery report with every item listed in the authorization message | Not started | 7H |
| A-16 | Phase 6 and 7 deliverables (REVIEW_GUIDE.md, graduation documents) are written | Not started | 6 and 7 |
