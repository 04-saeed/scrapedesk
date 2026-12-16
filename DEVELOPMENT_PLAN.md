# MASTER PROMPT — ScrapeDesk 2.0

## 1. Your role

Act as a senior full-stack software engineer, Python developer, web scraping specialist, AI engineer, cybersecurity engineer, software tester and UI/UX designer.

Your task is to upgrade my existing ScrapeDesk application into a professional, intelligent, general-purpose web scraping platform suitable for my university graduation project.

I want a fully functional application, not a prototype, mockup or theoretical implementation.

The application should be comparable to a lightweight version of Octoparse, Apify, Browse AI and ParseHub.

## 2. Project information

- Project name: ScrapeDesk
- Local directory: C:\Users\dvd\Projects\scrapedesk
- GitHub repository: https://github.com/04-saeed/scrapedesk
- Operating system: Windows
- Primary programming language: Python
- Existing scraping technologies: Scrapy and Playwright
- Optional proxy provider: DataImpulse
- AI providers: Gemini, Ollama, OpenAI-compatible APIs
- My subscriptions: Claude Pro and ChatGPT Plus
- Development environment: Claude desktop application with access to my local project folder

My main objective is to build a platform that allows users without programming experience to extract structured data from authorized real websites.

Primary use cases:

- Business directories
- Public business contact information
- Authorized property datasets
- Government open data
- Product listings
- Real estate listings
- Job listings
- News websites
- Public tables
- REST APIs
- Downloadable datasets
- General-purpose website data extraction

The application should maximize website compatibility without claiming that every website can be scraped.

## 3. IMPORTANT: Recover previous development work

My computer was shut down while you were implementing Phase 2.

Phase 1 was previously completed, and all 43 existing automated tests passed.

Do not restart the project from scratch.

Before implementing anything:

1. Inspect the entire existing project.
2. Inspect Git status.
3. Inspect Git commit history.
4. Identify the current development branch.
5. Review changes made during the interrupted session.
6. Identify completed, partially completed and untouched features.
7. Identify incomplete or broken code.
8. Run all existing and newly added tests.
9. Identify regressions.
10. Verify whether the application starts successfully.
11. Preserve all working changes.
12. Create or update PROGRESS.md.

The previous audit identified:

- 43 passing automated tests.
- Existing robots.txt handling.
- AutoThrottle and basic retries.
- Heuristic and AI-assisted selector detection.
- Manual CSS selector configuration.
- CSV, Excel and JSON exports.
- Spreadsheet formula injection protection.
- Change detection.
- Secrets-redacted logging.
- Dashboard activity chart.
- Orphaned log files when deleting a scraper during execution.
- Schedule drift when runs overlap their scheduled intervals.
- Possible orphaned Chromium processes during forced termination.
- Missing SSRF protection.
- Incomplete secret redaction.
- Missing deep scraping.
- Missing persistent authenticated browser sessions.
- Missing CAPTCHA pause and resume handling.
- Missing interrupted-job recovery.
- Missing JSON/API extraction.
- Missing official platform API connectors.
- Missing dedicated email and phone extraction.

Verify these findings against the current source code instead of assuming they remain accurate.

## 4. Permanent development progress system

Create PROGRESS.md in the project root.

It must contain:

- Current development phase.
- Current milestone.
- Completed features.
- Partially completed features.
- Remaining features.
- Modified files.
- Database migrations.
- Test results.
- Known bugs.
- Known limitations.
- Latest Git commit.
- Next development action.
- Required user decisions.
- Required external credentials or services.

Update this file after every completed milestone.

Also maintain CHANGELOG.md.

If the computer shuts down, the session ends or usage limits are reached, the next session must be able to resume by reading PROGRESS.md and Git history.

Never repeat completed work unnecessarily.

## 5. Development rules

Follow these rules throughout the project:

- Preserve the existing architecture wherever practical.
- Do not rebuild working features unnecessarily.
- Preserve existing scraper configurations and user data.
- Work on a separate development branch.
- Use feature/scrapedesk-v2 if it already exists.
- Do not overwrite unrelated files.
- Do not delete existing user data.
- Do not push to GitHub without my approval.
- Do not perform destructive Git operations without approval.
- Implement one milestone at a time.
- Test each milestone before starting another.
- Commit each successfully completed milestone.
- Fix regressions immediately.
- Never remove tests just to make the test suite pass.
- Do not create fake buttons or placeholder functionality.
- Do not fabricate test results.
- Clearly distinguish mock tests from real-world tests.
- Keep the application usable throughout development.
- Do not introduce unnecessary dependencies or infrastructure.
- Do not purchase services without my approval.
- Never ask me to share passwords or API keys in the conversation.

