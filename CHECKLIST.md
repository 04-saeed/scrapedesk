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
| 1B-01 | Document the existing: Backend architecture. | Tested | ARCHITECTURE.md, section 'Parts' (every module of app/ and app/engine/, grouped by job); test_docs.py::test_the_architecture_document_names_every_module_of_the_application |
| 1B-02 | Document the existing: Frontend architecture. | Implemented | ARCHITECTURE.md, section 'The dashboard' (one page, plain JavaScript files, routes table, text inserted as text); the menu is read from index.html by test_navigation.py |
| 1B-03 | Document the existing: Database structure. | Implemented | DATABASE_SCHEMA.md, section 'Local data model'; ARCHITECTURE.md, section 'Parts' (app/db.py, app/migrations.py) |
| 1B-04 | Document the existing: Scraping engines. | Implemented | ARCHITECTURE.md, section 'Parts' (Collecting: Fast, Browser, JSON / API, Data file) and section 'Design decisions' |
| 1B-05 | Document the existing: Job execution system. | Implemented | ARCHITECTURE.md, section 'What happens in a run' (with a sequence diagram); app/jobs.py and app/processes.py in section 'Parts' |
| 1B-06 | Document the existing: Scheduling system. | Implemented | ARCHITECTURE.md, section 'Parts' (app/jobs.py: the queue and the schedule); USER_GUIDE.md, section 'Schedule a collection' |
| 1B-07 | Document the existing: API routes. | Implemented | API_DOCUMENTATION.md (every route); ARCHITECTURE.md, section 'Parts' (app/main.py, app/models.py) |
| 1B-08 | Document the existing: Export system. | Implemented | ARCHITECTURE.md, section 'Parts' (After the run: app/export.py, app/delivery.py); USER_GUIDE.md, section 'More downloads' |
| 1B-09 | Document the existing: AI integration. | Implemented | ARCHITECTURE.md, section 'Parts' (app/engine/ai.py and assistant.py); SERVICE_SETUP.md; ARCHITECTURE.md, section 'Design decisions' ('Selectors, not AI, for every page') |
| 1B-10 | Document the existing: Proxy integration. | Implemented | ARCHITECTURE.md, section 'Parts' (app/engine/proxy.py, browserguard.py); SERVICE_SETUP.md, section 'Proxy settings' |
| 1B-11 | Document the existing: Security protections. | Implemented | ARCHITECTURE.md, section 'Security and ethics'; SECURITY.md, section 'Security audit of this build' |
| 1B-12 | Do not rewrite existing architecture unless necessary. | Implemented | The architecture was extended, not rewritten: one process per run, SQLite and the plain-JavaScript dashboard are as in version 1 (ARCHITECTURE.md, section 'Design decisions') |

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

Status: **Tested** (plan, line 232)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2B-01 | Implement multi-level website extraction. | Tested | test_details.py::test_two_levels_preview_worker_and_editor; test_end_to_end.py::test_deep_scraping_follows_detail_pages_and_merges_fields |
| 2B-02 | Support: Listing-page extraction. | Tested | test_end_to_end, test_engine |
| 2B-03 | Support: Detail-page link detection. | Tested | test_assistant.py::test_local_advice_in_browser; the wizard offers 'Use suggested detail link' when the links are distinct and on the same site |
| 2B-04 | Support: Individual detail-page extraction. | Tested | test_end_to_end::test_deep_scraping_follows_detail_pages_and_merges_fields |
| 2B-05 | Support: Separate listing and detail selectors. | Tested | item/detail field lists; test_spider |
| 2B-06 | Support: Multiple extraction levels. | Tested | test_details.py::test_two_levels_preview_worker_and_editor |
| 2B-07 | Support: Configurable crawl depth. | Tested | test_details.py::test_two_levels_preview_worker_and_editor; test_network_engine.py::test_deep_scraping_does_not_follow_a_detail_link_into_a_private_place; detail_depth 0 to 3, set in the wizard |
| 2B-08 | Support: URL normalization. | Tested | test_url_normalization.py::test_links_are_made_absolute; test_url_normalization.py::test_a_fragment_does_not_make_a_different_page; test_url_normalization.py::test_the_same_link_written_three_ways_is_fetched_once |
| 2B-09 | Support: Relative URL resolution. | Tested | test_engine::test_extract_rows_with_links_pairs_each_item_with_its_detail_link |
| 2B-10 | Support: URL deduplication. | Tested | test_spider::test_wants_detail_page_prevents_circular_and_duplicate_links |
| 2B-11 | Support: Circular-link prevention. | Tested | test_spider::test_wants_detail_page_prevents_circular_and_duplicate_links |
| 2B-12 | Support: Same-domain restrictions. | Tested | test_spider; detail pages are same-site only |
| 2B-13 | Support: Explicitly authorized external domains. | Tested | test_details.py::test_external_scope_is_exact_and_no_missing_field_erases_earlier_data; test_details.py::test_preview_does_not_follow_unapproved_links; test_details.py::test_redirect_scope_enforced_before_contact; test_details.py::test_invalid_permissions; detail_origins lists the other sites the person authorised |
| 2B-14 | Support: Maximum pages. | Tested | max_pages; test_end_to_end |
| 2B-15 | Support: Maximum records. | Tested | max_items; test_end_to_end |
| 2B-16 | Support: Maximum runtime. | Tested | test_runtime_limit.py::test_legacy_default_and_bounds; test_runtime_limit.py::test_dispatcher_stops_real_worker_at_deadline; max_runtime_seconds |
| 2B-17 | Support: Failed-page retry handling. | Tested | Scrapy retries; the listing row is kept if a detail page fails: test_spider |
| 2B-18 | Support: Merging listing and detail-page information. | Tested | test_spider::test_parse_detail_merges_fields_into_the_listing_row |
| 2B-19 | Allow users to configure fields such as: Business name. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Business name' read from the practice page /demo/places (not a live site) |
| 2B-20 | Allow users to configure fields such as: Public business phone number. | Tested | phone field type (phonenumbers): test_engine |
| 2B-21 | Allow users to configure fields such as: Public business email. | Tested | email field type: test_engine |
| 2B-22 | Allow users to configure fields such as: Website. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Website' read from the practice page /demo/places (not a live site) |
| 2B-23 | Allow users to configure fields such as: Address. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Address' read from the practice page /demo/places (not a live site) |
| 2B-24 | Allow users to configure fields such as: City. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'City' read from the practice page /demo/places (not a live site) |
| 2B-25 | Allow users to configure fields such as: State. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'State' read from the practice page /demo/places (not a live site) |
| 2B-26 | Allow users to configure fields such as: ZIP code. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'ZIP code' read from the practice page /demo/places (not a live site) |
| 2B-27 | Allow users to configure fields such as: Country. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Country' read from the practice page /demo/places (not a live site) |
| 2B-28 | Allow users to configure fields such as: Industry. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Industry' read from the practice page /demo/places (not a live site) |
| 2B-29 | Allow users to configure fields such as: Category. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Category' read from the practice page /demo/places (not a live site) |
| 2B-30 | Allow users to configure fields such as: Description. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Description' read from the practice page /demo/places (not a live site) |
| 2B-31 | Allow users to configure fields such as: Product name. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Product name' read from the practice page /demo/places (not a live site) |
| 2B-32 | Allow users to configure fields such as: Price. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Price' read from the practice page /demo/places (not a live site) |
| 2B-33 | Allow users to configure fields such as: Rating. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Rating' read from the practice page /demo/places (not a live site) |
| 2B-34 | Allow users to configure fields such as: Public business social links. | Tested | test_business_fields.py::test_every_business_column_can_be_collected; column 'Social link' read from the practice page /demo/places (not a live site) |
| 2B-35 | Allow users to configure fields such as: Source URL. | Tested | source_url is added to every row |
| 2B-36 | Allow users to configure fields such as: Extraction timestamp. | Tested | scraped_at is added to every row |
| 2B-37 | Never fabricate missing values. | Tested | test_business_fields.py::test_a_value_the_page_does_not_have_stays_empty; test_details.py::test_external_scope_is_exact_and_no_missing_field_erases_earlier_data; test_spider.py::test_parse_detail_falls_back_to_listing_row_on_a_failed_page |
| 2B-38 | Add a detail-page extraction configuration to the existing scraper wizard. | Tested | test_details.py::test_two_levels_preview_worker_and_editor |
| 2B-39 | Provide previews for listing and detail pages. | Tested | preview opens up to 3 detail pages: test_end_to_end |
| 2B-40 | Test and commit the milestone. | Tested | test_details.py; test_business_fields.py; test_url_normalization.py; all rows of 2B tested on Linux with local fixtures; nothing was run on Windows |

## Milestone 2C: Smart Mode

Status: **Tested** (plan, line 291)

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
| 2C-11 | Use for: Search forms. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_preview_matches_worker; Browser mode types into a search box and presses search (workflow steps fill/search) |
| 2C-12 | Use for: Dropdown menus. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_preview_matches_worker; workflow step select |
| 2C-13 | Use for: Filters. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_preview_matches_worker; fill/select then click Apply on the practice page |
| 2C-14 | Use for: Infinite scrolling. | Tested | infinite scroll and Load more: test_end_to_end |
| 2C-15 | Use for: Load More buttons. | Tested | infinite scroll and Load more: test_end_to_end |
| 2C-16 | Use for: REST APIs. | Tested | Linux only; an address that returns JSON is sent to the API engine: test_engine, test_smart_sources::test_reuse_first_response |
| 2C-17 | Use for: Authorized GraphQL APIs. | Tested | test_api_e2e.py::test_a_graphql_query_follows_its_cursor_inside_the_variables; test_api_requests.py::test_anything_that_could_change_data_is_refused; test_api_ui.py::test_a_graphql_query_can_be_sent_and_its_edges_listed; GraphQL queries run in API mode after the person confirms the POST; mutations are refused. Smart Mode does not guess a GraphQL endpoint, because that would need a POST |
| 2C-18 | Use for: JSON responses. | Tested | Linux only; test_engine, test_smart_sources |
| 2C-19 | Use for: JSON-LD. | Tested | Linux only; JSON-LD found in a page: test_smart_sources |
| 2C-20 | Use for: Embedded structured data. | Tested | Linux only; a list inside a script: test_smart_sources |
| 2C-21 | Use for: Official third-party APIs. | Tested | test_connectors.py::test_connector_drafts; test_api_spider.py::test_saved_rows_never_record_the_key_they_were_fetched_with; official APIs are used through the API connectors page and API mode |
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
| 2C-43 | Test and commit the milestone. | Tested | test_smart_sources.py; test_smart_files.py; test_workflow.py; all Smart Mode rows tested; see the rows above |

## Milestone 2D: Advanced pagination

Status: **Tested** (plan, line 365)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 2D-01 | Improve pagination support for: Next buttons. | Tested | test_end_to_end |
| 2D-02 | Improve pagination support for: Numbered pages. | Tested | test_end_to_end |
| 2D-03 | Improve pagination support for: Previous and next navigation. | Tested | the next link is followed; a previous link is never followed back |
| 2D-04 | Improve pagination support for: URL page parameters. | Tested | test_page_parameter.py::test_query_preserves_raw_filters; test_page_parameter.py::test_saved_parameter_browser_and_worker |
| 2D-05 | Improve pagination support for: Offset-based pagination. | Tested | test_page_parameter.py::test_a_step_moves_an_offset_by_that_many_records; test_page_parameter.py::test_an_offset_scraper_walks_a_site_with_no_next_link; test_api_spider.py::test_offsets_grow_by_the_page_size; HTML pages: page parameter with a step (new); APIs: offset pagination |
| 2D-06 | Improve pagination support for: Cursor-based API pagination. | Tested | cursor paging for APIs: test_api_spider, test_api_e2e |
| 2D-07 | Improve pagination support for: Load More buttons. | Tested | test_end_to_end |
| 2D-08 | Improve pagination support for: Infinite scrolling. | Tested | test_end_to_end |
| 2D-09 | Improve pagination support for: Dynamic JavaScript pagination. | Tested | test_button_pages.py::test_worker_preserves_replaced_rows; test_button_pages.py::test_only_suggest_unambiguous_paging_buttons; a JavaScript Next button is clicked in a real Chromium; Load more and scrolling are covered by end_to_end |
| 2D-10 | Implement: Automatic pagination detection. | Tested | next link, numbered pages and Load more are detected |
| 2D-11 | Implement: Manual pagination overrides. | Tested | next_selector |
| 2D-12 | Implement: Repeated-page detection. | Tested | repeated-page guard: test_spider |
| 2D-13 | Implement: Duplicate-record prevention. | Tested | duplicates are dropped per run |
| 2D-14 | Implement: Disabled-button detection. | Tested | test_button_pages.py::test_worker_preserves_replaced_rows; test_engine.py::test_disabled_pagination_controls; test_spider.py::test_load_more_stops_when_parent_becomes_disabled |
| 2D-15 | Implement: End-of-results detection. | Tested | no next link / empty page ends the run |
| 2D-16 | Implement: Configurable page limits. | Tested | max_pages |
| 2D-17 | Implement: Configurable record limits. | Tested | max_items |
| 2D-18 | Implement: Pagination progress reporting. | Tested | live page and item counters |
| 2D-19 | Prevent infinite loops and unnecessary requests. | Tested | repeated-page guard and limits |
| 2D-20 | Test and commit the milestone. | Tested | test_page_parameter.py; test_button_pages.py; test_spider.py; all rows of 2D tested on Linux with local fixtures |

## Milestone 2E: API and JSON extraction

Status: **Tested** (plan, line 395)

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
| 2E-29 | Test and commit the milestone. | Tested | test_api_e2e.py; test_api_spider.py; test_api_requests.py; test_api_ui.py; all rows of 2E tested; committed locally earlier |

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

Status: **In progress** (plan, line 484)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P2-01 | Users must be able to: Scrape static websites. | Tested | practice site; real sites were tried with version 1.0 only |
| P2-02 | Users must be able to: Scrape JavaScript-rendered websites. | Tested | practice site; real sites were tried with version 1.0 only |
| P2-03 | Users must be able to: Automatically choose an extraction engine. | Tested | test_smart_sources.py; test_smart_files.py; test_engine.py::test_smart_mode_switches_to_browser_for_a_js_shell; test_engine.py::test_smart_mode_recognises_json_and_downloadable_files; Smart Mode picks Fast, Browser, API or Data file |
| P2-04 | Users must be able to: Extract multiple result pages. | Tested | practice site |
| P2-05 | Users must be able to: Follow authorized detail-page links. | Tested | practice site |
| P2-06 | Users must be able to: Merge listing and detail data. | Tested | practice site |
| P2-07 | Users must be able to: Extract nested JSON. | Tested | practice site |
| P2-08 | Users must be able to: Use authorized REST APIs. | Tested | practice site |
| P2-09 | Users must be able to: Import CSV, Excel, ZIP and PDF datasets. | Tested | test_files_importer.py; test_api_files.py; test_files_ui.py; test_imports_ui.py; CSV, Excel, JSON, XML, ZIP and PDF; image OCR needs Tesseract, which was not run here |
| P2-10 | Users must be able to: Preview and export the extracted information. | Tested | preview and CSV/JSON/XLSX export |
| P2-11 | Stop after Phase 2 and provide a completion report. | Tested | Windows regression, live exercises and demonstration recorded in TEST_REPORT.md and FINAL_REPORT.md. Routine approval stops superseded by the continuation instructions. |

# Phase 3 - Browser automation and advanced website interaction

## Milestone 3A: Authorized login sessions