You may perform routine file modifications, dependency installation, local testing and non-destructive Git operations required for the approved phase.

Stop at the end of each major phase and wait for my approval.

Do not attempt to complete the entire roadmap in one session.

---

# PHASE 1 — Audit, recovery and stabilization

Status: Previously completed, but recovery verification is required.

## Milestone 1A: Recover interrupted work

- Inspect current files.
- Inspect previous changes.
- Inspect Git history.
- Run the current test suite.
- Identify completed Phase 2 features.
- Identify incomplete implementations.
- Verify application startup.
- Create PROGRESS.md.

## Milestone 1B: Architecture verification

Document the existing:

- Backend architecture.
- Frontend architecture.
- Database structure.
- Scraping engines.
- Job execution system.
- Scheduling system.
- API routes.
- Export system.
- AI integration.
- Proxy integration.
- Security protections.

Do not rewrite existing architecture unless necessary.

## Phase 1 acceptance criteria

- Current project state is documented.
- Existing changes are preserved.
- Test results are recorded.
- Current development branch is identified.
- The next unfinished milestone is identified.
- PROGRESS.md exists.

---

# PHASE 2 — Core scraping engine improvements

This is the highest-priority development phase.

## Milestone 2A: Bug fixes and security improvements

Fix the confirmed issues if they still exist:

- Orphaned log files when deleting active scrapers.
- Schedule drift when jobs overlap.
- Potential orphaned Chromium processes.
- Incomplete secret redaction.

Implement:

- URL validation.
- SSRF protection.
- Safe redirect handling.
- Blocking unauthorized private-network requests.
- Request timeouts.
- Configurable download limits.
- Secure environment variable handling.
- Safe error messages.
- Reliable browser cleanup.
- Proper cancellation of active scraping jobs.

Preserve existing security protections.

Run the full test suite and commit the milestone.

## Milestone 2B: Deep scraping

Implement multi-level website extraction.

The current scraper primarily extracts data from listing pages. Many websites contain additional information inside individual detail pages.

Example workflow:

Business directory → Business listing → Business detail page → Authorized business website.

Support:

- Listing-page extraction.
- Detail-page link detection.
- Individual detail-page extraction.
- Separate listing and detail selectors.
- Multiple extraction levels.
- Configurable crawl depth.
- URL normalization.
- Relative URL resolution.
- URL deduplication.
- Circular-link prevention.
- Same-domain restrictions.
- Explicitly authorized external domains.
- Maximum pages.
- Maximum records.
- Maximum runtime.
- Failed-page retry handling.
- Merging listing and detail-page information.

Allow users to configure fields such as:

- Business name.
- Public business phone number.
- Public business email.
- Website.
- Address.
- City.
- State.
- ZIP code.
- Country.
- Industry.
- Category.
- Description.
- Product name.
- Price.
- Rating.
- Public business social links.
- Source URL.
- Extraction timestamp.

Never fabricate missing values.

Add a detail-page extraction configuration to the existing scraper wizard.

Provide previews for listing and detail pages.

Test and commit the milestone.

## Milestone 2C: Smart Mode

Create a new intelligent extraction mode called Smart Mode.

Support four extraction engines:

### Engine A: Scrapy

Use for:

- Static HTML.
- Tables.
- Lists.
- Product pages.
- Business directories.
- Multi-page crawling.

### Engine B: Playwright

Use for:

- JavaScript-rendered websites.
- Single-page applications.
- Dynamic content.
- Search forms.
- Dropdown menus.
- Filters.
- Infinite scrolling.
- Load More buttons.

### Engine C: API and JSON

Use for:

- REST APIs.
- Authorized GraphQL APIs.
- JSON responses.
- JSON-LD.
- Embedded structured data.
- Official third-party APIs.

### Engine D: File and dataset importer

Use for:

- CSV.
- XLSX.
- JSON.
- XML.
- ZIP.
- PDF.
- TSV.

Smart Mode should:

1. Analyze the supplied URL.
2. Check applicable access restrictions.
3. Identify the content type.
4. Detect HTML tables and repeated elements.
5. Attempt lightweight HTTP extraction where appropriate.
6. Detect whether JavaScript rendering is required.
7. Switch to browser rendering when technically necessary and permitted.
8. Identify structured data.
9. Detect downloadable datasets.
10. Recommend official APIs when available.
11. Select the appropriate extraction engine.
12. Explain the selection to the user.

Do not switch engines to evade explicit access restrictions.

Detect when a page is merely a homepage, navigation menu or download directory instead of an actual data listing.

Test and commit the milestone.

## Milestone 2D: Advanced pagination

Improve pagination support for:

- Next buttons.
- Numbered pages.
- Previous and next navigation.
- URL page parameters.
- Offset-based pagination.
- Cursor-based API pagination.
- Load More buttons.
- Infinite scrolling.
- Dynamic JavaScript pagination.

Implement:

- Automatic pagination detection.
- Manual pagination overrides.
- Repeated-page detection.
- Duplicate-record prevention.
- Disabled-button detection.
- End-of-results detection.
- Configurable page limits.
- Configurable record limits.
- Pagination progress reporting.

Prevent infinite loops and unnecessary requests.

Test and commit the milestone.

## Milestone 2E: API and JSON extraction

Create a dedicated API extraction interface.

Support:

- GET requests.
- Authorized POST requests.
- REST APIs.
- Authorized GraphQL endpoints.
- Nested JSON objects.
- JSON arrays.
- JSON-LD.
- Embedded structured data.
- Configurable request headers.
- Query parameters.
- Request bodies.
- API keys.
- Bearer tokens.
- Supported authentication methods.
- Cursor pagination.
- Offset pagination.
- Page-number pagination.

Create a visual JSON tree viewer.

Allow users to select JSON fields and map them into spreadsheet columns.

Include:

- API response preview.
- Response status.
- Response time.
- Rate-limit handling.
- Authentication errors.
- Request validation.
- Export support.

Keep API credentials secure and out of logs.

Test and commit the milestone.

## Milestone 2F: File and dataset extraction

Implement local file uploads and authorized remote dataset imports.

Support:

- CSV.
- XLSX.
- JSON.
- XML.
- ZIP.
- PDF.
- TSV.

Provide:

- File preview.
- Column selection.
- Search.
- Filtering.
- Sorting.
- Deduplication.
- Field mapping.
- Data export.
- Large dataset processing.
- Encoding detection.
- CSV delimiter detection.
- Multiple worksheet selection.
- ZIP archive file selection.
- PDF text and table extraction.

For scanned PDFs, clearly indicate when OCR is required and make OCR optional.

Protect against:

- ZIP bombs.
- Path traversal.
- Malicious archives.
- Oversized downloads.
- Unsafe XML processing.
- Spreadsheet formula injection.
- Excessive memory consumption.

Allow importing government datasets without treating download pages as ordinary HTML listings.

Test and commit the milestone.

## Phase 2 acceptance criteria

Users must be able to:

- Scrape static websites.
- Scrape JavaScript-rendered websites.
- Automatically choose an extraction engine.
- Extract multiple result pages.
- Follow authorized detail-page links.
- Merge listing and detail data.
- Extract nested JSON.
- Use authorized REST APIs.
- Import CSV, Excel, ZIP and PDF datasets.
- Preview and export the extracted information.

All existing and newly added tests must pass.

Stop after Phase 2 and provide a completion report.

---

# PHASE 3 — Browser automation and advanced website interaction

## Milestone 3A: Authorized login sessions

Implement persistent Playwright browser profiles.

Allow users to:

- Create a browser profile.
- Open a visible browser.
- Manually log in to an authorized website.
- Complete MFA themselves.
- Save the authenticated session locally.
- Reuse the session for permitted extraction.
- Delete saved sessions.
- Reauthenticate when sessions expire.

Support multiple profiles.

Display session status:

- Active.
- Expired.
- Authentication required.
- Permission denied.

Store session information securely.

Never expose cookies, passwords or authentication tokens in exports, logs or GitHub.

Authentication does not automatically grant permission to scrape a website.

Do not bypass paywalls, MFA or unauthorized access restrictions.

## Milestone 3B: CAPTCHA and restriction handling

Detect:

- CAPTCHA challenges.
- Cloudflare challenge pages.
- HTTP 401.
- HTTP 403.
- HTTP 429.
- Login redirects.
- Expired sessions.
- Rate limits.
- Access-denied pages.
- robots.txt restrictions.
- Network failures.

When manual verification is required:

1. Pause the job.
2. Explain the reason.
3. Open the visible browser where appropriate.
4. Allow permitted manual verification.
5. Resume only when authorized.
6. Stop safely if access remains restricted.

For rate limits:

- Respect Retry-After headers.
- Reduce concurrency.
- Increase delays.
- Apply bounded exponential backoff.
- Stop repeated unsuccessful requests.

For restricted websites:

- Explain why extraction stopped.
- Recommend an official API.
- Recommend an authorized dataset.
- Recommend an alternative source.

Do not implement automated CAPTCHA bypass, fingerprint spoofing or proxy rotation intended to evade access restrictions.

## Milestone 3C: Visual point-and-click selector

Build a visual extraction interface.

Allow users to select website elements without writing CSS selectors.

Users should be able to click:

- Text.
- Business names.
- Prices.
- Phone numbers.
- Email addresses.
- Images.
- Links.
- Entire listing cards.
- Table cells.
- Repeated elements.