Status: **Implemented** (plan, line 507)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3A-01 | Implement persistent Playwright browser profiles. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked; test_profiles.py::test_profile_api_and_wizard; saved as encrypted, origin-bound cookie sessions, not as a whole browser folder, so less is stored |
| 3A-02 | Allow users to: Create a browser profile. | Tested | test_profiles.py::test_profile_api_and_wizard; test_profiles.py::test_manual_session_round_trip_with_synthetic_site |
| 3A-03 | Allow users to: Open a visible browser. | Tested | test_profiles.py::test_manual_session_round_trip_with_synthetic_site; a visible Chromium window opens for the person (synthetic site; no real login) |
| 3A-04 | Allow users to: Manually log in to an authorized website. | Tested | test_profiles.py::test_manual_session_round_trip_with_synthetic_site; the person types the login in the window; a synthetic site only, no real account was used |
| 3A-05 | Allow users to: Complete MFA themselves. | Implemented | ScrapeDesk never sees MFA codes: the person completes them in the window. Only a synthetic site was exercised, no real MFA flow |
| 3A-06 | Allow users to: Save the authenticated session locally. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked; test_profiles.py::test_manual_session_round_trip_with_synthetic_site |
| 3A-07 | Allow users to: Reuse the session for permitted extraction. | Tested | test_profiles.py::test_browser_installs_cookie_and_detects_sign_in; test_profiles.py::test_manual_session_round_trip_with_synthetic_site |
| 3A-08 | Allow users to: Delete saved sessions. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked; test_profiles.py::test_profile_api_and_wizard |
| 3A-09 | Allow users to: Reauthenticate when sessions expire. | Tested | test_profiles.py::test_status_and_reauthentication; test_session_labels.py::test_each_session_state_has_a_plain_name_and_an_explanation |
| 3A-10 | Support multiple profiles. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked |
| 3A-11 | Display session status: Active. | Tested | test_session_labels.py::test_each_session_state_has_a_plain_name_and_an_explanation; test_profiles.py::test_status_and_reauthentication |
| 3A-12 | Display session status: Expired. | Tested | test_session_labels.py::test_each_session_state_has_a_plain_name_and_an_explanation; test_profiles.py::test_cookie_expiry_and_missing_key_preserve_other_secrets |
| 3A-13 | Display session status: Authentication required. | Tested | test_session_labels.py::test_each_session_state_has_a_plain_name_and_an_explanation; test_profiles.py::test_browser_installs_cookie_and_detects_sign_in |
| 3A-14 | Display session status: Permission denied. | Tested | test_session_labels.py::test_each_session_state_has_a_plain_name_and_an_explanation; test_profiles.py::test_status_and_reauthentication |
| 3A-15 | Store session information securely. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked; test_vault.py::test_a_saved_value_is_encrypted_and_comes_back; test_vault.py::test_the_key_file_is_readable_by_this_user_only |
| 3A-16 | Never expose cookies, passwords or authentication tokens in exports, logs or GitHub. | Tested | test_profiles.py::test_security_checks_and_redaction; test_redact.py::test_things_that_look_like_secrets_are_hidden; test_advanced_exports.py::test_export_omits_credentials_and_private_request_details; test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out |
| 3A-17 | Authentication does not automatically grant permission to scrape a website. | Tested | test_profiles.py::test_security_checks_and_redaction; a signed-in scraper still has to obey robots.txt and cannot use the proxy or Fast mode |
| 3A-18 | Do not bypass paywalls, MFA or unauthorized access restrictions. | Tested | test_no_evasion.py::test_no_evasion_tooling_is_in_the_code_or_the_dependencies; test_profiles.py::test_session_proxy_rejects_other_hosts_and_plain_http; MFA, paywalls and challenges are left to the person; a session is only sent to the address it was saved for |

## Milestone 3B: CAPTCHA and restriction handling

Status: **Tested** (plan, line 539)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3B-01 | Detect: CAPTCHA challenges. | Tested | test_engine.py::test_challenge_pages_are_recognised; test_smart_sources.py::test_challenge_on_browser_probe_stops_before_scroll |
| 3B-02 | Detect: Cloudflare challenge pages. | Tested | test_engine.py::test_challenge_pages_are_recognised; test_smart_sources.py::test_challenge_on_browser_probe_stops_before_scroll; the 'Just a moment' page |
| 3B-03 | Detect: HTTP 401. | Tested | test_api_spider.py::test_a_401_names_the_login_to_check; test_api_requests.py::test_a_401_tells_which_login_to_check_and_never_repeats_secrets |
| 3B-04 | Detect: HTTP 403. | Tested | test_api_spider.py::test_a_403_explains_permissions; test_end_to_end.py::test_refusals_are_reported_as_blocked |
| 3B-05 | Detect: HTTP 429. | Tested | test_ratelimit.py::test_a_429_with_retry_after_waits_that_long_and_asks_again; test_api_spider.py::test_a_429_that_got_through_the_waiting_is_a_clear_message_and_not_a_block |
| 3B-06 | Detect: Login redirects. | Tested | test_profiles.py::test_browser_installs_cookie_and_detects_sign_in; test_profiles.py::test_status_and_reauthentication |
| 3B-07 | Detect: Expired sessions. | Tested | test_profiles.py::test_cookie_expiry_and_missing_key_preserve_other_secrets; test_profiles.py::test_status_and_reauthentication |
| 3B-08 | Detect: Rate limits. | Tested | test_ratelimit.py::test_a_429_without_a_header_backs_off_a_little_more_each_time; test_ratelimit.py::test_a_503_with_retry_after_is_handled_here_and_a_plain_503_is_left_to_the_normal_retry |
| 3B-09 | Detect: Access-denied pages. | Tested | test_end_to_end.py::test_refusals_are_reported_as_blocked; test_diagnostics.py::test_allowlisted_report |
| 3B-10 | Detect: robots.txt restrictions. | Tested | test_end_to_end.py::test_robots_txt_is_obeyed; test_diagnostics.py::test_restriction_download; test_tls.py::test_robots_txt_is_fetched_over_a_verified_connection_too |
| 3B-11 | Detect: Network failures. | Tested | test_end_to_end.py::test_unreachable_addresses_explain_why; test_diagnostics.py::test_allowlisted_report; test_network_engine.py::test_redirects_stop_after_the_limit |
| 3B-12 | When manual verification is required: 1. Pause the job. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; test_recovery.py::test_pause_resume_real_worker |
| 3B-13 | When manual verification is required: 2. Explain the reason. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; test_diagnostics.py::test_allowlisted_report |
| 3B-14 | When manual verification is required: 3. Open the visible browser where appropriate. | Tested | test_profiles.py::test_manual_session_round_trip_with_synthetic_site; test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; the run waits; the person signs in through the visible window (Browser sessions) and then resumes the run |
| 3B-15 | When manual verification is required: 4. Allow permitted manual verification. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; test_profiles.py::test_manual_session_round_trip_with_synthetic_site |
| 3B-16 | When manual verification is required: 5. Resume only when authorized. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; resuming needs a ticked confirmation and a verified session |
| 3B-17 | When manual verification is required: 6. Stop safely if access remains restricted. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; a second challenge after verification ends the run |
| 3B-18 | For rate limits: Respect Retry-After headers. | Tested | test_ratelimit.py::test_retry_after_in_seconds; test_ratelimit.py::test_retry_after_as_a_date; test_ratelimit.py::test_a_429_with_retry_after_waits_that_long_and_asks_again |
| 3B-19 | For rate limits: Reduce concurrency. | Tested | test_ratelimit.py::test_the_site_is_asked_for_less_from_then_on |
| 3B-20 | For rate limits: Increase delays. | Tested | test_ratelimit.py::test_malformed_delay_preserves_longer_slot_delay; test_ratelimit.py::test_the_site_is_asked_for_less_from_then_on |
| 3B-21 | For rate limits: Apply bounded exponential backoff. | Tested | test_ratelimit.py::test_the_wait_without_a_header_grows_but_has_a_ceiling; test_ratelimit.py::test_a_429_without_a_header_backs_off_a_little_more_each_time |
| 3B-22 | For rate limits: Stop repeated unsuccessful requests. | Tested | test_ratelimit.py::test_after_the_allowed_number_of_tries_the_response_is_passed_on_with_a_clear_reason; test_ratelimit.py::test_extreme_retry_after_stops_without_retry; test_ratelimit.py::test_a_site_that_asks_for_more_than_the_longest_wait_is_not_waited_for |
| 3B-23 | For restricted websites: Explain why extraction stopped. | Tested | test_diagnostics.py::test_allowlisted_report; test_diagnostics.py::test_restriction_download; test_end_to_end.py::test_refusals_are_reported_as_blocked |
| 3B-24 | For restricted websites: Recommend an official API. | Tested | test_diagnostics.py::test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source; test_diagnostics.py::test_restriction_download; the advice names the publisher's official API |
| 3B-25 | For restricted websites: Recommend an authorized dataset. | Tested | test_diagnostics.py::test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source; test_diagnostics.py::test_a_run_pointed_at_a_page_of_downloads_says_so_and_the_report_hides_the_address; the advice names authorised datasets and downloadable files |
| 3B-26 | For restricted websites: Recommend an alternative source. | Tested | test_diagnostics.py::test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source; the advice names another authorized source of the same information |
| 3B-27 | Do not implement automated CAPTCHA bypass, fingerprint spoofing or proxy rotation intended to evade access restrictions. | Tested | test_no_evasion.py::test_no_evasion_tooling_is_in_the_code_or_the_dependencies; test_no_evasion.py::test_the_browser_is_started_as_it_is_without_hiding_that_it_is_automated; test_no_evasion.py::test_a_challenge_stops_the_run_instead_of_being_answered; test_smart_sources.py::test_challenge_on_browser_probe_stops_before_scroll |

## Milestone 3C: Visual point-and-click selector

Status: **Tested** (plan, line 581)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3C-01 | Build a visual extraction interface. | Tested | test_picker.py::test_pick_field_and_preview_in_chromium; test_picker.py::test_a_phone_number_clicked_on_the_business_page_is_added_as_a_phone_column |
| 3C-02 | Allow users to select website elements without writing CSS selectors. | Tested | test_picker.py::test_pick_field_and_preview_in_chromium; test_picker.py::test_a_phone_number_clicked_on_the_business_page_is_added_as_a_phone_column |
| 3C-03 | Users should be able to click: Text. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; test_picker.py::test_equivalent_selectors_and_safe_samples |
| 3C-04 | Users should be able to click: Business names. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; a business name is a text value of the card (practice page /demo/places) |
| 3C-05 | Users should be able to click: Prices. | Tested | test_picker.py::test_pick_field_and_preview_in_chromium; test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked |
| 3C-06 | Users should be able to click: Phone numbers. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; test_picker.py::test_equivalent_selectors_and_safe_samples |
| 3C-07 | Users should be able to click: Email addresses. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; test_picker.py::test_equivalent_selectors_and_safe_samples |
| 3C-08 | Users should be able to click: Images. | Tested | test_picker.py::test_equivalent_selectors_and_safe_samples; image address values |
| 3C-09 | Users should be able to click: Links. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; test_picker.py::test_equivalent_selectors_and_safe_samples |
| 3C-10 | Users should be able to click: Entire listing cards. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked; test_picker.py::test_table_sample_and_bounds; the 'Whole item' choice |
| 3C-11 | Users should be able to click: Table cells. | Tested | test_picker.py::test_table_sample_and_bounds; table cells such as ./td[2] |
| 3C-12 | Users should be able to click: Repeated elements. | Tested | test_picker.py::test_pick_field_and_preview_in_chromium; test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview |
| 3C-13 | Display: Selector. | Tested | test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview; test_picker.py::test_pick_field_and_preview_in_chromium |
| 3C-14 | Display: Matching element count. | Tested | test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview |
| 3C-15 | Display: Example values. | Tested | test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview |
| 3C-16 | Display: Field name. | Tested | test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview; test_picker.py::test_a_phone_number_clicked_on_the_business_page_is_added_as_a_phone_column |
| 3C-17 | Display: Extraction type. | Tested | test_picker.py::test_the_picker_offers_the_kind_of_value_that_was_clicked |
| 3C-18 | Display: Data preview. | Tested | test_picker.py::test_pick_field_and_preview_in_chromium; test_picker.py::test_a_phone_number_clicked_on_the_business_page_is_added_as_a_phone_column |
| 3C-19 | Support manual selector editing. | Tested | test_picker.py::test_the_picker_shows_the_count_the_examples_the_selector_the_type_and_the_preview; test_picker.py::test_pick_field_and_preview_in_chromium; the selector can be edited by hand, and an edited selector is not claimed to match |
| 3C-20 | Provide a controlled browser or screenshot-based interface where direct website embedding is unavailable. | Tested | test_picker.py::test_equivalent_selectors_and_safe_samples; test_picker.py::test_table_sample_and_bounds; a sample drawn from the page (not a live frame of the site) is shown when embedding is not possible; scripts, hidden text and form values are left out |

## Milestone 3D: Visual workflow builder

Status: **Tested** (plan, line 617)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3D-01 | Create a visual scraping workflow builder. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings |
| 3D-02 | Support steps such as: Open URL. | Tested | test_workflow.py::test_preview_matches_worker; test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; the page address is the first stage; steps run after it opens |
| 3D-03 | Support steps such as: Wait for page. | Tested | test_workflow.py::test_wait_clear_and_form_overrides; step 'Wait for page load' |
| 3D-04 | Support steps such as: Wait for element. | Tested | test_workflow.py::test_direct_workflow_and_picker; step 'Wait for element' |
| 3D-05 | Support steps such as: Enter search text. | Tested | test_workflow.py::test_direct_workflow_and_picker; step 'Enter search text' |
| 3D-06 | Support steps such as: Select dropdown. | Tested | test_workflow.py::test_direct_workflow_and_picker; step 'Select option' |
| 3D-07 | Support steps such as: Apply filter. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_wait_clear_and_form_overrides; steps 'Check filter', 'Clear checkbox filter' and select |
| 3D-08 | Support steps such as: Click button. | Tested | test_workflow.py::test_direct_workflow_and_picker; step 'Click button' |
| 3D-09 | Support steps such as: Submit search. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_refuse_password_and_mutating_form; step 'Submit search'; forms that would change data are refused |
| 3D-10 | Support steps such as: Extract listings. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes; extraction is its own stage after the steps |
| 3D-11 | Support steps such as: Follow detail links. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_details.py::test_two_levels_preview_worker_and_editor |
| 3D-12 | Support steps such as: Extract details. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_details.py::test_two_levels_preview_worker_and_editor |
| 3D-13 | Support steps such as: Navigate to next page. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_button_pages.py::test_worker_preserves_replaced_rows; test_page_parameter.py::test_an_offset_scraper_walks_a_site_with_no_next_link |
| 3D-14 | Support steps such as: Scroll. | Tested | test_workflow.py::test_a_scroll_step_loads_the_next_part_of_an_endless_list; test_end_to_end.py::test_browser_mode_scrolls_an_infinite_list; the Scroll step (fixed in this session: it now waits for the list) and the scroll setting |
| 3D-15 | Support steps such as: Download dataset. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_files_worker.py; test_imports_ui.py; a dataset is downloaded and read by Data file mode, not by a browser step |
| 3D-16 | Support steps such as: Transform data. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_clean.py::test_copy_and_download_in_browser; the Clean tab of a run |
| 3D-17 | Support steps such as: Export results. | Tested | test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; test_advanced_exports.py::test_filtered_download_in_chromium; test_workspaces.py::test_workspace_browser |
| 3D-18 | Allow users to: Add steps. | Tested | test_workflow.py::test_copy_edit_and_test_prefix; test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings |
| 3D-19 | Allow users to: Remove steps. | Tested | test_workflow.py::test_copy_edit_and_test_prefix; test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings |
| 3D-20 | Allow users to: Reorder steps. | Tested | test_workflow.py::test_copy_edit_and_test_prefix; Move up and Move down |
| 3D-21 | Allow users to: Edit steps. | Tested | test_workflow.py::test_copy_edit_and_test_prefix |
| 3D-22 | Allow users to: Test individual steps. | Tested | test_workflow.py::test_copy_edit_and_test_prefix; test_workflow.py::test_preview_matches_worker; 'Test through step N' |
| 3D-23 | Allow users to: Save reusable workflows. | Tested | test_workflow.py::test_direct_workflow_and_picker; test_workflow.py::test_copy_edit_and_test_prefix; a workflow is saved with its scraper |
| 3D-24 | Allow users to: Duplicate workflows. | Tested | test_duplicate.py::test_copy_public_rules_without_secret_slots; test_workflow.py::test_copy_edit_and_test_prefix |
| 3D-25 | Do not allow unrestricted code execution through workflow definitions. | Tested | test_workflow.py::test_invalid_steps; test_workflow.py::test_refuse_password_and_mutating_form; test_workflow.py::test_consent_and_size; a fixed list of actions with selectors and values; no code field |

## Milestone 3E: Browser performance

Status: **Implemented** (plan, line 652)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 3E-01 | Implement: Headless and visible browser modes. | Tested | test_browser_options.py::test_real_worker_resources_and_saved_options; test_browser_options.py::test_browser_bounds |
| 3E-02 | Implement: Optional image blocking. | Tested | test_browser_options.py::test_real_worker_resources_and_saved_options; images |
| 3E-03 | Implement: Optional video blocking. | Tested | test_browser_options.py::test_real_worker_resources_and_saved_options; media |
| 3E-04 | Implement: Optional font blocking. | Tested | test_browser_options.py::test_real_worker_resources_and_saved_options; fonts |
| 3E-05 | Implement: Configurable page timeouts. | Tested | test_browser_options.py::test_browser_bounds; test_browser_options.py::test_real_worker_resources_and_saved_options |
| 3E-06 | Implement: Browser context reuse. | Implemented | scrapy-playwright keeps one browser context for a run and a signed-in run uses its own; no dedicated test |
| 3E-07 | Implement: Proper browser cleanup. | Tested | test_process_cleanup.py::test_stopping_a_browser_run_leaves_no_browser_behind; test_process_cleanup.py::test_a_force_killed_app_leaves_no_browser_after_the_next_start |
| 3E-08 | Implement: Resource usage monitoring. | Tested | test_meter.py::test_worker_stats_and_browser; test_browser_options.py::test_real_worker_resources_and_saved_options; test_browser_cap.py::test_a_response_that_keeps_growing_past_the_limit_stops_the_page |
| 3E-09 | Implement: Configurable concurrency. | Tested | test_browser_options.py::test_browser_bounds; test_browser_options.py::test_real_worker_resources_and_saved_options; 1 or 2 pages at once, to keep the PC responsive |
| 3E-10 | Do not block resources required for successful extraction. | Tested | test_browser_options.py::test_options_cannot_disable_network_checks; test_browser_options.py::test_real_worker_resources_and_saved_options; test_end_to_end.py::test_browser_mode_clicks_load_more; only pictures, media and fonts are skipped by default and each can be turned off; network checks cannot be turned off |

## P3 - Phase 3 acceptance criteria