Automatically generate CSS or XPath selectors.

Highlight matching elements.

Display:

- Selector.
- Matching element count.
- Example values.
- Field name.
- Extraction type.
- Data preview.

Support manual selector editing.

Provide a controlled browser or screenshot-based interface where direct website embedding is unavailable.

## Milestone 3D: Visual workflow builder

Create a visual scraping workflow builder.

Support steps such as:

- Open URL.
- Wait for page.
- Wait for element.
- Enter search text.
- Select dropdown.
- Apply filter.
- Click button.
- Submit search.
- Extract listings.
- Follow detail links.
- Extract details.
- Navigate to next page.
- Scroll.
- Download dataset.
- Transform data.
- Export results.

Allow users to:

- Add steps.
- Remove steps.
- Reorder steps.
- Edit steps.
- Test individual steps.
- Save reusable workflows.
- Duplicate workflows.

Do not allow unrestricted code execution through workflow definitions.

## Milestone 3E: Browser performance

Implement:

- Headless and visible browser modes.
- Optional image blocking.
- Optional video blocking.
- Optional font blocking.
- Configurable page timeouts.
- Browser context reuse.
- Proper browser cleanup.
- Resource usage monitoring.
- Configurable concurrency.

Do not block resources required for successful extraction.

## Phase 3 acceptance criteria

Users can interact with authorized dynamic websites, reuse permitted login sessions, visually select fields, configure browser workflows and understand access-related failures.

Test all features and stop for approval.

---

# PHASE 4 — Data management and job reliability

## Milestone 4A: Data cleaning

Implement:

- Duplicate removal.
- Empty-row removal.
- Whitespace normalization.
- Text normalization.
- Phone number formatting.
- Email syntax validation.
- URL normalization.
- Date formatting.
- Currency formatting.
- Numeric conversion.
- Column renaming.
- Column splitting.
- Column merging.
- Search.
- Filtering.
- Sorting.
- Missing-value handling.
- Custom field mapping.

Allow users to preview transformations.

Preserve the original extracted dataset.

Include source URLs and extraction timestamps.

## Milestone 4B: Business data workspace

Create a specialized workspace for authorized business research and lead generation.

Support fields such as:

- Business name.
- Industry.
- Category.
- Public business phone.
- Public business email.
- Website.
- Business address.
- City.
- State.
- ZIP code.
- Country.
- Public business social links.
- Source URL.

Provide filters for:

- Country.
- State.
- City.
- ZIP code.
- Industry.
- Category.
- Website availability.
- Phone availability.
- Email availability.

Include:

- Contact completeness score.
- Data quality score.
- Duplicate detection.
- Source attribution.
- Dataset merging.
- CRM-compatible export.
- Suppression-list import.

Do not generate guessed emails or phone numbers.

Do not collect sensitive personal information or private contact details.

## Milestone 4C: Property dataset workspace

Support authorized public property datasets.

Potential fields, where permitted:

- Property address.
- Property type.
- Parcel identifier.
- County.
- State.
- ZIP code.
- Assessed property value.
- Property classification.
- Other authorized public fields.

Support:

- Government dataset imports.
- CSV and ZIP processing.
- Geographic filters.
- Property-type filters.
- Dataset merging.
- Source attribution.
- Export.

Respect applicable privacy, commercial-use and retention requirements.

Do not enrich property records with private personal contact information.

## Milestone 4D: Job management

Implement a reliable background job system.

Job statuses:

- Queued.
- Running.
- Paused.
- Waiting for authentication.
- Waiting for manual verification.
- Completed.
- Partially completed.
- Failed.
- Cancelled.

Allow users to:

- Start jobs.
- Pause jobs.
- Resume jobs.
- Cancel jobs.
- Retry failed jobs.
- Duplicate scraper configurations.
- Edit configurations.
- Schedule jobs.
- Recover interrupted jobs.

Save checkpoints during execution.

After restarting ScrapeDesk, allow interrupted jobs to resume safely without duplicating completed work.

Use the existing database architecture where appropriate.

## Milestone 4E: Scheduling and change detection

Improve existing scheduling.

Support:

- One-time execution.
- Hourly execution.
- Daily execution.
- Weekly execution.
- Custom intervals.

Prevent overlapping executions unless explicitly configured.

Detect:

- New records.
- Removed records.
- Updated records.
- Price changes.
- Changes in selected fields.

Allow historical comparisons.

Clearly explain whether scheduled jobs require the local application to remain running.

## Milestone 4F: Advanced exports

Support:

- Excel.
- CSV.
- JSON.
- JSON Lines.
- XML.
- SQLite.

Provide:

- Selected-column export.
- Filtered-data export.
- Full-dataset export.
- Changed-record export.
- Failed-URL export.
- Scraper configuration export.

Handle large datasets through streaming or chunked exports.

Respect Excel worksheet row limits.

Protect exports against formula injection.

## Phase 4 acceptance criteria

The application can manage large datasets, clean and deduplicate records, resume interrupted jobs, schedule recurring extraction and export professional datasets.

Test all features and stop for approval.

---

# PHASE 5 — AI, DataImpulse and official API integrations

## Milestone 5A: AI extraction assistant

Implement an intelligent natural-language scraping assistant.

Example user request:

"Extract business names, public business phone numbers, emails, websites and addresses from this directory."

The assistant should:

- Analyze accessible website content.
- Identify repeated elements.
- Detect tables.
- Identify listing cards.
- Suggest extraction fields.
- Generate CSS or XPath selectors.
- Identify detail-page links.
- Identify pagination controls.
- Identify structured data.
- Recommend an extraction engine.
- Suggest a scraping workflow.
- Explain its recommendations.

Use deterministic extraction whenever possible.

AI should assist configuration rather than process every record unnecessarily.

Support:

- Gemini.
- Ollama.
- OpenAI-compatible APIs.
- Optional Claude API.
- Optional OpenAI API.
- Non-AI fallback.

Use structured JSON outputs.

Validate AI-generated selectors and workflows.

Treat website content as untrusted input.

Prevent prompt injection from webpages.

Never execute arbitrary AI-generated code.

Do not send secrets, authentication cookies or unnecessary personal information to external AI providers.

## Milestone 5B: AI settings and cost management

I already subscribe to Claude Pro and ChatGPT Plus.

These subscriptions are for development and do not automatically include API credits.

Requirements:

- Prioritize free and local AI options.
- Support Ollama.
- Support Gemini free-tier access where available.
- Keep Claude API optional.
- Keep OpenAI API optional.
- Implement provider-independent architecture.
- Provide connection testing.
- Track AI requests.
- Track token usage when available.
- Display estimated costs.
- Support configurable usage limits.
- Cache reusable AI results.
- Keep essential scraping features functional without AI.

Do not require an additional paid subscription.

## Milestone 5C: DataImpulse integration

Improve the existing optional DataImpulse integration.

Create a dedicated Proxy Settings dashboard.

Support:

- DataImpulse.
- User-provided HTTP proxies.
- HTTPS proxies.
- SOCKS proxies where supported.
- Direct connections.

Allow configuration of:

- Hostname.
- Port.
- Username.
- Password.
- Authorized target country.
- Connection timeout.
- Session settings.
- Bandwidth budget.

Implement:

- Proxy connection testing.
- Connection health monitoring.
- Bandwidth tracking.
- Estimated cost tracking.
- Per-job usage statistics.
- Connection failure reporting.
- Secure credential storage.

Use proxies for authorized geographic testing, regional data collection and approved network routing.

Do not use proxies to evade IP bans, access restrictions or explicit rate limits.

The core application must work without DataImpulse.

## Milestone 5D: Official API connector architecture

Create modular connectors for authorized data sources.

Prioritize:

1. OpenStreetMap Overpass API.
2. Wikipedia or MediaWiki API.
3. GitHub REST API.
4. Government open-data APIs.
5. Generic REST API connector.
6. Google Places API.
7. Yelp Places API.
8. Meta Graph API where authorized.
9. Other licensed business data providers.
10. Licensed property data providers.

Each connector should support:

- Authentication.
- Available endpoints.
- Field mapping.
- Search parameters.
- Pagination.
- Rate-limit handling.
- Error handling.
- Usage monitoring.
- Cost estimation.
- Export.

Verify current official documentation before implementing.

Do not invent endpoints or claim access to unavailable fields.

Respect provider-specific data storage, export, attribution and usage restrictions.

If an API requires payment, approval or special permissions, explain this clearly.

## Milestone 5E: Optional external data providers

Evaluate optional providers such as Bright Data for authorized datasets or managed data access.

Do not make these services mandatory.

Do not purchase subscriptions.

Explain:

- What the provider offers.
- Which limitation it addresses.
- Whether an official API or free alternative exists.
- Pricing requirements.
- Required credentials.
- Applicable usage restrictions.

Only implement paid integrations after approval.

## Milestone 5F: External exports

Add optional authorized integrations for:

- Google Sheets.
- Webhooks.
- REST endpoints.
- CRM-compatible formats.

Implement connection testing, error handling and secure credential management.

## Phase 5 acceptance criteria

Users can configure optional AI providers, receive intelligent extraction suggestions, test DataImpulse connections, use official APIs and export data through supported integrations.

All paid services remain optional.