Status: **In progress** (plan, line 668)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P3-01 | Users can interact with authorized dynamic websites, reuse permitted login sessions, visually select fields, configure browser workflows and understand access-related failures. | In progress | Controlled Windows browser and session tests and live public JavaScript passed. Real authenticated login still requires a permitted account. |
| P3-02 | Test all features and stop for approval. | In progress | Controlled Windows browser and session tests and live public JavaScript passed. Real authenticated login still requires a permitted account. |

# Phase 4 - Data management and job reliability

## Milestone 4A: Data cleaning

Status: **Tested** (plan, line 678)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4A-01 | Implement: Duplicate removal. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; distinct rows |
| 4A-02 | Implement: Empty-row removal. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; skip empty rows |
| 4A-03 | Implement: Whitespace normalization. | Tested | test_clean.py::test_conversions; 'space' and 'normalize' |
| 4A-04 | Implement: Text normalization. | Tested | test_clean.py::test_conversions; normalize, lower and upper case |
| 4A-05 | Implement: Phone number formatting. | Tested | test_clean.py::test_conversions; test_clean.py::test_invalid_values_are_counted_and_preserved |
| 4A-06 | Implement: Email syntax validation. | Tested | test_clean.py::test_conversions; test_clean.py::test_invalid_values_are_counted_and_preserved |
| 4A-07 | Implement: URL normalization. | Tested | test_clean.py::test_conversions; scheme and host lower-cased, default port and fragment removed |
| 4A-08 | Implement: Date formatting. | Tested | test_clean.py::test_conversions; test_clean.py::test_invalid_values_are_counted_and_preserved |
| 4A-09 | Implement: Currency formatting. | Tested | test_clean.py::test_conversions |
| 4A-10 | Implement: Numeric conversion. | Tested | test_clean.py::test_conversions; test_clean.py::test_invalid_values_are_counted_and_preserved |
| 4A-11 | Implement: Column renaming. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_clean.py::test_copy_and_download_in_browser |
| 4A-12 | Implement: Column splitting. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort |
| 4A-13 | Implement: Column merging. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort |
| 4A-14 | Implement: Search. | Tested | test_clean.py::test_copy_and_download_in_browser; test_explorer.py::test_key_binding_sort_and_stream |
| 4A-15 | Implement: Filtering. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_explorer.py::test_completeness_matches_missing_filter_and_selection |
| 4A-16 | Implement: Sorting. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_explorer.py::test_numeric_sort_compares_the_number_in_a_cell_and_text_sort_is_unchanged |
| 4A-17 | Implement: Missing-value handling. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; fill value for a missing part; empty rows can be skipped |
| 4A-18 | Implement: Custom field mapping. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_clean.py::test_copy_and_download_in_browser |
| 4A-19 | Allow users to preview transformations. | Tested | test_clean.py::test_copy_and_download_in_browser; the download stays disabled until the preview has been made |
| 4A-20 | Preserve the original extracted dataset. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_clean.py::test_copy_and_download_in_browser; cleaning works on a copy; the run's own rows are unchanged |
| 4A-21 | Include source URLs and extraction timestamps. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_clean.py::test_copy_and_download_in_browser; source_url and scraped_at travel with every cleaned row |

## Milestone 4B: Business data workspace