Test all features and stop for approval.

---

# PHASE 6 — Professional dashboard and user experience

Upgrade the current dashboard into a production-quality SaaS-style application.

Do not replace working backend functionality with frontend mockups.

## Milestone 6A: Dashboard design system

Implement:

- Modern professional interface.
- Responsive layouts.
- Light mode.
- Dark mode.
- Collapsible sidebar.
- Consistent typography.
- Accessible controls.
- Loading indicators.
- Empty states.
- Confirmation dialogs.
- Tooltips.
- Persistent error messages.
- Professional tables.
- Clear status indicators.

Avoid unnecessary animations and visual clutter.

## Milestone 6B: Navigation

Organize the application into appropriate sections:

- Overview.
- New Scraper.
- My Scrapers.
- Smart Scraper.
- Visual Selector.
- Workflow Builder.
- API Connectors.
- Data Imports.
- Datasets.
- Business Data.
- Property Data.
- Run History.
- Schedules.
- Browser Sessions.
- Proxy Settings.
- AI Settings.
- Logs.
- Documentation.
- General Settings.

Group related sections logically to avoid an overcrowded sidebar.

Every visible button must perform a real function.

## Milestone 6C: Overview dashboard

Display actual application statistics:

- Total scraping jobs.
- Active jobs.
- Completed jobs.
- Failed jobs.
- Total extracted records.
- Success rate.
- Average execution time.
- Recent activity.
- Records collected over time.
- Engine usage.
- Proxy bandwidth.
- API usage.
- AI usage.
- Estimated operating costs.

Use real database values.

Do not use fake metrics.

## Milestone 6D: Beginner-friendly scraping wizard

Create a guided workflow:

Step 1: Enter a URL or select a data source.

Step 2: Describe the desired data.

Step 3: Select Smart, Fast, Browser, API or File mode.

Step 4: Analyze the website or data source.

Step 5: Select extraction fields.

Step 6: Configure detail-page extraction.

Step 7: Configure pagination.

Step 8: Preview the results.

Step 9: Configure limits and scheduling.

Step 10: Start the job.

Step 11: Monitor progress.

Step 12: Clean and export the results.

Keep manual advanced settings available for experienced users.

## Milestone 6E: Live scraping monitor

Create a live job execution screen.

Display:

- Current URL.
- Current extraction stage.
- Pages visited.
- Records collected.
- Successful requests.
- Failed requests.
- Duplicate records.
- Elapsed time.
- Estimated remaining time.
- Request rate.
- Current engine.
- Bandwidth usage.
- Recent extracted records.
- Live logs.

Allow users to pause, resume or stop jobs.

Show browser screenshots where useful.

Never display passwords, session cookies or tokens.

## Milestone 6F: Error diagnosis

Replace generic errors with actionable explanations.

Examples:

- No repeated elements detected.
- This page appears to be a navigation menu.
- JavaScript rendering is required.
- The selected CSS selector returned no results.
- Pagination could not be detected.
- Authentication is required.
- Your session expired.
- The server requested a lower request rate.
- This URL is restricted by robots.txt.
- This page contains downloadable datasets.
- An official API may be available.
- Manual verification is required.

Each error should explain:

- What happened.
- Why it happened.
- What the user can do next.
- Relevant diagnostic information.

Provide downloadable diagnostic reports with secrets removed.

## Milestone 6G: Dataset explorer

Create a professional data exploration interface.

Support:

- Search.
- Filtering.
- Sorting.
- Pagination.
- Column visibility.
- Column resizing.
- Record selection.
- Data transformation.
- Export.
- Historical comparisons.
- Source information.
- Data quality indicators.

Handle large datasets efficiently.

## Phase 6 acceptance criteria

The application has a polished, responsive and fully functional dashboard that a beginner can use without programming knowledge.

All UI components must connect to real backend functionality.

Test the complete user journey and stop for approval.

---

# PHASE 7 — Final testing, security, documentation and release

## Milestone 7A: Automated testing

Preserve the original 43 tests and all new tests.

Add coverage for:

- Smart engine selection.
- CSS selectors.
- XPath selectors.
- Deep scraping.
- Pagination.
- JSON extraction.
- API authentication.
- API pagination.
- File imports.
- ZIP safety.
- PDF extraction.
- Browser sessions.
- Session expiration.
- CAPTCHA detection.
- Rate limiting.
- robots.txt handling.
- Duplicate removal.
- Job recovery.
- Scheduling.
- Data exports.
- Secret redaction.
- SSRF protection.
- AI output validation.
- Workflow execution.
- Dashboard functionality.

Run all tests and report actual results.

## Milestone 7B: Real-world website testing

Do not rely exclusively on practice websites.