Status: **Tested** (plan, line 707)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4B-01 | Create a specialized workspace for authorized business research and lead generation. | Tested | test_workspaces.py::test_workspace_browser; test_workspaces.py::test_business_scores_and_merge; test_workspace_files.py |
| 4B-02 | Support fields such as: Business name. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: name |
| 4B-03 | Support fields such as: Industry. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: industry |
| 4B-04 | Support fields such as: Category. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: category |
| 4B-05 | Support fields such as: Public business phone. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: phone |
| 4B-06 | Support fields such as: Public business email. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: email |
| 4B-07 | Support fields such as: Website. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: website |
| 4B-08 | Support fields such as: Business address. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: address |
| 4B-09 | Support fields such as: City. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: city |
| 4B-10 | Support fields such as: State. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: state |
| 4B-11 | Support fields such as: ZIP code. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: ZIP code |
| 4B-12 | Support fields such as: Country. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: country |
| 4B-13 | Support fields such as: Public business social links. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source; business workspace column: social links |
| 4B-14 | Support fields such as: Source URL. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source |
| 4B-15 | Provide filters for: Country. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: country |
| 4B-16 | Provide filters for: State. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: state |
| 4B-17 | Provide filters for: City. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: city |
| 4B-18 | Provide filters for: ZIP code. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: ZIP code |
| 4B-19 | Provide filters for: Industry. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: industry |
| 4B-20 | Provide filters for: Category. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspaces.py::test_workspace_browser; filter: category |
| 4B-21 | Provide filters for: Website availability. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview; filter: website availability |
| 4B-22 | Provide filters for: Phone availability. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview; filter: phone availability |
| 4B-23 | Provide filters for: Email availability. | Tested | test_workspaces.py::test_business_scores_and_merge; test_crm_export.py::test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview; filter: email availability |
| 4B-24 | Include: Contact completeness score. | Tested | test_workspaces.py::test_business_scores_and_merge; contact completeness: 25 points for each of phone, email, website, address |
| 4B-25 | Include: Data quality score. | Tested | test_workspaces.py::test_business_scores_and_merge; data quality score |
| 4B-26 | Include: Duplicate detection. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspace_files.py::test_the_same_dataset_from_a_csv_and_from_a_zip_is_merged_without_repeats |
| 4B-27 | Include: Source attribution. | Tested | test_workspaces.py::test_source_and_preview_pages; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source |
| 4B-28 | Include: Dataset merging. | Tested | test_workspaces.py::test_business_scores_and_merge; test_workspace_files.py::test_the_same_dataset_from_a_csv_and_from_a_zip_is_merged_without_repeats |
| 4B-29 | Include: CRM-compatible export. | Tested | test_crm_export.py; test_workspaces.py::test_business_records_download_under_hubspot_column_names_from_the_screen; generic CRM columns and HubSpot company property names (checked against HubSpot's help page); no import into a CRM was performed; Salesforce is not offered because its field names could not be verified |
| 4B-30 | Include: Suppression-list import. | Tested | test_crm_export.py::test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview; test_workspaces.py::test_property_scope_and_attribution |
| 4B-31 | Do not generate guessed emails or phone numbers. | Tested | test_business_fields.py::test_a_value_the_page_does_not_have_stays_empty; nothing is guessed or constructed; the workspace only reads what a page published |
| 4B-32 | Do not collect sensitive personal information or private contact details. | Tested | test_workspaces.py::test_property_scope_and_attribution; test_workspace_files.py::test_the_owner_column_of_an_imported_file_cannot_enter_property_data; owner columns are refused for property data; business data takes only public business fields |

## Milestone 4C: Property dataset workspace

Status: **Tested** (plan, line 753)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4C-01 | Support authorized public property datasets. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution |
| 4C-02 | Potential fields, where permitted: Property address. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: address |
| 4C-03 | Potential fields, where permitted: Property type. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: type |
| 4C-04 | Potential fields, where permitted: Parcel identifier. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: parcel |
| 4C-05 | Potential fields, where permitted: County. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: county |
| 4C-06 | Potential fields, where permitted: State. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: state |
| 4C-07 | Potential fields, where permitted: ZIP code. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: ZIP code |
| 4C-08 | Potential fields, where permitted: Assessed property value. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: assessed value |
| 4C-09 | Potential fields, where permitted: Property classification. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: classification |
| 4C-10 | Potential fields, where permitted: Other authorized public fields. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_workspaces.py::test_property_scope_and_attribution; property field: other public fields |
| 4C-11 | Support: Government dataset imports. | Tested | test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records; test_files_importer.py |
| 4C-12 | Support: CSV and ZIP processing. | Tested | test_workspace_files.py::test_the_same_dataset_from_a_csv_and_from_a_zip_is_merged_without_repeats; test_files_safezip.py |
| 4C-13 | Support: Geographic filters. | Tested | test_workspaces.py::test_property_scope_and_attribution; test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records |
| 4C-14 | Support: Property-type filters. | Tested | test_workspaces.py::test_property_scope_and_attribution; test_workspace_files.py::test_an_imported_csv_is_offered_as_a_source_and_filtered_into_property_records |
| 4C-15 | Support: Dataset merging. | Tested | test_workspace_files.py::test_the_same_dataset_from_a_csv_and_from_a_zip_is_merged_without_repeats; test_workspaces.py::test_business_scores_and_merge |
| 4C-16 | Support: Source attribution. | Tested | test_workspaces.py::test_property_scope_and_attribution; test_workspaces.py::test_source_and_preview_pages |
| 4C-17 | Support: Export. | Tested | test_workspace_files.py::test_property_records_from_an_imported_file_download_as_csv; test_workspaces.py::test_workspace_browser |
| 4C-18 | Respect applicable privacy, commercial-use and retention requirements. | Tested | test_workspaces.py::test_property_scope_and_attribution; records carry their source and are only the columns the person maps; retention is the person's, and LIMITATIONS.md says so |
| 4C-19 | Do not enrich property records with private personal contact information. | Tested | test_workspace_files.py::test_the_owner_column_of_an_imported_file_cannot_enter_property_data; test_workspaces.py::test_property_data_has_no_crm_choice; test_workspaces.py::test_property_scope_and_attribution |

## Milestone 4D: Job management

Status: **Tested** (plan, line 783)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4D-01 | Implement a reliable background job system. | Tested | test_recovery.py; test_run_integrity.py; test_recovery_order.py; test_process_cleanup.py; queue, pause, resume, stop, retry and restart recovery are covered; the job system is the app's own Dispatcher over SQLite |
| 4D-02 | Job statuses: Queued. | Tested | test_end_to_end.py::test_a_queued_run_of_a_deleted_scraper_never_starts; test_recovery.py::test_cancel_paused_and_ignore_stale_completion; status 'queued' (shown as 'Waiting') |
| 4D-03 | Job statuses: Running. | Tested | test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes; test_recovery.py::test_pause_resume_real_worker; status 'running' |
| 4D-04 | Job statuses: Paused. | Tested | test_recovery.py::test_pause_resume_real_worker; test_recovery.py::test_run_controls_in_chromium; status 'paused' |
| 4D-05 | Job statuses: Waiting for authentication. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; test_profiles.py::test_status_and_reauthentication; test_diagnostics.py; status 'waiting_auth' (shown as 'Sign-in required') is set when a saved session has expired |
| 4D-06 | Job statuses: Waiting for manual verification. | Tested | test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; status 'waiting_verification' (shown as 'Manual verification required'); ScrapeDesk never solves a challenge itself |
| 4D-07 | Job statuses: Completed. | Tested | test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes; test_recovery_order.py::test_a_crawl_that_ends_by_itself_is_still_recorded_as_completed; status 'completed' (shown as 'Done') |
| 4D-08 | Job statuses: Partially completed. | Tested | test_files_worker.py; test_browser_view.py; test_recovery.py::test_interrupted_page_retains_atomic_checkpoint; status 'partial' (shown as 'Partially completed'): rows were saved and then a problem stopped the run |
| 4D-09 | Job statuses: Failed. | Tested | test_end_to_end.py::test_wrong_selector_explains_the_problem; test_end_to_end.py::test_unreachable_addresses_explain_why; status 'failed' |
| 4D-10 | Job statuses: Cancelled. | Tested | test_end_to_end.py::test_stopping_a_run; test_recovery.py::test_cancel_paused_and_ignore_stale_completion; the app calls this status 'stopped' (button 'Stop'); a run stopped from a pause stays stopped |
| 4D-11 | Allow users to: Start jobs. | Tested | test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes; test_recovery.py::test_run_controls_in_chromium |
| 4D-12 | Allow users to: Pause jobs. | Tested | test_recovery.py::test_pause_resume_real_worker; test_recovery.py::test_run_controls_in_chromium |
| 4D-13 | Allow users to: Resume jobs. | Tested | test_recovery.py::test_pause_resume_real_worker; test_recovery.py::test_run_controls_in_chromium; test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat |
| 4D-14 | Allow users to: Cancel jobs. | Tested | test_end_to_end.py::test_stopping_a_run; test_recovery.py::test_run_controls_in_chromium |
| 4D-15 | Allow users to: Retry failed jobs. | Tested | test_recovery.py::test_retry_claim_is_atomic; test_recovery.py::test_retry_requires_repeat_permission; test_recovery.py::test_retry_in_chromium |
| 4D-16 | Allow users to: Duplicate scraper configurations. | Tested | test_duplicate.py::test_copy_public_rules_without_secret_slots; 'Duplicate' copies the public rules and never the secrets |
| 4D-17 | Allow users to: Edit configurations. | Tested | test_workflow.py::test_copy_edit_and_test_prefix; test_api_ui.py::test_a_saved_login_comes_back_as_a_marker_and_the_saved_scraper_still_sends; test_page_parameter.py::test_the_wizard_shows_the_step_and_saves_a_change; a saved scraper can be opened and changed |
| 4D-18 | Allow users to: Schedule jobs. | Tested | test_schedules.py::test_schedule_editor; test_end_to_end.py::test_scheduled_scrapers_run_by_themselves |
| 4D-19 | Allow users to: Recover interrupted jobs. | Tested | test_recovery_order.py; test_recovery.py::test_interrupted_page_retains_atomic_checkpoint; test_process_cleanup.py::test_crash_restart_preserves_committed_page; an interrupted run keeps the pages it saved and can be resumed from the checkpoint; the start-up order bug was fixed and pinned by tests/test_recovery_order.py |
| 4D-20 | Use the existing database architecture where appropriate. | Tested | test_migrations.py; test_run_integrity.py; the same SQLite database and its migrations are used; no second store was added |

## Milestone 4E: Scheduling and change detection

Status: **Tested** (plan, line 817)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4E-01 | Improve existing scheduling. | Tested | test_schedules.py::test_schedule_validation; test_schedules.py::test_schedule_editor; test_schedules.py::test_once_is_atomic_and_consumed_once |
| 4E-02 | Support: One-time execution. | Tested | test_schedules.py::test_once_is_atomic_and_consumed_once; test_schedules.py::test_schedule_validation |
| 4E-03 | Support: Hourly execution. | Tested | test_schedules.py::test_schedule_validation; test_end_to_end.py::test_scheduled_scrapers_run_by_themselves; 'every hour' is an interval of 60 minutes |
| 4E-04 | Support: Daily execution. | Tested | test_schedules.py::test_schedule_validation; test_schedules.py::test_schedule_editor; 'every day' is an interval of 1440 minutes |
| 4E-05 | Support: Weekly execution. | Tested | test_schedules.py::test_schedule_validation; test_schedules.py::test_schedule_editor; 'every week' is an interval of 10080 minutes |
| 4E-06 | Support: Custom intervals. | Tested | test_schedules.py::test_schedule_validation; test_schedules.py::test_schedule_editor |
| 4E-07 | Prevent overlapping executions unless explicitly configured. | Tested | test_end_to_end.py::test_overlapping_schedule_does_not_drift_or_skip; test_schedules.py::test_paused_run_defers_recurring_schedule |
| 4E-08 | Detect: New records. | Tested | test_engine.py::test_comparison_reports_added_removed_and_changed; test_history.py::test_streamed_comparison_groups_and_duplicate_keys; test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes |
| 4E-09 | Detect: Removed records. | Tested | test_engine.py::test_comparison_reports_added_removed_and_changed; test_history.py::test_streamed_comparison_groups_and_duplicate_keys |
| 4E-10 | Detect: Updated records. | Tested | test_engine.py::test_comparison_reports_added_removed_and_changed; test_history.py::test_streamed_comparison_groups_and_duplicate_keys |
| 4E-11 | Detect: Price changes. | Tested | test_history.py::test_selected_price_and_earlier_baseline; the price field can be chosen |
| 4E-12 | Detect: Changes in selected fields. | Tested | test_history.py::test_selected_price_and_earlier_baseline; test_history.py::test_streamed_comparison_groups_and_duplicate_keys |
| 4E-13 | Allow historical comparisons. | Tested | test_history.py::test_api_history_paging; test_history.py::test_selected_price_and_earlier_baseline; test_advanced_exports.py::test_changed_export_exceeds_display_cap_and_matches_duplicate_keys |

## Milestone 4F: Advanced exports

Status: **Tested** (plan, line 843)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 4F-01 | Support: Excel. | Tested | test_advanced_exports.py::test_streamed_spreadsheets_are_text_and_split_at_limit; test_engine.py::test_exports_cannot_inject_spreadsheet_formulas; test_crm_export.py::test_an_excel_crm_file_has_the_same_header_row |
| 4F-02 | Support: CSV. | Tested | test_advanced_exports.py::test_filtered_download_in_chromium; test_crm_export.py::test_the_generic_crm_file_has_plain_crm_column_names_and_the_source |
| 4F-03 | Support: JSON. | Tested | test_advanced_exports.py::test_xml_and_sqlite_unsafe_names_round_trip; test_advanced_exports.py::test_filtered_download_in_chromium |
| 4F-04 | Support: JSON Lines. | Tested | test_advanced_exports.py::test_filtered_download_in_chromium; test_advanced_exports.py::test_xml_and_sqlite_unsafe_names_round_trip; JSON Lines |
| 4F-05 | Support: XML. | Tested | test_advanced_exports.py::test_xml_and_sqlite_unsafe_names_round_trip; XML with names that are not valid XML names |
| 4F-06 | Support: SQLite. | Tested | test_advanced_exports.py::test_xml_and_sqlite_unsafe_names_round_trip; SQLite with names that are not safe table or column names |
| 4F-07 | Provide: Selected-column export. | Tested | test_advanced_exports.py::test_filtered_download_in_chromium; test_explorer.py::test_key_binding_sort_and_stream |
| 4F-08 | Provide: Filtered-data export. | Tested | test_advanced_exports.py::test_filtered_download_in_chromium; test_crm_export.py::test_the_crm_file_follows_the_same_filters_duplicates_and_suppression_as_the_preview |
| 4F-09 | Provide: Full-dataset export. | Tested | test_advanced_exports.py::test_streamed_spreadsheets_are_text_and_split_at_limit; test_advanced_exports.py::test_filtered_download_in_chromium |
| 4F-10 | Provide: Changed-record export. | Tested | test_advanced_exports.py::test_changed_export_exceeds_display_cap_and_matches_duplicate_keys |
| 4F-11 | Provide: Failed-URL export. | Tested | test_advanced_exports.py::test_failed_request_export; test_advanced_exports.py::test_failures_deduplicate_and_follow_parent_deletion |
| 4F-12 | Provide: Scraper configuration export. | Tested | test_advanced_exports.py::test_export_omits_credentials_and_private_request_details; test_duplicate.py::test_copy_public_rules_without_secret_slots; the configuration export holds only the allow-listed reusable settings (now including the page parameter step) |
| 4F-13 | Handle large datasets through streaming or chunked exports. | Tested | test_advanced_exports.py::test_streamed_spreadsheets_are_text_and_split_at_limit; test_files_importer.py::test_a_large_file_is_imported_in_a_small_amount_of_memory; exports are written row by row and are not held in memory |
| 4F-14 | Respect Excel worksheet row limits. | Tested | test_advanced_exports.py::test_streamed_spreadsheets_are_text_and_split_at_limit; a worksheet is split at the Excel row limit |
| 4F-15 | Protect exports against formula injection. | Tested | test_engine.py::test_exports_cannot_inject_spreadsheet_formulas; test_crm_export.py::test_spreadsheet_formulas_in_scraped_names_are_never_live_in_the_crm_file |

## P4 - Phase 4 acceptance criteria

Status: **In progress** (plan, line 869)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P4-01 | The application can manage large datasets, clean and deduplicate records, resume interrupted jobs, schedule recurring extraction and export professional datasets. | Tested | test_clean.py; test_workspaces.py; test_recovery.py; test_schedules.py; test_advanced_exports.py; a large dataset can be cleaned, deduplicated, filtered and exported; interrupted runs resume; schedules run; no live-site large-dataset test was run |
| P4-02 | Test all features and stop for approval. | Tested | Windows regression, live exercises and demonstration recorded in TEST_REPORT.md and FINAL_REPORT.md. Routine approval stops superseded by the continuation instructions. |

# Phase 5 - AI, DataImpulse and official API integrations

## Milestone 5A: AI extraction assistant

Status: **Tested** (plan, line 879)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5A-01 | Implement an intelligent natural-language scraping assistant. | Tested | test_assistant.py; test_ai_settings.py; test_engine.py::test_ai_reply_is_parsed_and_validated; a deterministic local assistant that works with no provider, and an optional model for selector suggestions |
| 5A-02 | The assistant should: Analyze accessible website content. | Tested | test_assistant.py::test_structure_does_not_include_values_links_or_instructions; test_engine.py::test_page_is_simplified_before_sending_to_ai; reads only the page the app itself can load |
| 5A-03 | The assistant should: Identify repeated elements. | Tested | test_engine.py::test_detects_repeating_items_and_ignores_menus |
| 5A-04 | The assistant should: Detect tables. | Tested | test_engine.py::test_detects_tables |
| 5A-05 | The assistant should: Identify listing cards. | Tested | test_engine.py::test_detects_repeating_items_and_ignores_menus; test_engine.py::test_suggested_selector_never_matches_menu_entries |
| 5A-06 | The assistant should: Suggest extraction fields. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_assistant.py::test_local_compound_fields_and_exclusions; test_end_to_end.py::test_preview_and_detection |
| 5A-07 | The assistant should: Generate CSS or XPath selectors. | Tested | test_engine.py::test_suggested_selector_never_matches_menu_entries; test_engine.py::test_xpath_stays_inside_each_item; test_engine.py::test_ai_reply_is_parsed_and_validated; detected and model-suggested selectors are CSS; an XPath is only used when the person writes one |
| 5A-08 | The assistant should: Identify detail-page links. | Tested | test_engine.py::test_extract_rows_with_links_pairs_each_item_with_its_detail_link; test_assistant.py::test_local_advice_in_browser |
| 5A-09 | The assistant should: Identify pagination controls. | Tested | test_engine.py::test_finds_the_next_page; test_engine.py::test_finds_numbered_pages_with_no_next_link; test_engine.py::test_finds_numbered_pages_from_a_url_path_segment; test_engine.py::test_finds_a_load_more_button; test_button_pages.py::test_only_suggest_unambiguous_paging_buttons |
| 5A-10 | The assistant should: Identify structured data. | Tested | test_end_to_end.py::test_api_mode_extracts_json_ld_from_an_html_page; test_engine.py::test_smart_mode_recognises_json_and_downloadable_files; test_api_ui.py::test_json_hidden_in_a_page_can_be_chosen_from_the_scripts_found |
| 5A-11 | The assistant should: Recommend an extraction engine. | Tested | test_engine.py::test_smart_mode_stays_on_http_when_a_list_is_found; test_engine.py::test_smart_mode_switches_to_browser_for_a_js_shell; test_end_to_end.py::test_smart_mode_escalates_to_browser_for_a_javascript_page; test_end_to_end.py::test_smart_mode_reports_a_block_without_switching_engines |
| 5A-12 | The assistant should: Suggest a scraping workflow. | Tested | test_assistant.py::test_local_advice_in_browser; test_workflow_map.py::test_the_map_lists_every_stage_and_follows_the_settings; the advice lists the steps in plain words; it does not write browser click steps by itself |
| 5A-13 | The assistant should: Explain its recommendations. | Tested | test_assistant.py::test_local_advice_in_browser; test_diagnostics.py::test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source |
| 5A-14 | Use deterministic extraction whenever possible. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_end_to_end.py::test_preview_and_detection; test_ai_settings.py::test_browser_mock_connection_and_usage; detection and advice are rule-based; a model is only asked when the person presses the AI button and confirms |
| 5A-15 | Support: Gemini. | Tested | test_ai_settings.py::test_fixed_provider_request; Gemini through Google's OpenAI-compatible endpoint; request shape checked, no live Gemini call was made |
| 5A-16 | Support: Ollama. | Tested | test_ai_settings.py::test_fixed_provider_request; Ollama on this computer (127.0.0.1:11434), no key; no live Ollama call was made |
| 5A-17 | Support: OpenAI-compatible APIs. | Tested | test_ai_settings.py::test_endpoint_binding_and_key_mask; a compatible service is configured only through AI_BASE_URL in .env and must be HTTPS outside loopback |
| 5A-18 | Support: Optional Claude API. | Tested | test_ai_settings.py::test_fixed_provider_request; test_ai_settings.py::test_ai_cache_daily_quota_and_cost; Claude through the Messages API; mocked, no live call |
| 5A-19 | Support: Optional OpenAI API. | Tested | test_ai_settings.py::test_fixed_provider_request; OpenAI chat completions; mocked, no live call |
| 5A-20 | Support: Non-AI fallback. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_assistant.py::test_local_compound_fields_and_exclusions; test_end_to_end.py::test_preview_and_detection |
| 5A-21 | Use structured JSON outputs. | Tested | test_engine.py::test_ai_reply_is_parsed_and_validated; test_engine.py::test_page_is_simplified_before_sending_to_ai |
| 5A-22 | Treat website content as untrusted input. | Tested | test_assistant.py::test_structure_does_not_include_values_links_or_instructions; test_engine.py::test_page_is_simplified_before_sending_to_ai; the page sent to a model is stripped of values, links, attributes and scripts |
| 5A-23 | Prevent prompt injection from webpages. | Tested | test_assistant.py::test_model_has_no_execution_or_arbitrary_attribute_channel; test_engine.py::test_ai_reply_is_parsed_and_validated; the page is labelled as data and the reply can only be simple CSS selectors that are tested on the page; no AI defence is absolute, so the design limits what a hostile page could cause |
| 5A-24 | Never execute arbitrary AI-generated code. | Tested | test_assistant.py::test_model_has_no_execution_or_arbitrary_attribute_channel; test_engine.py::test_ai_reply_is_parsed_and_validated |
| 5A-25 | Do not send secrets, authentication cookies or unnecessary personal information to external AI providers. | Tested | test_engine.py::test_secrets_are_hidden_from_logs; test_engine.py::test_page_is_simplified_before_sending_to_ai; test_ai_settings.py::test_endpoint_binding_and_key_mask; e-mails, phone numbers and web addresses are removed from the description; the key is bound to its endpoint and never sent elsewhere |

## Milestone 5B: AI settings and cost management

Status: **Tested** (plan, line 927)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5B-01 | Requirements: Prioritize free and local AI options. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_ai_settings.py::test_fixed_provider_request; 'local suggestions only' is the default; Ollama is the free local option |
| 5B-02 | Requirements: Support Ollama. | Tested | test_ai_settings.py::test_fixed_provider_request |
| 5B-03 | Requirements: Support Gemini free-tier access where available. | Tested | test_ai_settings.py::test_fixed_provider_request; the Gemini endpoint is supported; whether Google offers a free tier to the person's account was not checked and no live call was made |
| 5B-04 | Requirements: Keep Claude API optional. | Tested | test_ai_settings.py::test_browser_mock_connection_and_usage; test_assistant.py::test_json_selection_without_remote_ai; off unless the person turns it on |
| 5B-05 | Requirements: Keep OpenAI API optional. | Tested | test_ai_settings.py::test_browser_mock_connection_and_usage; test_assistant.py::test_json_selection_without_remote_ai; off unless the person turns it on |
| 5B-06 | Requirements: Implement provider-independent architecture. | Tested | test_ai_settings.py::test_fixed_provider_request; test_ai_settings.py::test_endpoint_binding_and_key_mask |
| 5B-07 | Requirements: Provide connection testing. | Tested | test_ai_settings.py::test_browser_mock_connection_and_usage |
| 5B-08 | Requirements: Track AI requests. | Tested | test_ai_settings.py::test_ai_cache_daily_quota_and_cost; test_ai_settings.py::test_browser_mock_connection_and_usage |
| 5B-09 | Requirements: Track token usage when available. | Tested | test_ai_settings.py::test_ai_cache_daily_quota_and_cost; counted only when the provider reports them; otherwise counted as 'unmetered' |
| 5B-10 | Requirements: Display estimated costs. | Tested | test_ai_settings.py::test_ai_cache_daily_quota_and_cost; test_overview.py::test_api_cost_uses_saved_run_rates; an estimate from rates the person enters; provider invoices are not read |
| 5B-11 | Requirements: Support configurable usage limits. | Tested | test_ai_settings.py::test_atomic_daily_limit; test_ai_settings.py::test_ai_cache_daily_quota_and_cost |
| 5B-12 | Requirements: Cache reusable AI results. | Tested | test_ai_settings.py::test_ai_cache_daily_quota_and_cost; same page + description gives the cached answer for 15 minutes |
| 5B-13 | Requirements: Keep essential scraping features functional without AI. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_end_to_end.py::test_preview_and_detection; test_end_to_end.py::test_fast_mode_follows_pages_and_reports_changes |
| 5B-14 | Do not require an additional paid subscription. | Tested | test_assistant.py::test_json_selection_without_remote_ai; test_ai_settings.py::test_browser_mock_connection_and_usage; no feature needs a paid AI plan |

## Milestone 5C: DataImpulse integration

Status: **In progress** (plan, line 951)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5C-01 | Improve the existing optional DataImpulse integration. | Tested | test_proxy_settings.py; test_end_to_end.py::test_requests_go_through_the_proxy; test_end_to_end.py::test_https_sites_work_through_the_proxy |
| 5C-02 | Create a dedicated Proxy Settings dashboard. | Tested | test_proxy_settings.py::test_dashboard_tunnel; test_proxy_settings.py::test_local_tunnel |
| 5C-03 | Support: DataImpulse. | Tested | test_proxy_settings.py::test_private_route; login formatting for the provider's gateway is checked offline; no DataImpulse account exists here, so no real connection was made |
| 5C-04 | Support: User-provided HTTP proxies. | Tested | test_proxy_settings.py::test_public_only; test_end_to_end.py::test_requests_go_through_the_proxy |
| 5C-05 | Support: HTTPS proxies. | Tested | test_end_to_end.py::test_https_sites_work_through_the_proxy; test_proxy_settings.py::test_public_only |
| 5C-06 | Support: SOCKS proxies where supported. | Not started | SOCKS is not offered. The proxy checks are written for HTTP and HTTPS proxies; adding SOCKS needs its own review of address pinning and credential handling. |
| 5C-07 | Support: Direct connections. | Tested | test_proxy_settings.py::test_dashboard_tunnel; 'direct' ignores proxy variables; 'environment' uses the PC's own proxy settings |
| 5C-08 | Allow configuration of: Hostname. | Tested | test_proxy_settings.py::test_public_only |
| 5C-09 | Allow configuration of: Port. | Tested | test_proxy_settings.py::test_private_route |
| 5C-10 | Allow configuration of: Username. | Tested | test_proxy_settings.py::test_private_route |
| 5C-11 | Allow configuration of: Password. | Tested | test_proxy_settings.py::test_private_route; test_proxy_settings.py::test_local_tunnel; stored encrypted; never shown again |
| 5C-12 | Allow configuration of: Authorized target country. | Tested | test_proxy_settings.py::test_private_route; country code of the provider route, only after the person confirms authorization |
| 5C-13 | Allow configuration of: Connection timeout. | Tested | test_proxy_settings.py::test_public_only; timeout field 1 to 120 seconds |
| 5C-14 | Allow configuration of: Session settings. | Tested | test_proxy_settings.py::test_private_route; session id of the provider route |
| 5C-15 | Allow configuration of: Bandwidth budget. | Tested | test_proxy_settings.py::test_budget_resume |
| 5C-16 | Implement: Proxy connection testing. | Tested | test_proxy_settings.py::test_local_tunnel; test_proxy_settings.py::test_dashboard_tunnel |
| 5C-17 | Implement: Connection health monitoring. | Tested | test_proxy_settings.py::test_local_tunnel; the last test result is saved and shown; there is no background health monitor |
| 5C-18 | Implement: Bandwidth tracking. | Tested | test_proxy_settings.py::test_budget_resume; test_meter.py::test_worker_stats_and_browser |
| 5C-19 | Implement: Estimated cost tracking. | Tested | test_proxy_settings.py::test_budget_resume; an estimate from the price per GB the person enters |
| 5C-20 | Implement: Per-job usage statistics. | Tested | test_proxy_settings.py::test_budget_resume; test_meter.py::test_worker_stats_and_browser |
| 5C-21 | Implement: Connection failure reporting. | Tested | test_proxy_settings.py::test_public_only; test_end_to_end.py::test_a_wrong_proxy_password_is_explained |
| 5C-22 | Implement: Secure credential storage. | Tested | test_proxy_settings.py::test_private_route; test_proxy_settings.py::test_local_tunnel; encrypted in the local vault; never in the database as plain text, the logs or the API |
| 5C-23 | Use proxies for authorized geographic testing, regional data collection and approved network routing. | Tested | test_proxy_settings.py::test_private_route; country selection is for authorized regional testing; every use needs the authorization confirmation |
| 5C-24 | Do not use proxies to evade IP bans, access restrictions or explicit rate limits. | Tested | test_no_evasion.py; test_proxy_settings.py::test_private_route; test_end_to_end.py::test_smart_mode_reports_a_block_without_switching_engines; no rotation to dodge a block: a block or rate limit stops the run |

## Milestone 5D: Official API connector architecture

Status: **Implemented** (plan, line 992)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5D-01 | Create modular connectors for authorized data sources. | Tested | test_connectors.py::test_connector_drafts; five ready-made connector drafts and the generic REST editor |
| 5D-02 | Prioritize: 1. OpenStreetMap Overpass API. | Tested | test_connectors.py::test_connector_drafts; OpenStreetMap Overpass: draft saved and sample reply parsed; no live Overpass call was made |
| 5D-03 | Prioritize: 2. Wikipedia or MediaWiki API. | Tested | test_connectors.py::test_connector_drafts; Wikipedia search API: draft saved and sample reply parsed; no live call was made |
| 5D-04 | Prioritize: 3. GitHub REST API. | Tested | test_connectors.py::test_connector_drafts; GitHub public repositories: draft saved and sample reply parsed; no live call was made |
| 5D-05 | Prioritize: 4. Government open-data APIs. | Tested | test_connectors.py::test_connector_drafts; USGS earthquake feed as the government open-data example; no live call was made |
| 5D-06 | Prioritize: 5. Generic REST API connector. | Tested | test_connectors.py::test_connector_drafts; test_end_to_end.py::test_api_mode_requires_authentication_and_paginates_with_a_page_param; test_end_to_end.py::test_api_mode_paginates_with_a_cursor |
| 5D-07 | Prioritize: 6. Google Places API. | Blocked | Not built. Google Places needs a billing-enabled Google project and a restricted API key, and its policies limit storing and exporting results (assessment in SERVICE_SETUP.md). Waiting for your approval of terms, scope and budget. |
| 5D-08 | Prioritize: 7. Yelp Places API. | Blocked | Not built. A Yelp API connector needs a provider account and key whose current terms have to be reviewed first; nothing was verified or invented here. Waiting for your approval. |
| 5D-09 | Prioritize: 8. Meta Graph API where authorized. | Blocked | Not built. The Meta Graph API only reaches pages and accounts the person is authorized for, through an app review; not attempted. Waiting for your approval. |
| 5D-10 | Prioritize: 9. Other licensed business data providers. | Blocked | Not built. Licensed business data providers are paid services (see the Bright Data assessment in SERVICE_SETUP.md); no purchase or account was made. Waiting for your approval. |
| 5D-11 | Prioritize: 10. Licensed property data providers. | Blocked | Not built. Licensed property data providers are paid services; no purchase or account was made. Open-data files can already be imported through Data imports. Waiting for your approval. |
| 5D-12 | Each connector should support: Authentication. | Tested | test_end_to_end.py::test_api_mode_requires_authentication_and_paginates_with_a_page_param; test_api_ui.py::test_the_basic_login_is_written_as_a_header_from_two_plain_boxes; test_api_ui.py::test_an_api_key_can_go_in_a_header_or_in_the_address |
| 5D-13 | Each connector should support: Available endpoints. | Tested | test_connectors.py::test_connector_drafts; each connector opens in the editor with its endpoint filled in; opening the editor makes no request to the provider |
| 5D-14 | Each connector should support: Field mapping. | Tested | test_end_to_end.py::test_api_mode_detect_and_preview; test_api_ui.py::test_a_value_can_be_added_to_the_columns_from_the_tree; test_connectors.py::test_connector_drafts |
| 5D-15 | Each connector should support: Search parameters. | Tested | test_connectors.py::test_connector_drafts; test_api_ui.py::test_a_search_is_sent_with_its_body_and_login_and_the_answer_is_shown |
| 5D-16 | Each connector should support: Pagination. | Tested | test_end_to_end.py::test_api_mode_paginates_with_a_cursor; test_end_to_end.py::test_api_mode_requires_authentication_and_paginates_with_a_page_param |
| 5D-17 | Each connector should support: Rate-limit handling. | Tested | test_ratelimit.py::test_a_429_with_retry_after_waits_that_long_and_asks_again; test_ratelimit.py::test_the_site_is_asked_for_less_from_then_on; test_ratelimit.py::test_after_the_allowed_number_of_tries_the_response_is_passed_on_with_a_clear_reason; test_meter.py::test_api_rate_and_attempts_in_browser; a 429 or a 503 with Retry-After is waited for, later requests are slower, and the run stops with a clear reason after the allowed tries |
| 5D-18 | Each connector should support: Error handling. | Tested | test_api_ui.py::test_a_refused_request_shows_what_to_check_under_the_address; test_diagnostics.py::test_allowlisted_report |
| 5D-19 | Each connector should support: Usage monitoring. | Tested | test_meter.py::test_api_rate_and_attempts_in_browser; test_overview.py::test_history_totals |
| 5D-20 | Each connector should support: Cost estimation. | Tested | test_overview.py::test_api_cost_uses_saved_run_rates; test_meter.py::test_api_rate_and_attempts_in_browser; estimated from rates the person enters |
| 5D-21 | Each connector should support: Export. | Tested | test_advanced_exports.py::test_filtered_download_in_chromium; test_delivery.py::test_review_and_transfer |
| 5D-22 | Verify current official documentation before implementing. | Implemented | The five connector endpoints are the public ones each provider documents. The cloud sandbox could not reach the providers in this session, so the live behaviour of each endpoint was not re-checked; run a connector once on the PC to confirm it |
| 5D-23 | Do not invent endpoints or claim access to unavailable fields. | Implemented | A connector only offers fields that appear in the provider's reply, and providers that are not built are marked Blocked instead of being invented; the live replies were not compared here |
| 5D-24 | Respect provider-specific data storage, export, attribution and usage restrictions. | Implemented | SERVICE_SETUP.md states the restrictions of the providers it covers (Google Places caching and attribution, Bright Data licence); the app does not enforce a provider's storage or attribution rules, so the person must follow them |

## Milestone 5E: Optional external data providers

Status: **Implemented** (plan, line 1030)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5E-01 | Evaluate optional providers such as Bright Data for authorized datasets or managed data access. | Implemented | SERVICE_SETUP.md assesses Bright Data datasets and Google Places; nothing was purchased and no account was created |
| 5E-02 | Do not make these services mandatory. | Implemented | Nothing in ScrapeDesk requires a paid service; every optional service is off until the person sets it up |
| 5E-03 | Do not purchase subscriptions. | Implemented | No subscription or purchase was made |
| 5E-04 | Explain: What the provider offers. | Implemented | SERVICE_SETUP.md, 'Optional provider assessment': what Bright Data datasets and Google Places offer |
| 5E-05 | Explain: Which limitation it addresses. | Implemented | SERVICE_SETUP.md: licensed coverage and maintenance for sources whose layout changes |
| 5E-06 | Explain: Whether an official API or free alternative exists. | Implemented | SERVICE_SETUP.md: compare the publisher's official API, government open data and OpenStreetMap first |
| 5E-07 | Explain: Pricing requirements. | Implemented | SERVICE_SETUP.md: dataset price by record count and delivery frequency; Places billing by SKU |
| 5E-08 | Explain: Required credentials. | Implemented | SERVICE_SETUP.md: a provider account and a protected token or restricted key |
| 5E-09 | Explain: Applicable usage restrictions. | Implemented | SERVICE_SETUP.md: licence, retention, redistribution, attribution and personal-contact limits |
| 5E-10 | Only implement paid integrations after approval. | Implemented | No paid integration was implemented; all are waiting for your approval |

## Milestone 5F: External exports

Status: **Tested** (plan, line 1049)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 5F-01 | Add optional authorized integrations for: Google Sheets. | Tested | test_delivery.py::test_review_and_transfer; test_delivery.py::test_tls_post_pinned_no_redirect; Google Sheets append through the official Sheets API with a short-lived token the person provides; the request (values, RAW input, headers, hidden columns) is built and checked with a mocked sender, no real Google account or spreadsheet was used |
| 5F-02 | Add optional authorized integrations for: Webhooks. | Tested | test_delivery.py::test_tls_post_pinned_no_redirect; test_delivery.py::test_review_and_transfer; a webhook: HTTPS on port 443 only, pinned to the checked address, no redirects; tested against a local TLS stand-in |
| 5F-03 | Add optional authorized integrations for: REST endpoints. | Tested | test_delivery.py::test_tls_post_pinned_no_redirect; test_delivery.py::test_no_private_or_mixed |
| 5F-04 | Add optional authorized integrations for: CRM-compatible formats. | Tested | test_crm_export.py; test_workspaces.py::test_business_records_download_under_hubspot_column_names_from_the_screen; CRM-compatible files (generic and HubSpot company columns); no CRM import was performed |
| 5F-05 | Implement connection testing, error handling and secure credential management. | Tested | test_delivery.py::test_review_and_transfer; test_delivery.py::test_no_private_or_mixed; test_delivery.py::test_tls_post_pinned_no_redirect; a test request, errors in plain words, a one-time token that is cleared after use |

## P5 - Phase 5 acceptance criteria

Status: **In progress** (plan, line 1060)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P5-01 | Users can configure optional AI providers, receive intelligent extraction suggestions, test DataImpulse connections, use official APIs and export data through supported integrations. | Tested | test_ai_settings.py; test_assistant.py; test_proxy_settings.py; test_connectors.py; test_delivery.py; optional AI providers, suggestions, proxy tests, connector drafts and delivery all work against local stand-ins; no live provider, proxy or API was contacted |
| P5-02 | Test all features and stop for approval. | In progress | Phase 5 features are tested (see the rows above and TEST_REPORT.md). Your latest instruction was to continue through every phase without stopping, so the completion report and the request for approval come once, at the end |

# Phase 6 - Professional dashboard and user experience

## Milestone 6A: Dashboard design system

Status: **Implemented** (plan, line 1076)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6A-01 | Implement: Modern professional interface. | Implemented | A single-page dashboard with a side menu, cards, tables and plain wording. Whether it looks professional is for you to judge on the PC; no design review has been done |
| 6A-02 | Implement: Responsive layouts. | Tested | test_appearance.py::test_keyboard_theme_and_mobile_navigation; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; test_overview.py::test_overview_on_phone; test_workflow_map.py; every page was opened at 1280 px and at 390 px wide in Chromium on Linux without sideways scrolling; no real phone or tablet was used |
| 6A-03 | Implement: Light mode. | Tested | test_appearance.py::test_keyboard_theme_and_mobile_navigation; light, dark or follow the system |
| 6A-04 | Implement: Dark mode. | Tested | test_appearance.py::test_keyboard_theme_and_mobile_navigation; light, dark or follow the system; the choice is remembered |
| 6A-05 | Implement: Collapsible sidebar. | Tested | test_appearance.py::test_keyboard_theme_and_mobile_navigation; the Menu button hides and shows the side menu; the state is announced to screen readers |
| 6A-06 | Implement: Consistent typography. | Implemented | One bundled font family (IBM Plex Sans and Plex Mono, served from the app itself, no outside font service) and one set of sizes in styles.css; there is no automated check of typography |
| 6A-07 | Implement: Accessible controls. | Tested | test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; test_appearance.py::test_keyboard_theme_and_mobile_navigation; test_api_ui.py::test_the_tree_opens_and_closes_with_the_keyboard_and_says_so; every visible control on every page has a name a screen reader can say; theme, menu and the JSON tree work from the keyboard; no external accessibility audit tool was run |
| 6A-08 | Implement: Loading indicators. | Implemented | Buttons show a working label while a request runs ('Starting…', 'Loading sample…') and tables show 'Loading rows…'; no test asserts these labels |
| 6A-09 | Implement: Empty states. | Tested | test_imports_ui.py::test_the_data_imports_page_is_in_the_menu_and_starts_empty; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; an empty page says what to do next |
| 6A-10 | Implement: Confirmation dialogs. | Tested | test_navigation.py::test_deleting_a_scraper_asks_first_and_cancelling_keeps_it; test_recovery.py::test_run_controls_in_chromium; deleting, restarting, resuming and sending to an AI service all ask first |
| 6A-11 | Implement: Tooltips. | Implemented | Short explanations are given with the title attribute (session states, workflow stages, the 'Filled' column) and as hints under fields; there is no tooltip component and no test of every hint |
| 6A-12 | Implement: Persistent error messages. | Tested | test_api_ui.py::test_a_refused_request_shows_what_to_check_under_the_address; test_diagnostics.py::test_restriction_download; errors stay on the page next to the thing that failed until the next action; a short pop-up message is used only for confirmations |
| 6A-13 | Implement: Professional tables. | Tested | test_explorer.py::test_key_binding_sort_and_stream; test_explorer.py::test_cross_page_selection_and_download; test_explorer.py::test_numeric_sort_compares_the_number_in_a_cell_and_text_sort_is_unchanged |
| 6A-14 | Implement: Clear status indicators. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; test_session_labels.py; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; every status has a word and a symbol, never colour alone |
| 6A-15 | Avoid unnecessary animations and visual clutter. | Implemented | The only animation is the progress bar of a running job, and it stops when the system asks for reduced motion; nothing else moves |

## Milestone 6B: Navigation

Status: **Implemented** (plan, line 1097)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6B-01 | Organize the application into appropriate sections: Overview. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Overview' opens its page without errors at 1280 px and 390 px |
| 6B-02 | Organize the application into appropriate sections: New Scraper. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'New scraper' opens its page without errors at 1280 px and 390 px |
| 6B-03 | Organize the application into appropriate sections: My Scrapers. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Scrapers' opens its page without errors at 1280 px and 390 px |
| 6B-04 | Organize the application into appropriate sections: Smart Scraper. | Implemented | There is no separate 'Smart Scraper' menu entry. Smart mode is the recommended choice in Guided setup and in New scraper, which picks Fast, Browser, JSON/API or a data file |
| 6B-05 | Organize the application into appropriate sections: Visual Selector. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Visual selector' opens its page without errors at 1280 px and 390 px |
| 6B-06 | Organize the application into appropriate sections: Workflow Builder. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Workflow builder' opens its page without errors at 1280 px and 390 px |
| 6B-07 | Organize the application into appropriate sections: API Connectors. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'API connectors' opens its page without errors at 1280 px and 390 px |
| 6B-08 | Organize the application into appropriate sections: Data Imports. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Data imports' opens its page without errors at 1280 px and 390 px |
| 6B-09 | Organize the application into appropriate sections: Datasets. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Datasets' opens its page without errors at 1280 px and 390 px |
| 6B-10 | Organize the application into appropriate sections: Business Data. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Businesses' opens its page without errors at 1280 px and 390 px |
| 6B-11 | Organize the application into appropriate sections: Property Data. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Properties' opens its page without errors at 1280 px and 390 px |
| 6B-12 | Organize the application into appropriate sections: Run History. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Runs' opens its page without errors at 1280 px and 390 px |
| 6B-13 | Organize the application into appropriate sections: Schedules. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Schedules' opens its page without errors at 1280 px and 390 px |
| 6B-14 | Organize the application into appropriate sections: Browser Sessions. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Browser sessions' opens its page without errors at 1280 px and 390 px |
| 6B-15 | Organize the application into appropriate sections: Proxy Settings. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Proxy settings' opens its page without errors at 1280 px and 390 px |
| 6B-16 | Organize the application into appropriate sections: AI Settings. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'AI settings' opens its page without errors at 1280 px and 390 px |
| 6B-17 | Organize the application into appropriate sections: Logs. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Logs' opens its page without errors at 1280 px and 390 px |
| 6B-18 | Organize the application into appropriate sections: Documentation. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'Documentation' opens its page without errors at 1280 px and 390 px |
| 6B-19 | Organize the application into appropriate sections: General Settings. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; menu entry 'General settings' opens its page without errors at 1280 px and 390 px |
| 6B-20 | Group related sections logically to avoid an overcrowded sidebar. | Tested | test_navigation.py::test_the_menu_lists_every_section_of_the_plan_in_three_groups; nineteen entries in three groups: Collection, Data and Settings |
| 6B-21 | Every visible button must perform a real function. | Implemented | Each button belongs to a page whose feature tests click it; the navigation test checks that every control is named. A click through every button of every page was not done |

## Milestone 6C: Overview dashboard

Status: **Tested** (plan, line 1125)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6C-01 | Display actual application statistics: Total scraping jobs. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; shown as 'Runs' |
| 6C-02 | Display actual application statistics: Active jobs. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; 'Queued or running' |
| 6C-03 | Display actual application statistics: Completed jobs. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives |
| 6C-04 | Display actual application statistics: Failed jobs. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives |
| 6C-05 | Display actual application statistics: Total extracted records. | Tested | test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; 'Rows stored' |
| 6C-06 | Display actual application statistics: Success rate. | Tested | test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; 'Runs that succeeded' |
| 6C-07 | Display actual application statistics: Average execution time. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives |
| 6C-08 | Display actual application statistics: Recent activity. | Tested | test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; the 'Recent runs' table, newest first |
| 6C-09 | Display actual application statistics: Records collected over time. | Tested | test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; rows collected per day for 14 days, with a table view of the same numbers |
| 6C-10 | Display actual application statistics: Engine usage. | Tested | test_overview.py::test_history_totals; test_overview.py::test_data_file_runs_are_counted_as_their_own_engine; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives |
| 6C-11 | Display actual application statistics: Proxy bandwidth. | Tested | test_overview.py::test_history_totals; 'Proxy downloads' from the recorded bytes of each run |
| 6C-12 | Display actual application statistics: API usage. | Tested | test_overview.py::test_api_cost_uses_saved_run_rates; test_meter.py::test_api_rate_and_attempts_in_browser; 'API attempts' counted from the runs |
| 6C-13 | Display actual application statistics: AI usage. | Tested | test_overview.py::test_history_totals; 'AI requests' from the saved daily usage |
| 6C-14 | Display actual application statistics: Estimated operating costs. | Tested | test_overview.py::test_api_cost_uses_saved_run_rates; test_overview.py::test_history_totals; 'Estimated cost' covers only usage that has a price the person entered, says 'Unpriced' otherwise, and states that provider bills may differ |
| 6C-15 | Use real database values. | Tested | test_overview.py::test_history_totals; test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; every number comes from the SQLite database through /api/stats |
| 6C-16 | Do not use fake metrics. | Tested | test_overview.py::test_the_overview_shows_the_numbers_the_saved_history_gives; test_overview.py::test_history_totals; an empty database shows dashes and zeros, not sample figures |

## Milestone 6D: Beginner-friendly scraping wizard

Status: **Tested** (plan, line 1148)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6D-01 | Step 1: Enter a URL or select a data source. | Tested | test_guided.py::test_guided_preview_then_launch; test_imports_ui.py::test_the_guided_setup_asks_for_a_file_and_for_a_look_at_it_before_it_moves_on; a page address, an uploaded file or an API connector |
| 6D-02 | Step 2: Describe the desired data. | Tested | test_guided.py::test_guided_preview_then_launch; 'Describe the data you want' |
| 6D-03 | Step 3: Select Smart, Fast, Browser, API or File mode. | Tested | test_end_to_end.py::test_smart_mode_stays_on_fast_for_a_plain_page; test_end_to_end.py::test_smart_mode_escalates_to_browser_for_a_javascript_page; test_imports_ui.py::test_the_guided_setup_takes_an_uploaded_file_from_source_to_run; Smart, Fast, Browser, JSON/API and Data file |
| 6D-04 | Step 4: Analyze the website or data source. | Tested | test_guided.py::test_guided_preview_then_launch; test_end_to_end.py::test_preview_and_detection; the 'Shop' or 'Find data' step analyses the page |
| 6D-05 | Step 5: Select extraction fields. | Tested | test_guided.py::test_guided_preview_then_launch; 'Choose fields' |
| 6D-06 | Step 6: Configure detail-page extraction. | Tested | test_details.py::test_two_levels_preview_worker_and_editor; test_end_to_end.py::test_deep_scraping_follows_detail_pages_and_merges_fields |
| 6D-07 | Step 7: Configure pagination. | Tested | test_page_parameter.py::test_the_wizard_shows_the_step_and_saves_a_change; test_button_pages.py::test_practice_wizard_populates_js_selector; test_guided.py::test_guided_preview_then_launch |
| 6D-08 | Step 8: Preview the results. | Tested | test_guided.py::test_guided_preview_then_launch; 'Test on first page'; the preview must be made again after a change |
| 6D-09 | Step 9: Configure limits and scheduling. | Tested | test_guided.py::test_guided_preview_then_launch; test_schedules.py::test_schedule_editor; pages to visit, delay, run time and schedule |
| 6D-10 | Step 10: Start the job. | Tested | test_guided.py::test_guided_preview_then_launch; 'Save and run' |
| 6D-11 | Step 11: Monitor progress. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running |
| 6D-12 | Step 12: Clean and export the results. | Tested | test_guided.py::test_guided_preview_then_launch; test_clean.py::test_copy_and_download_in_browser; the Clean tab and the Excel download appear after the run |
| 6D-13 | Keep manual advanced settings available for experienced users. | Tested | test_page_parameter.py::test_the_wizard_shows_the_step_and_saves_a_change; test_api_ui.py::test_the_post_boxes_appear_only_for_a_post; test_browser_options.py::test_real_worker_resources_and_saved_options; New scraper keeps every advanced setting |

## Milestone 6E: Live scraping monitor

Status: **Tested** (plan, line 1178)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6E-01 | Create a live job execution screen. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running |
| 6E-02 | Display: Current URL. | Tested | test_meter.py::test_worker_stats_and_browser; the screen shows the site (origin) of the last request, never the full address, so a private value in a query string cannot appear |
| 6E-03 | Display: Current extraction stage. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Stage' while the run is working |
| 6E-04 | Display: Pages visited. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Pages' |
| 6E-05 | Display: Records collected. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Rows' grows from 6 to 12 without reloading the page |
| 6E-06 | Display: Successful requests. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; test_meter.py::test_worker_stats_and_browser; 'HTTP successes' |
| 6E-07 | Display: Failed requests. | Tested | test_meter.py::test_worker_stats_and_browser; 'Request failures' |
| 6E-08 | Display: Duplicate records. | Tested | test_meter.py::test_duplicate_accounting_and_deletion; test_meter.py::test_worker_stats_and_browser; 'Duplicate rows' |
| 6E-09 | Display: Elapsed time. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Took' counts up while the run works |
| 6E-10 | Display: Estimated remaining time. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Time to page limit', an estimate shown only once two pages are done |
| 6E-11 | Display: Request rate. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Requests/sec' |
| 6E-12 | Display: Current engine. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Engine' |
| 6E-13 | Display: Bandwidth usage. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; test_meter.py::test_worker_stats_and_browser; 'Received' |
| 6E-14 | Display: Recent extracted records. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; 'Latest rows' |
| 6E-15 | Display: Live logs. | Tested | test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; the Log tab shows the run's own log |
| 6E-16 | Allow users to pause, resume or stop jobs. | Tested | test_recovery.py::test_run_controls_in_chromium; test_recovery.py::test_pause_resume_real_worker |
| 6E-17 | Show browser screenshots where useful. | Tested | test_browser_view.py::test_a_browser_run_keeps_a_picture_that_the_api_serves_and_the_screen_shows; test_browser_view.py::test_a_run_that_uses_a_saved_sign_in_session_is_never_photographed; a picture of the page in Chromium runs, never for a saved sign-in session; Linux Chromium only |
| 6E-18 | Never display passwords, session cookies or tokens. | Tested | test_profiles.py::test_security_checks_and_redaction; test_api_ui.py::test_the_echoed_login_is_hidden_in_the_answer_shown_on_screen; test_end_to_end.py::test_api_mode_secrets_are_hidden_from_the_log; test_engine.py::test_secrets_are_hidden_from_logs |

## Milestone 6F: Error diagnosis

Status: **Tested** (plan, line 1205)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6F-01 | Replace generic errors with actionable explanations. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; test_diagnostics.py::test_allowlisted_report |
| 6F-02 | Examples: No repeated elements detected. | Tested | test_assistant.py::test_a_page_without_records_says_whether_it_is_only_a_menu; 'No repeated records found. Try a results page or an authorized API.' |
| 6F-03 | Examples: This page appears to be a navigation menu. | Tested | test_assistant.py::test_a_page_without_records_says_whether_it_is_only_a_menu; test_assistant.py::test_a_page_with_links_outside_the_menu_is_not_called_a_menu; test_engine.py::test_suggested_selector_never_matches_menu_entries; new in this session: 'This page looks like a navigation menu or an index of links, not a list of records.' |
| 6F-04 | Examples: JavaScript rendering is required. | Tested | test_engine.py::test_js_shell_pages_are_recognised; test_end_to_end.py::test_smart_mode_escalates_to_browser_for_a_javascript_page; test_diagnostics.py::test_allowlisted_report; 'Try Browser mode for dynamic content' |
| 6F-05 | Examples: The selected CSS selector returned no results. | Tested | test_end_to_end.py::test_wrong_selector_explains_the_problem; test_diagnostics.py::test_allowlisted_report; 'No matching elements' |
| 6F-06 | Examples: Pagination could not be detected. | Tested | test_diagnostics.py::test_allowlisted_report; 'Pagination stopped' when the next link is missing or repeats a page |
| 6F-07 | Examples: Authentication is required. | Tested | test_diagnostics.py::test_allowlisted_report; test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; test_end_to_end.py::test_api_mode_requires_authentication_and_paginates_with_a_page_param; 'Access denied' for a 401 or 403 |
| 6F-08 | Examples: Your session expired. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; test_profiles.py::test_status_and_reauthentication; 'Sign-in needed' |
| 6F-09 | Examples: The server requested a lower request rate. | Tested | test_diagnostics.py::test_allowlisted_report; test_ratelimit.py::test_the_wait_is_described_in_plain_words; 'Request rate limited' |
| 6F-10 | Examples: This URL is restricted by robots.txt. | Tested | test_diagnostics.py::test_restriction_download; test_end_to_end.py::test_robots_txt_is_obeyed; 'Restricted by robots.txt' |
| 6F-11 | Examples: This page contains downloadable datasets. | Tested | test_diagnostics.py::test_a_run_pointed_at_a_page_of_downloads_says_so_and_the_report_hides_the_address |
| 6F-12 | Examples: An official API may be available. | Tested | test_diagnostics.py::test_a_restricted_site_is_pointed_to_an_official_api_a_dataset_or_another_source |
| 6F-13 | Examples: Manual verification is required. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; 'Manual verification requested' |
| 6F-14 | Each error should explain: What happened. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; a title that says what happened |
| 6F-15 | Each error should explain: Why it happened. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; a sentence about why it may have happened |
| 6F-16 | Each error should explain: What the user can do next. | Tested | test_diagnostics.py::test_every_state_that_needs_attention_has_a_three_part_answer; a sentence about what to do next |
| 6F-17 | Each error should explain: Relevant diagnostic information. | Tested | test_diagnostics.py::test_allowlisted_report; test_diagnostics.py::test_a_data_file_report_names_its_engine_and_carries_no_message; engine, status, pages, rows and request counters; never addresses, names or messages |
| 6F-18 | Provide downloadable diagnostic reports with secrets removed. | Tested | test_diagnostics.py::test_allowlisted_report; test_diagnostics.py::test_restriction_download; built only from fixed text and counters, so a secret cannot get in |

## Milestone 6G: Dataset explorer

Status: **Tested** (plan, line 1233)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 6G-01 | Create a professional data exploration interface. | Tested | test_explorer.py; test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running |
| 6G-02 | Support: Search. | Tested | test_explorer.py::test_key_binding_sort_and_stream; test_explorer.py::test_cross_page_selection_and_download |
| 6G-03 | Support: Filtering. | Tested | test_explorer.py::test_completeness_matches_missing_filter_and_selection; test_explorer.py::test_key_binding_sort_and_stream |
| 6G-04 | Support: Sorting. | Tested | test_explorer.py::test_key_binding_sort_and_stream; test_explorer.py::test_numeric_sort_compares_the_number_in_a_cell_and_text_sort_is_unchanged |
| 6G-05 | Support: Pagination. | Tested | test_explorer.py::test_cross_page_selection_and_download; test_history.py::test_api_history_paging |
| 6G-06 | Support: Column visibility. | Tested | test_explorer.py::test_key_binding_sort_and_stream; show or hide a column; at least one stays visible |
| 6G-07 | Support: Column resizing. | Tested | test_explorer.py::test_key_binding_sort_and_stream; a width slider per column that works from the keyboard |
| 6G-08 | Support: Record selection. | Tested | test_explorer.py::test_cross_page_selection_and_download; up to 100 rows across pages |
| 6G-09 | Support: Data transformation. | Tested | test_clean.py::test_project_filter_deduplicate_and_sort; test_clean.py::test_conversions |
| 6G-10 | Support: Export. | Tested | test_explorer.py::test_cross_page_selection_and_download; test_advanced_exports.py::test_filtered_download_in_chromium |
| 6G-11 | Support: Historical comparisons. | Tested | test_history.py::test_streamed_comparison_groups_and_duplicate_keys; test_history.py::test_api_history_paging; the Changes tab |
| 6G-12 | Support: Source information. | Tested | test_explorer.py::test_key_binding_sort_and_stream; test_business_fields.py::test_every_business_column_can_be_collected; every row keeps source_url and scraped_at |
| 6G-13 | Support: Data quality indicators. | Tested | test_explorer.py::test_completeness_matches_missing_filter_and_selection; test_workspaces.py::test_business_scores_and_merge; a 'Filled' count per row and a column completeness check |
| 6G-14 | Handle large datasets efficiently. | Tested | test_explorer.py::test_key_binding_sort_and_stream; test_advanced_exports.py::test_streamed_spreadsheets_are_text_and_split_at_limit; rows are read a page at a time and exports are streamed; no benchmark with a very large dataset was run |

## P6 - Phase 6 acceptance criteria

Status: **In progress** (plan, line 1254)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| P6-01 | The application has a polished, responsive and fully functional dashboard that a beginner can use without programming knowledge. | Tested | test_guided.py::test_guided_preview_then_launch; test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running; the guided journey from a page address to a downloaded file works in Chromium on Linux against the practice site; a beginner has not tried it yet |
| P6-02 | Test the complete user journey and stop for approval. | Tested | Windows regression, live exercises and demonstration recorded in TEST_REPORT.md and FINAL_REPORT.md. Routine approval stops superseded by the continuation instructions. |

# Phase 7 - Final testing, security, documentation and release

## Milestone 7A: Automated testing

Status: **In progress** (plan, line 1266)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7A-01 | Preserve the original 43 tests and all new tests. | Implemented | PROGRESS.md, section 'Test results'; PROGRESS.md records that the original 43 tests and every later test are still there; re-check on the PC with: git diff main --stat -- tests (it should show only added lines in older files) |
| 7A-02 | Add coverage for: Smart engine selection. | Tested | test_engine.py::test_smart_mode_stays_on_http_when_a_list_is_found; test_engine.py::test_smart_mode_switches_to_browser_for_a_js_shell; test_smart_sources.py; test_smart_files.py; test_end_to_end.py::test_smart_mode_escalates_to_browser_for_a_javascript_page |
| 7A-03 | Add coverage for: CSS selectors. | Tested | test_engine.py::test_extracts_text_links_and_images; test_engine.py::test_suggested_selector_never_matches_menu_entries; test_end_to_end.py::test_wrong_selector_explains_the_problem |
| 7A-04 | Add coverage for: XPath selectors. | Tested | test_engine.py::test_xpath_stays_inside_each_item; test_engine.py::test_text_of_neighbouring_blocks_is_separated |
| 7A-05 | Add coverage for: Deep scraping. | Tested | test_details.py; test_end_to_end.py::test_deep_scraping_follows_detail_pages_and_merges_fields |
| 7A-06 | Add coverage for: Pagination. | Tested | test_engine.py::test_finds_the_next_page; test_engine.py::test_finds_numbered_pages_with_no_next_link; test_page_parameter.py; test_button_pages.py; test_end_to_end.py::test_page_limit_is_respected |
| 7A-07 | Add coverage for: JSON extraction. | Tested | test_api_extract.py; test_json_tree.py; test_files_json.py; test_end_to_end.py::test_api_mode_extracts_json_ld_from_an_html_page |
| 7A-08 | Add coverage for: API authentication. | Tested | test_api_requests.py; test_api_e2e.py; test_end_to_end.py::test_api_mode_requires_authentication_and_paginates_with_a_page_param; test_api_ui.py::test_the_basic_login_is_written_as_a_header_from_two_plain_boxes |
| 7A-09 | Add coverage for: API pagination. | Tested | test_api_spider.py; test_end_to_end.py::test_api_mode_paginates_with_a_cursor; test_api_e2e.py |
| 7A-10 | Add coverage for: File imports. | Tested | test_files_importer.py; test_files_worker.py; test_files_ui.py; test_imports_ui.py; test_workspace_files.py |
| 7A-11 | Add coverage for: ZIP safety. | Tested | test_files_safezip.py; test_files_guards.py; test_files_xlsx.py |
| 7A-12 | Add coverage for: PDF extraction. | Tested | test_files_pdf.py; test_files_importer.py::test_the_pdf_report_gives_all_of_its_hundred_rows_without_the_repeated_headers |
| 7A-13 | Add coverage for: Browser sessions. | Tested | test_profiles.py |
| 7A-14 | Add coverage for: Session expiration. | Tested | test_profiles.py::test_status_and_reauthentication; test_profiles.py::test_cookie_expiry_and_missing_key_preserve_other_secrets; test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat |
| 7A-15 | Add coverage for: CAPTCHA detection. | Tested | test_engine.py::test_challenge_pages_are_recognised; test_recovery.py::test_manual_verification_requires_confirmation_and_stops_on_repeat; test_no_evasion.py; a challenge page is recognised and the run stops for a person; nothing tries to solve it |
| 7A-16 | Add coverage for: Rate limiting. | Tested | test_ratelimit.py; test_meter.py::test_api_rate_and_attempts_in_browser |
| 7A-17 | Add coverage for: robots.txt handling. | Tested | test_end_to_end.py::test_robots_txt_is_obeyed; test_end_to_end.py::test_smart_mode_still_respects_robots_txt; test_diagnostics.py::test_restriction_download |
| 7A-18 | Add coverage for: Duplicate removal. | Tested | test_run_integrity.py::test_concurrent_duplicates_count_once; test_meter.py::test_duplicate_accounting_and_deletion; test_files_importer.py::test_exact_duplicates_are_skipped_by_default; test_clean.py::test_project_filter_deduplicate_and_sort; test_url_normalization.py |
| 7A-19 | Add coverage for: Job recovery. | Tested | test_recovery.py; test_recovery_order.py; test_run_integrity.py; test_process_cleanup.py::test_crash_restart_preserves_committed_page |
| 7A-20 | Add coverage for: Scheduling. | Tested | test_schedules.py; test_end_to_end.py::test_scheduled_scrapers_run_by_themselves; test_end_to_end.py::test_overlapping_schedule_does_not_drift_or_skip |
| 7A-21 | Add coverage for: Data exports. | Tested | test_advanced_exports.py; test_crm_export.py; test_explorer.py::test_cross_page_selection_and_download; test_engine.py::test_exports_cannot_inject_spreadsheet_formulas |
| 7A-22 | Add coverage for: Secret redaction. | Tested | test_redact.py; test_vault.py; test_secret_flow.py; test_secrets_api.py; test_engine.py::test_secrets_are_hidden_from_logs |
| 7A-23 | Add coverage for: SSRF protection. | Tested | test_netguard.py; test_network_engine.py; test_browser_guard.py; test_single_door.py; test_delivery.py::test_no_private_or_mixed; test_tls.py |
| 7A-24 | Add coverage for: AI output validation. | Tested | test_assistant.py::test_model_has_no_execution_or_arbitrary_attribute_channel; test_engine.py::test_ai_reply_is_parsed_and_validated; test_ai_settings.py |
| 7A-25 | Add coverage for: Workflow execution. | Tested | test_workflow.py; test_workflow_map.py |
| 7A-26 | Add coverage for: Dashboard functionality. | Tested | test_navigation.py; test_overview.py; test_guided.py; test_explorer.py; test_appearance.py; test_meter.py::test_the_live_screen_follows_a_run_that_is_still_running |
| 7A-27 | Run all tests and report actual results. | Tested | Final Windows run after 528f7e7: 1896 passed, 13 skipped, 0 failed. See TEST_REPORT.md. |

## Milestone 7B: Real-world website testing

Status: **In progress** (plan, line 1300)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7B-01 | Do not rely exclusively on practice websites. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-02 | Use permitted real-world sources covering: Static HTML lists. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md: books.toscrape.com read with the HTTP engine, 2 pages, 40 rows, 8.34 s |
| 7B-03 | Use permitted real-world sources covering: JavaScript-rendered websites. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md: quotes.toscrape.com/js read with Chromium, 10 quotations |
| 7B-04 | Use permitted real-world sources covering: HTML tables. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-05 | Use permitted real-world sources covering: Numbered pagination. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-06 | Use permitted real-world sources covering: Next-button pagination. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md: books.toscrape.com, two pages through its Next button |
| 7B-07 | Use permitted real-world sources covering: Infinite scrolling. | Tested | TEST_REPORT.md, section 'Phase 7B navigation'; live run recorded in TEST_REPORT.md: quotes.toscrape.com/scroll, two scrolls, 30 complete rows in 18.28 s |
| 7B-08 | Use permitted real-world sources covering: Load More buttons. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-09 | Use permitted real-world sources covering: Listing and detail pages. | Tested | TEST_REPORT.md, section 'Phase 7B navigation'; live run recorded in TEST_REPORT.md: books.toscrape.com listing and one detail page merged into one row |
| 7B-10 | Use permitted real-world sources covering: Public JSON APIs. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md: the USGS earthquake feed, 236 records, 8.14 s |
| 7B-11 | Use permitted real-world sources covering: Government CSV datasets. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-12 | Use permitted real-world sources covering: Downloadable ZIP datasets. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-13 | Use permitted real-world sources covering: PDF extraction. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-14 | Use permitted real-world sources covering: Authorized login sessions. | Blocked | Live login requires an authorized test account and permitted manual verification. Synthetic session tests passed. |
| 7B-15 | Use permitted real-world sources covering: API authentication. | Tested | USDA FoodData Central published demo key. Detection and 50 rows passed with masked settings and output. NASA demo service returned 503 and timed out. See LIVE_RESULTS.md. |
| 7B-16 | Use permitted real-world sources covering: Optional DataImpulse connectivity. | Blocked | DataImpulse is optional and requires an authorized account. Offline proxy tests only. |
| 7B-17 | Potential sources: Books to Scrape. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md |
| 7B-18 | Potential sources: Quotes to Scrape. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; live run recorded in TEST_REPORT.md: the JavaScript version and the scrolling version |
| 7B-19 | Potential sources: Wikipedia public tables. | Blocked | Wikipedia requires an informative agent with operator contact. No contact supplied for publication. Other live HTML tables passed. |
| 7B-20 | Potential sources: OpenStreetMap Overpass API. | Blocked | Overpass robots rules disallowed the interpreter. The live case skipped before the target request. |
| 7B-21 | Potential sources: GitHub official API. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-22 | Potential sources: US government open-data portals. | Tested | USGS CSV and JSON, Census county ZIP, USDA FoodData Central and two NYC Open Data projections. See LIVE_RESULTS.md. |
| 7B-23 | Potential sources: Authorized business directories. | Blocked | No specific authorized directory supplied. Public business licence categories tested separately on NYC Open Data. |
| 7B-24 | Potential sources: Public business license datasets. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-25 | Potential sources: Authorized public property datasets. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-26 | Include everyday real-world sources in addition to practice sites. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7B-27 | Verify access permissions before testing. | Tested | TEST_REPORT.md, section 'Phase 7B public sources'; test_live_report.py; every live case reads robots.txt first and is skipped, not forced, when the page is not permitted; every case keeps robots checking on and waits two seconds between requests |
| 7B-28 | Use controlled local fixtures for CAPTCHA, rate limits, authentication failures and access-denied scenarios. | Tested | test_end_to_end.py::test_refusals_are_reported_as_blocked; test_engine.py::test_challenge_pages_are_recognised; test_ratelimit.py; test_diagnostics.py; test_api_requests.py; test_profiles.py; CAPTCHA pages, rate limits, sign-in failures and access denied are all tested on controlled local servers |
| 7B-29 | Do not intentionally trigger protections on third-party websites. | Implemented | The live cases are single, slow requests (a two-second delay, robots checking on); nothing tries to provoke a protection on a third-party site, and tests/test_no_evasion.py keeps evasion code out of the app |
| 7B-30 | For each test, record: Source URL. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the source address; earlier live results in TEST_REPORT.md have most of these |
| 7B-31 | For each test, record: Extraction engine. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the engine; earlier live results in TEST_REPORT.md have most of these |
| 7B-32 | For each test, record: Extracted fields. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the extracted fields; earlier live results in TEST_REPORT.md have most of these |
| 7B-33 | For each test, record: Pages processed. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the pages processed; earlier live results in TEST_REPORT.md have most of these |
| 7B-34 | For each test, record: Records extracted. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the records extracted; earlier live results in TEST_REPORT.md have most of these |
| 7B-35 | For each test, record: Execution time. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the execution time; earlier live results in TEST_REPORT.md have most of these |
| 7B-36 | For each test, record: Expected result. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the expected result; earlier live results in TEST_REPORT.md have most of these |
| 7B-37 | For each test, record: Actual result. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the actual result; earlier live results in TEST_REPORT.md have most of these |
| 7B-38 | For each test, record: Pass or fail. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the pass or fail; earlier live results in TEST_REPORT.md have most of these |
| 7B-39 | For each test, record: Known limitations. | Tested | test_live_report.py; the results table written by tests/live_sources.py (set SCRAPEDESK_LIVE_REPORT) has a column for the known limitations; earlier live results in TEST_REPORT.md have most of these |
| 7B-40 | Never claim a successful live test unless it actually occurred. | Tested | test_live_report.py::test_a_site_that_was_not_tried_is_written_as_not_run_and_never_as_a_pass; a skipped site is written as 'not run'; times and counts are never invented |

## Milestone 7C: Performance benchmarking

Status: **In progress** (plan, line 1357)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7C-01 | Measure: Static HTTP extraction speed. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; static HTML: 357.1 rows/min on the local practice shop, 3 trials, Windows PC |
| 7C-02 | Measure: Browser extraction speed. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; Chromium: 105.5 rows/min on the same pages |
| 7C-03 | Measure: API extraction speed. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; cursor API: 159.0 rows/min on the local practice API |
| 7C-04 | Measure: File import performance. | Tested | tests/benchmark_workflows.py::test_data_file_imports; TEST_REPORT.md, section 'Phase 7C data file import benchmark (Linux)'; one trial per file kind on Linux, not on Windows |
| 7C-05 | Measure: Memory consumption. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; peak memory of the worker tree: 119.5 MiB static, 578.6 MiB Chromium, 119.1 MiB API |
| 7C-06 | Measure: CPU usage. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; CPU seconds: 2.02 static, 4.53 Chromium, 1.67 API |
| 7C-07 | Measure: Records collected per minute. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; rows per minute from the median trial |
| 7C-08 | Measure: Duplicate detection accuracy. | Tested | Exact-row contract only. Controlled 100000 unique rows retained and 10000 exact repeats rejected. No fuzzy matching claim. |
| 7C-09 | Measure: Large dataset handling. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; 100,000 distinct rows kept, integrity and foreign-key checks passed, a filter and sort at offset 5,000 took 1.265 s |
| 7C-10 | Measure: Job recovery reliability. | Tested | Windows HTTP, API cursor and Chromium restart tests retained committed rows and checked duplicate counts and integrity. Limited trials, no reliability percentage inferred. |
| 7C-11 | Compare Scrapy and Playwright under appropriate controlled conditions. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; Scrapy (static) and Playwright (Chromium) on identical pages: same rows, 3.4 times the time and 4.8 times the memory for Chromium |
| 7C-12 | Document the results. | Tested | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; LIMITATIONS.md, section 'Scope' |

## Milestone 7D: Security review

Status: **In progress** (plan, line 1376)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7D-01 | Perform a comprehensive security audit. | Implemented | SECURITY.md, section 'Security audit of this build'; every area below has a row in the audit table; it is a review by the developer's assistant, not an independent audit (see 7G) |
| 7D-02 | Review: Authentication. | Implemented | SECURITY.md, section 'Security audit of this build'; test_security_basics.py::test_a_change_needs_the_dashboards_own_header; no accounts, by design: a single-user tool on the owner's computer. Sign-ins to other sites are covered by 7D-07 and 7D-08 |
| 7D-03 | Review: Local application exposure. | Tested | test_security_basics.py::test_the_dashboard_listens_on_this_computer_only_unless_the_owner_says_otherwise; test_security_basics.py::test_a_request_for_any_other_host_name_is_refused; test_security_basics.py::test_the_page_refuses_inline_scripts_framing_and_other_origins; Linux; a hand-typed uvicorn command skips the launcher's address check, and the host-name allowlist is then the barrier (REVIEW_GUIDE) |
| 7D-04 | Review: SSRF. | Tested | test_netguard.py::test_private_and_local_destinations_are_refused; test_netguard.py::test_a_name_is_refused_if_any_of_its_addresses_is_not_public; test_netguard.py::test_a_connection_goes_to_the_checked_address_with_one_lookup_only; test_single_door.py::test_nothing_reaches_the_internet_except_through_the_guarded_modules; test_browser_guard.py::test_chromium_cannot_reach_private_places_from_a_page; test_files_fetch.py::test_addresses_on_this_computer_or_private_networks_are_refused_before_any_connection |
| 7D-05 | Review: URL validation. | Tested | test_netguard.py::test_malformed_and_unsupported_addresses_are_refused; test_netguard.py::test_unusual_ways_of_writing_an_ip_address_are_understood; test_url_normalization.py |
| 7D-06 | Review: Redirect handling. | Tested | test_netguard.py::test_every_redirect_is_checked_before_it_is_followed; test_netguard.py::test_a_redirect_loop_ends; test_netguard.py::test_keys_are_dropped_when_a_redirect_leaves_the_site; test_browser_guard.py::test_chromium_does_not_follow_a_redirect_to_a_private_place; test_files_fetch.py::test_a_redirect_to_a_private_address_is_refused |
| 7D-07 | Review: Secret storage. | Tested | test_vault.py; test_secret_flow.py; test_secrets_api.py::test_a_new_scraper_keeps_its_keys_encrypted_and_shows_only_a_placeholder; test_migrations.py::test_old_plain_text_keys_end_up_encrypted_and_nowhere_else; the operating system's store is used when there is one; the file fallback keeps its key beside the data, and saved rows are not encrypted (SECURITY.md) |
| 7D-08 | Review: Session storage. | Tested | test_profiles.py::test_profiles_encrypted_isolated_and_revoked; test_profiles.py::test_session_proxy_rejects_other_hosts_and_plain_http; test_browser_view.py::test_a_run_that_uses_a_saved_sign_in_session_is_never_photographed; tested against a synthetic sign-in site; no real sign-in site was ever used |
| 7D-09 | Review: Log redaction. | Tested | test_redact.py; test_secrets_api.py::test_the_run_log_hides_keys_even_if_a_log_file_has_one; test_secret_flow.py::test_a_run_message_is_cleaned_before_it_is_saved |
| 7D-10 | Review: File upload validation. | Tested | test_files_sniff.py::test_the_content_decides_not_the_name; test_files_store.py::test_the_stored_name_never_comes_from_the_person; test_files_store.py::test_an_upload_over_the_limit_is_refused_and_nothing_is_kept; test_api_files.py::test_an_upload_over_the_limit_is_refused_while_it_arrives_and_nothing_is_kept; test_api_files.py::test_a_file_that_is_not_data_is_refused_and_not_kept; test_api_files.py::test_names_that_try_to_escape_the_folder_are_only_labels; Linux only; not run on Windows |
| 7D-11 | Review: ZIP extraction. | Tested | test_files_safezip.py; test_api_files.py::test_a_zip_bomb_is_refused_before_anything_is_unpacked |
| 7D-12 | Review: XML processing. | Tested | test_files_xml.py::test_the_billion_laughs_is_refused; test_files_xml.py::test_an_external_entity_never_reads_a_local_file; test_files_xml.py::test_an_external_dtd_is_not_fetched; test_files_xlsx.py::test_xml_entities_in_a_workbook_are_refused; test_files_xlsx.py::test_the_xml_parser_used_is_the_defused_one |
| 7D-13 | Review: SQL injection. | Tested | test_itemquery.py::test_a_sort_column_can_not_be_used_to_inject_sql; test_itemquery.py::test_sql_and_python_agree_on_every_test_and_every_odd_column_name; test_advanced_exports.py::test_xml_and_sqlite_unsafe_names_round_trip |
| 7D-14 | Review: XSS. | Tested | test_security_basics.py::test_scraped_text_is_only_ever_put_into_the_page_as_text; test_security_basics.py::test_the_page_refuses_inline_scripts_framing_and_other_origins; test_dashboard_privacy.py::test_opening_run_does_not_fetch_scraped_images |
| 7D-15 | Review: CSRF where applicable. | Tested | test_security_basics.py::test_a_change_needs_the_dashboards_own_header; test_security_basics.py::test_a_request_for_any_other_host_name_is_refused; applies in this form: there are no cookies or logins to ride on, and a page on another website cannot add the custom header |
| 7D-16 | Review: Spreadsheet formula injection. | Tested | test_engine.py::test_exports_cannot_inject_spreadsheet_formulas; test_crm_export.py::test_spreadsheet_formulas_in_scraped_names_are_never_live_in_the_crm_file; test_api_files.py::test_a_formula_looking_cell_is_never_a_live_formula_in_an_export; test_files_xlsx.py::test_a_formula_is_never_evaluated |
| 7D-17 | Review: AI prompt injection. | Tested | test_assistant.py::test_structure_does_not_include_values_links_or_instructions; test_assistant.py::test_model_has_no_execution_or_arbitrary_attribute_channel; test_engine.py::test_ai_reply_is_parsed_and_validated; test_engine.py::test_page_is_simplified_before_sending_to_ai; a hostile page can still make the suggestions worse; no model was used live |
| 7D-18 | Review: Dependency vulnerabilities. | Tested | Installed graph checked against PyPI. 89 verified, one advisory on Pillow ImageMath with no patched release listed. See SECURITY.md. |
| 7D-19 | Review: Resource exhaustion. | Tested | test_netguard.py::test_a_response_is_cut_off_at_the_size_limit_while_it_streams; test_browser_cap.py; test_runtime_limit.py; test_files_guards.py; test_files_safezip.py::test_a_zip_bomb_is_refused_by_its_declared_size; test_files_xml.py::test_a_big_file_is_read_in_constant_memory; test_api_files.py::test_an_import_stops_at_the_row_limit_and_says_so |
| 7D-20 | Review: Browser process cleanup. | Tested | test_process_cleanup.py; test_browser_cap.py::test_concurrent_oversize_teardown_preserves_sibling_and_reaps_chromium; the forced-kill case is skipped on Windows |
| 7D-21 | Bind the local application to localhost by default. | Tested | test_security_basics.py::test_the_dashboard_listens_on_this_computer_only_unless_the_owner_says_otherwise; test_security_basics.py::test_a_start_on_this_computer_is_allowed_without_a_word |
| 7D-22 | Do not expose the dashboard publicly without appropriate authentication and security controls. | Tested | test_security_basics.py::test_a_start_that_would_put_the_dashboard_on_a_network_is_refused; test_security_basics.py::test_the_launcher_refuses_a_network_address_before_it_creates_or_starts_anything; test_security_basics.py::test_the_owner_can_choose_a_network_address_on_purpose_and_is_warned_every_time; no login is built in: the start-up refusal is the control, the opt-in prints a warning, and SECURITY.md says to put your own login and HTTPS in front |
| 7D-23 | Ensure GitHub excludes: .env files. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; test_security_basics.py::test_the_example_settings_file_holds_no_real_value |
| 7D-24 | Ensure GitHub excludes: API keys. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; test_security_basics.py::test_no_project_file_holds_something_shaped_like_a_key_or_a_private_key; the scan reports file and line only |
| 7D-25 | Ensure GitHub excludes: Proxy credentials. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; test_security_basics.py::test_the_example_settings_file_holds_no_real_value; the proxy address lives in .env, which is ignored |
| 7D-26 | Ensure GitHub excludes: Browser session files. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; cookies*.json, storageState*.json, .auth/, browser-profiles/ and data/ are ignored; saved sessions in the database are encrypted |
| 7D-27 | Ensure GitHub excludes: Authentication tokens. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; token.json, auth.json, credentials*.json and .env* are ignored |
| 7D-28 | Ensure GitHub excludes: Private datasets. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; datasets/, private/, exports/, downloads/ and *.csv, *.xlsx, *.xls, *.jsonl, *.ndjson, *.zip are ignored |
| 7D-29 | Ensure GitHub excludes: Sensitive databases. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; *.db, *.sqlite*, backups/ and data/ are ignored |
| 7D-30 | Ensure GitHub excludes: Virtual environments. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; .venv/ and venv/ are ignored |
| 7D-31 | Ensure GitHub excludes: Sensitive logs. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; *.log, *.har and data/ (which holds the run logs) are ignored |
| 7D-32 | Update .gitignore and .env.example. | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; test_security_basics.py::test_the_example_settings_file_holds_no_real_value; venv/ and the network-address settings were added in this session; on the PC a Git-only test also lists any tracked file that the rules ignore |

## Milestone 7E: Graduation project documentation

Status: **Implemented** (plan, line 1420)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7E-01 | Create or update: README.md | Implemented | README.md, section 'Start it'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-02 | Create or update: ARCHITECTURE.md | Implemented | ARCHITECTURE.md, section 'Parts'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-03 | Create or update: INSTALLATION.md | Implemented | INSTALLATION.md, section 'Rehearse a clean Linux installation'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-04 | Create or update: USER_GUIDE.md | Implemented | USER_GUIDE.md, section 'Data imports page'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-05 | Create or update: API_DOCUMENTATION.md | Implemented | API_DOCUMENTATION.md, section 'Monitor and recover'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-06 | Create or update: SECURITY.md | Implemented | SECURITY.md, section 'Security audit of this build'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-07 | Create or update: TEST_REPORT.md | Implemented | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-08 | Create or update: DATABASE_SCHEMA.md | Implemented | DATABASE_SCHEMA.md, section 'Local data model'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-09 | Create or update: LIMITATIONS.md | Implemented | LIMITATIONS.md, section 'Not built, on purpose or not yet'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-10 | Create or update: CHANGELOG.md | Implemented | CHANGELOG.md, section 'Unreleased'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-11 | Create or update: PROGRESS.md | Implemented | PROGRESS.md, section 'Phase 2F data files integrated after 8f4133e'; test_docs.py::test_every_document_the_plan_names_exists_and_says_something |
| 7E-12 | Include: Project introduction. | Implemented | GRADUATION_REPORT.md, section 'Research problem and objective'; README.md, section 'Start it' |
| 7E-13 | Include: Problem statement. | Implemented | GRADUATION_REPORT.md, section 'Research problem and objective' |
| 7E-14 | Include: Project objectives. | Implemented | GRADUATION_REPORT.md, section 'Research problem and objective' |
| 7E-15 | Include: Project scope. | Implemented | LIMITATIONS.md, section 'Scope of the development build'; GRADUATION_REPORT.md, section 'Research problem and objective' |
| 7E-16 | Include: Functional requirements. | Implemented | GRADUATION_REPORT.md, section 'Requirements and observable evidence' |
| 7E-17 | Include: Non-functional requirements. | Implemented | GRADUATION_REPORT.md, section 'Requirements and observable evidence'; the paragraph under the requirements table |
| 7E-18 | Include: System architecture. | Implemented | ARCHITECTURE.md, section 'Parts'; ARCHITECTURE.md, section 'What happens in a run' |
| 7E-19 | Include: Use case diagrams. | Tested | GRADUATION_REPORT.md, section 'Use cases'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; a Mermaid flowchart in use-case style, because Mermaid has no UML use-case notation |
| 7E-20 | Include: Entity relationship diagram. | Tested | DATABASE_SCHEMA.md, section 'Local data model'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; Mermaid erDiagram |
| 7E-21 | Include: Sequence diagrams. | Tested | ARCHITECTURE.md, section 'What happens in a run'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; Mermaid sequenceDiagram |
| 7E-22 | Include: Activity diagrams. | Tested | GRADUATION_REPORT.md, section 'Activity diagram'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; a Mermaid flowchart in activity-diagram style |
| 7E-23 | Include: Component diagrams. | Tested | ARCHITECTURE.md, section 'Parts'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; a Mermaid flowchart of the components |
| 7E-24 | Include: Data flow diagrams. | Tested | GRADUATION_REPORT.md, section 'Data flow and trust boundaries'; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading |
| 7E-25 | Include: Database design. | Implemented | DATABASE_SCHEMA.md, section 'Local data model'; DATABASE_SCHEMA.md, section 'Constraints and retention'; DATABASE_SCHEMA.md, section 'Consistency and recovery' |
| 7E-26 | Include: Technology justification. | Implemented | GRADUATION_REPORT.md, section 'Technology choices'; ARCHITECTURE.md, section 'Design decisions' |
| 7E-27 | Include: Security considerations. | Implemented | SECURITY.md, section 'Security audit of this build'; ARCHITECTURE.md, section 'Security and ethics' |
| 7E-28 | Include: Testing methodology. | Implemented | GRADUATION_REPORT.md, section 'Testing, evaluation and ethics'; ARCHITECTURE.md, section 'Testing' |
| 7E-29 | Include: Performance evaluation. | Implemented | TEST_REPORT.md, section 'Phase 7C controlled Windows benchmark'; TEST_REPORT.md, section 'Phase 7C data file import benchmark (Linux)'; one Windows benchmark of the three engines and one Linux measurement of file imports, one trial each for the files |
| 7E-30 | Include: Ethical and legal considerations. | Implemented | README.md, section 'Use it responsibly'; SECURITY.md, section 'Operating boundary'; GRADUATION_REPORT.md, section 'Testing, evaluation and ethics' |
| 7E-31 | Include: Known limitations. | Implemented | LIMITATIONS.md, section 'Checked less than the rest'; README.md, section 'What it does not do'; ARCHITECTURE.md, section 'Limitations and future work' |
| 7E-32 | Include: Future improvements. | Implemented | ARCHITECTURE.md, section 'Limitations and future work' |
| 7E-33 | Use Mermaid diagrams where appropriate. | Tested | test_docs.py::test_every_diagram_is_a_closed_mermaid_block_of_a_known_kind; test_docs.py::test_each_kind_of_diagram_the_plan_asks_for_is_under_its_own_heading; test_docs.py::test_every_link_between_documents_leads_to_a_file_and_a_heading_that_exist |
| 7E-34 | Explain the code and architecture clearly enough that I can understand and defend the project in front of university examiners. | Implemented | ARCHITECTURE.md, section 'Questions an examiner may ask'; REVIEW_GUIDE.md, section 'Trace a run'; whether it is clear enough to defend in front of examiners is for you to judge |

## Milestone 7F: Installation and deployment

Status: **In progress** (plan, line 1464)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7F-01 | Preserve the simple Windows startup experience. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; Windows, at commit 78b1043; repeat on the final tree (PC_TEST_GUIDE G3) |
| 7F-02 | Users should be able to: 1. Clone or download the project. | Implemented | README.md, section 'Start it' |
| 7F-03 | Users should be able to: 2. Double-click start.bat. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; Windows, 78b1043: the real start.bat was run through cmd.exe by a test, not double-clicked by a person |
| 7F-04 | Users should be able to: 3. Install required dependencies automatically. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; INSTALLATION.md, section 'Rehearse a clean Linux installation'; Windows at 78b1043; Linux (Ubuntu 24.04, Python 3.14.6) with tests/linux_install.py in this session |
| 7F-05 | Users should be able to: 4. Install Playwright browser dependencies. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; Windows at 78b1043 with an isolated Chromium download; the Linux run reused the Chromium already installed, so its download step was not exercised |
| 7F-06 | Users should be able to: 5. Start the application. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; INSTALLATION.md, section 'Rehearse a clean Linux installation'; the dashboard answered /api/meta in both rehearsals |
| 7F-07 | Users should be able to: 6. Open the dashboard automatically. | Implemented | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; opening the page is tested through a headless-browser stand-in; the Windows default-browser association was never tried |
| 7F-08 | Provide: Windows installation. | Tested | TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043'; INSTALLATION.md, section 'If setup fails'; Windows at commit 78b1043 |
| 7F-09 | Provide: Linux installation. | Tested | INSTALLATION.md, section 'Rehearse a clean Linux installation'; INSTALLATION.md, section 'Linux and macOS'; one run on Ubuntu 24.04 in the cloud workspace with Python 3.14.6; no other Linux system |
| 7F-10 | Provide: macOS installation. | Implemented | INSTALLATION.md, section 'Linux and macOS'; the same bash start.sh steps, never run on macOS |
| 7F-11 | Provide: Optional Docker deployment. | Blocked | No Dockerfile is provided. The cloud workspace has no container runtime, so an image could not be built or run here, and an untested Dockerfile would be a guess. INSTALLATION.md says no supported image is shipped |
| 7F-12 | Provide: Dependency version management. | Tested | test_advisories.py; exact pins in requirements.txt and requirements-dev.txt, the advisory script and the install guide's 'Dependencies, backup and restore' section |
| 7F-13 | Provide: Database migrations. | Tested | test_migrations.py; INSTALLATION.md, section 'Dependencies, backup and restore' |
| 7F-14 | Provide: Troubleshooting instructions. | Implemented | INSTALLATION.md, section 'If setup fails' |
| 7F-15 | Provide: Backup and restore instructions. | Implemented | INSTALLATION.md, section 'Dependencies, backup and restore'; DATABASE_SCHEMA.md, section 'Consistency and recovery'; written steps for a backup and a rehearsed restore; no automated restore test |
| 7F-16 | Provide: Secure settings configuration. | Tested | test_security_basics.py::test_the_example_settings_file_holds_no_real_value; test_migrations.py::test_start_up_warns_when_the_test_only_exemption_is_on; test_migrations.py::test_start_up_explains_a_problem_with_the_secret_store_in_one_sentence; test_security_basics.py::test_a_start_that_would_put_the_dashboard_on_a_network_is_refused; .env.example lists every setting with no value; a wrong setting is reported at start-up |
| 7F-17 | Test Windows installation on the actual local environment where available. | Tested | Clean Windows install and startup passed on retry after a Chromium download reset. See TEST_REPORT.md. |
| 7F-18 | Do not claim other operating systems were tested unless they were. | Implemented | LIMITATIONS.md, section 'Checked less than the rest'; INSTALLATION.md, section 'Linux and macOS'; the documents name the one Linux system tried and say that macOS was not |

## Milestone 7G: Independent Codex review

Status: **Implemented** (plan, line 1493)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7G-01 | Prepare the project for an independent code review. | Implemented | REVIEW_GUIDE.md, section 'Trace a run'; the package is ready; the review itself has not happened |
| 7G-02 | Create REVIEW_GUIDE.md containing: Project architecture. | Implemented | REVIEW_GUIDE.md, section 'Trace a run' |
| 7G-03 | Create REVIEW_GUIDE.md containing: Important source files. | Implemented | REVIEW_GUIDE.md, section 'Important source files' |
| 7G-04 | Create REVIEW_GUIDE.md containing: Recent modifications. | Implemented | REVIEW_GUIDE.md, section 'Recent changes worth comparing' |
| 7G-05 | Create REVIEW_GUIDE.md containing: Test commands. | Implemented | REVIEW_GUIDE.md, section 'Test commands'; REVIEW_GUIDE.md, section 'Reproduce on Windows' |
| 7G-06 | Create REVIEW_GUIDE.md containing: Known security concerns. | Implemented | REVIEW_GUIDE.md, section 'Known security concerns' |
| 7G-07 | Create REVIEW_GUIDE.md containing: Known limitations. | Implemented | REVIEW_GUIDE.md, section 'Known limitations' |
| 7G-08 | Create REVIEW_GUIDE.md containing: Areas requiring independent verification. | Implemented | REVIEW_GUIDE.md, section 'Questions requiring independent evidence' |
| 7G-09 | Do not assume that you can directly access or control Codex. | Implemented | REVIEW_GUIDE.md, section 'Reproduce on Windows'; the guide is written to be handed over by you; nothing assumes access to Codex |
| 7G-10 | Fix confirmed issues identified during the independent review. | Tested | Package review fixed direct ASGI access and file redirect checks. See SECURITY.md and the targeted regression results in TEST_REPORT.md. |

## Milestone 7H: Final release

Status: **In progress** (plan, line 1515)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| 7H-01 | Prepare the final version of ScrapeDesk 2.0. | In progress | The recovered Windows build passed offline regression. Account-dependent checks and final release authorization remain open. |
| 7H-02 | Include: Complete source code. | Implemented | All source is in the local branch feature/scrapedesk-v2; nothing was pushed |
| 7H-03 | Include: Working application. | Tested | TEST_REPORT.md, section 'Final Linux regression'; TEST_REPORT.md, section 'Linux installation test after 528f7e7' (clean installation, dashboard opened in Chromium, Ubuntu 24.04); on Windows the application was installed and started at older commits only (TEST_REPORT.md, section 'Phase 7F clean Windows installation after 78b1043') |
| 7H-04 | Include: Database migrations. | Tested | test_migrations.py; test_files_store.py |
| 7H-05 | Include: Automated tests. | Tested | Final Windows run after 528f7e7: 1896 passed, 13 skipped, 0 failed. See TEST_REPORT.md. |
| 7H-06 | Include: Real-world test report. | Tested | Windows public tests in tests/live_sources.py and tests/live_datasets.py. See LIVE_RESULTS.md for individual fields, limits, counts, times and outcomes. |
| 7H-07 | Include: Security report. | Implemented | SECURITY.md, section 'Security audit of this build' |
| 7H-08 | Include: Installation scripts. | Tested | test_security_basics.py::test_a_start_that_would_put_the_dashboard_on_a_network_is_refused; start.bat, start.sh and launch.py; the clean-install rehearsals are listed under 7F |
| 7H-09 | Include: User guide. | Implemented | USER_GUIDE.md, section 'Data imports page'; README.md, section 'Start it' |
| 7H-10 | Include: Graduation documentation. | Implemented | GRADUATION_REPORT.md, section 'Research problem and objective'; GRADUATION_REPORT.md, section 'Remaining evaluation' |
| 7H-11 | Include: Example scraper configurations. | Tested | Windows verified the loader and its repeat behavior, practice workflows, all three saved public examples and ten regenerated Chromium screenshots. See TEST_REPORT.md. |
| 7H-12 | Include: Demo workflows. | Tested | Windows verified the loader and its repeat behavior, practice workflows, all three saved public examples and ten regenerated Chromium screenshots. See TEST_REPORT.md. |
| 7H-13 | Include: Screenshots of actual functionality. | Tested | Windows verified the loader and its repeat behavior, practice workflows, all three saved public examples and ten regenerated Chromium screenshots. See TEST_REPORT.md. |
| 7H-14 | Verify that no secrets or private datasets will be committed. | Tested | test_security_basics.py::test_no_project_file_holds_something_shaped_like_a_key_or_a_private_key; test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; plus, on the PC only, a test that lists any tracked file the ignore rules cover. Check git status before every commit all the same |
| 7H-15 | Prepare a release commit and version tag. | Blocked | A release tag needs your approval and none was requested. A tag is never created without it |
| 7H-16 | Do not push or publish the release until I approve it. | Implemented | Nothing was pushed, merged or tagged. Every commit is local on feature/scrapedesk-v2 |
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
| A-07 | Optional paid services are listed with setup steps in SERVICE_SETUP.md | Implemented | SERVICE_SETUP.md, section 'Optional provider assessment'; SERVICE_SETUP.md, section 'Proxy settings' |
| A-08 | CHECKLIST.md lists every requirement of DEVELOPMENT_PLAN.md with a status | Implemented | test_checklist_tool.py; every row has a status backed by a named test or document section; the file is edited only through scripts/checklist.py |
| A-09 | PROGRESS.md and CHANGELOG.md are updated at every milestone | In progress | PROGRESS.md, section 'Phase 7 finishing work after 528f7e7'; CHANGELOG.md, section 'Unreleased'; kept up to date at every step; a standing rule |
| A-10 | A meaningful local commit after every milestone; nothing is pushed or merged to main | In progress | PROGRESS.md, section 'Phase 7 finishing work after 528f7e7'; every commit is local, nothing is pushed or merged to main; a standing rule |
| A-11 | Targeted tests while working, the full suite at milestone boundaries | Tested | Final Windows run after 528f7e7: 1896 passed, 13 skipped, 0 failed. See TEST_REPORT.md. |
| A-12 | Tests that only the PC can run are written down as exact steps (PC_TEST_GUIDE.md) | Implemented | PC_TEST_GUIDE.md, section 'G. Checks added after the last Windows run (Phase 7)' |
| A-13 | No fake buttons, fake metrics or placeholder features | In progress | test_navigation.py::test_every_page_in_the_menu_opens_and_is_usable; no placeholder button is known; a standing rule, rechecked at each milestone |
| A-14 | No secrets, session files, private datasets or sensitive logs in Git | Tested | test_security_basics.py::test_git_is_told_to_leave_secrets_sessions_and_private_data_out; test_security_basics.py::test_the_ignore_rules_hold_in_a_brand_new_repository; test_security_basics.py::test_no_project_file_holds_something_shaped_like_a_key_or_a_private_key |
| A-15 | Final delivery report with every item listed in the authorization message | Completed | See FINAL_REPORT.md, GRADUATION_REPORT.md, REVIEW_GUIDE.md, TEST_REPORT.md and LIVE_RESULTS.md. Remaining verification limits are explicit. |
| A-16 | Phase 6 and 7 deliverables (REVIEW_GUIDE.md, graduation documents) are written | Completed | See FINAL_REPORT.md, GRADUATION_REPORT.md, REVIEW_GUIDE.md, TEST_REPORT.md and LIVE_RESULTS.md. Remaining verification limits are explicit. |