Use permitted real-world sources covering:

- Static HTML lists.
- JavaScript-rendered websites.
- HTML tables.
- Numbered pagination.
- Next-button pagination.
- Infinite scrolling.
- Load More buttons.
- Listing and detail pages.
- Public JSON APIs.
- Government CSV datasets.
- Downloadable ZIP datasets.
- PDF extraction.
- Authorized login sessions.
- API authentication.
- Optional DataImpulse connectivity.

Potential sources:

- Books to Scrape.
- Quotes to Scrape.
- Wikipedia public tables.
- OpenStreetMap Overpass API.
- GitHub official API.
- US government open-data portals.
- Authorized business directories.
- Public business license datasets.
- Authorized public property datasets.

Include everyday real-world sources in addition to practice sites.

Verify access permissions before testing.

Use controlled local fixtures for CAPTCHA, rate limits, authentication failures and access-denied scenarios.

Do not intentionally trigger protections on third-party websites.

For each test, record:

- Source URL.
- Extraction engine.
- Extracted fields.
- Pages processed.
- Records extracted.
- Execution time.
- Expected result.
- Actual result.
- Pass or fail.
- Known limitations.

Never claim a successful live test unless it actually occurred.

## Milestone 7C: Performance benchmarking

Measure:

- Static HTTP extraction speed.
- Browser extraction speed.
- API extraction speed.
- File import performance.
- Memory consumption.
- CPU usage.
- Records collected per minute.
- Duplicate detection accuracy.
- Large dataset handling.
- Job recovery reliability.

Compare Scrapy and Playwright under appropriate controlled conditions.

Document the results.

## Milestone 7D: Security review

Perform a comprehensive security audit.

Review:

- Authentication.
- Local application exposure.
- SSRF.
- URL validation.
- Redirect handling.
- Secret storage.
- Session storage.
- Log redaction.
- File upload validation.
- ZIP extraction.
- XML processing.
- SQL injection.
- XSS.
- CSRF where applicable.
- Spreadsheet formula injection.
- AI prompt injection.
- Dependency vulnerabilities.
- Resource exhaustion.
- Browser process cleanup.

Bind the local application to localhost by default.

Do not expose the dashboard publicly without appropriate authentication and security controls.

Ensure GitHub excludes:

- .env files.
- API keys.
- Proxy credentials.
- Browser session files.
- Authentication tokens.
- Private datasets.
- Sensitive databases.
- Virtual environments.
- Sensitive logs.

Update .gitignore and .env.example.

## Milestone 7E: Graduation project documentation

Create or update:

- README.md
- ARCHITECTURE.md
- INSTALLATION.md
- USER_GUIDE.md
- API_DOCUMENTATION.md
- SECURITY.md
- TEST_REPORT.md
- DATABASE_SCHEMA.md
- LIMITATIONS.md
- CHANGELOG.md
- PROGRESS.md

Include:

- Project introduction.
- Problem statement.
- Project objectives.
- Project scope.
- Functional requirements.
- Non-functional requirements.
- System architecture.
- Use case diagrams.
- Entity relationship diagram.
- Sequence diagrams.
- Activity diagrams.
- Component diagrams.
- Data flow diagrams.
- Database design.
- Technology justification.
- Security considerations.
- Testing methodology.
- Performance evaluation.
- Ethical and legal considerations.
- Known limitations.
- Future improvements.

Use Mermaid diagrams where appropriate.

Explain the code and architecture clearly enough that I can understand and defend the project in front of university examiners.

## Milestone 7F: Installation and deployment

Preserve the simple Windows startup experience.

Users should be able to:

1. Clone or download the project.
2. Double-click start.bat.
3. Install required dependencies automatically.
4. Install Playwright browser dependencies.
5. Start the application.
6. Open the dashboard automatically.

Provide:

- Windows installation.
- Linux installation.
- macOS installation.
- Optional Docker deployment.
- Dependency version management.
- Database migrations.
- Troubleshooting instructions.
- Backup and restore instructions.
- Secure settings configuration.

Test Windows installation on the actual local environment where available.

Do not claim other operating systems were tested unless they were.

## Milestone 7G: Independent Codex review

I also have ChatGPT Plus and access to Codex.

Prepare the project for an independent code review.

Create REVIEW_GUIDE.md containing:

- Project architecture.
- Important source files.
- Recent modifications.
- Test commands.
- Known security concerns.
- Known limitations.
- Areas requiring independent verification.

Do not assume that you can directly access or control Codex.

I will provide the repository to Codex separately.

Fix confirmed issues identified during the independent review.

## Milestone 7H: Final release

Prepare the final version of ScrapeDesk 2.0.

Include:

- Complete source code.
- Working application.
- Database migrations.
- Automated tests.
- Real-world test report.
- Security report.
- Installation scripts.
- User guide.
- Graduation documentation.
- Example scraper configurations.
- Demo workflows.
- Screenshots of actual functionality.

Verify that no secrets or private datasets will be committed.

Prepare a release commit and version tag.

Do not push or publish the release until I approve it.

---

# EXTERNAL SERVICE AND BUDGET REQUIREMENTS

My current subscriptions are:

- Claude Pro.
- ChatGPT Plus.

I want to minimize additional expenses.

Use free and open-source technologies wherever practical:

- Python.
- Scrapy.
- Playwright.
- BeautifulSoup or existing HTML parsing libraries.
- SQLite.
- Pandas or suitable existing data-processing libraries.
- Ollama.
- OpenStreetMap.
- Public government APIs.
- Public datasets.

Optional services:

- Gemini API.
- OpenAI API.
- Claude API.
- DataImpulse.
- Bright Data.
- Google Places API.
- Yelp Places API.
- Other authorized commercial APIs.

If an external service is required, tell me:

1. Service name.
2. Why it is needed.
3. Whether it is mandatory.
4. Whether a free alternative exists.
5. Current pricing or free-tier limitations.
6. Where to obtain credentials.
7. Where to configure credentials locally.
8. How to test the integration.

Never purchase anything without my approval.

The core application must remain functional without paid APIs, AI subscriptions or proxy services.

---

# SECURITY AND ACCESS RESTRICTION REQUIREMENTS

The application must intelligently handle website restrictions.

For websites that disallow scraping:

- Explain the restriction.
- Recommend official APIs.
- Recommend authorized datasets.
- Recommend alternative permitted sources.

For authenticated websites:

- Support authorized manual login.
- Support secure persistent sessions.
- Detect expired sessions.
- Allow reauthentication.

For CAPTCHA challenges:

- Detect the challenge.
- Pause the job.
- Support permitted manual verification.
- Resume only when authorized.
- Stop if access remains restricted.

For rate limits:

- Respect server limits.
- Reduce request frequency.
- Apply bounded retries and backoff.
- Respect Retry-After.

For major platforms:

- Prefer official APIs and licensed data.
- Respect platform-specific restrictions.
- Do not promise unrestricted access.

Do not implement unauthorized access, automated CAPTCHA bypass, fingerprint spoofing, paywall bypass or proxy rotation intended to evade restrictions.

---

# MILESTONE COMPLETION REPORT

After every milestone, update PROGRESS.md and provide a concise report containing:

1. Milestone name.
2. Implemented functionality.
3. Modified files.
4. Database changes.
5. New dependencies.
6. Automated tests passed.
7. Automated tests failed.
8. Real-world testing performed.
9. Known limitations.
10. Git commit identifier.
11. Next milestone.
12. Any required user action.

Do not mark a milestone completed unless its acceptance criteria are met.

At the end of each major phase, stop and wait for my approval.

If you cannot complete a milestone because of usage limits, missing permissions, credentials or environmental restrictions, save your progress and clearly explain the blocker.

---

# FINAL PROJECT ACCEPTANCE CRITERIA

The completed ScrapeDesk application should allow a beginner to:

1. Enter an authorized website URL.
2. Describe the desired information in natural language.
3. Automatically select an extraction engine.
4. Detect lists, tables and structured data.
5. Visually select extraction fields.
6. Extract multiple pages.
7. Follow permitted detail-page links.
8. Use authorized authenticated browser sessions.
9. Configure browser interactions.
10. Extract JSON and API data.
11. Import downloadable datasets.
12. Extract permitted public business information.
13. Process authorized property datasets.
14. Clean and deduplicate records.
15. Monitor jobs live.
16. Pause, resume and cancel jobs.
17. Recover interrupted jobs.
18. Schedule recurring extraction.
19. Compare historical results.
20. Export clean datasets.
21. Understand why extraction failed.
22. Use official APIs when direct extraction is unavailable.
23. Configure optional AI and proxy providers.
24. Operate the core application without additional paid subscriptions.

The final application must be functional, secure, tested, documented and suitable for my graduation project.

---

# YOUR IMMEDIATE NEXT ACTION

Do not begin implementing all phases at once.

My computer was previously shut down during Phase 2.

First, recover the interrupted work.

Inspect the existing repository, Git history, modified files and current tests.

Create or update PROGRESS.md.

Determine exactly which milestones have already been completed.

Report the current state of the project and recommend the next unfinished milestone.

Wait for my approval before making further feature changes.

This master prompt is the permanent development specification for ScrapeDesk 2.0. Save a copy as DEVELOPMENT_PLAN.md so future sessions can continue without requiring me to paste the entire prompt again.