# Changelog

All notable changes to ScrapeDesk, newest first. Work in progress is listed under "Unreleased".
Details of what is finished and what is open are in `PROGRESS.md`.

## [Unreleased] - branch `feature/scrapedesk-v2`

### Added, committed

- **Advanced pagination** (bcad085, milestone 2D): numbered-page links are followed when a page has no "Next" link; a repeated-page guard stops loops; "Load more" buttons are found automatically, and Auto-detect recommends how many times to scroll on infinite-scroll pages. New demo page `/demo/shop-scroll`.
- **Smart Mode** (cdbac13, milestone 2C): the wizard looks at the address once, chooses Fast or Browser mode and explains why. JSON and downloadable files are recognised and reported. A blocked or CAPTCHA page stops the run and never causes a switch of engine.
- **Deep scraping** (e2bdb8f, milestone 2B): a scraper can open each item's own page and merge those fields into the row (one level, same site only). Rows get `source_url` and `scraped_at`. Email and phone field types (phone numbers are normalised with `phonenumbers`). The preview also opens a few detail pages. New demo business directory.
- Dependencies: `phonenumbers==9.0.45`, `jmespath==1.1.0`.

### Fixed, committed

- Deleting a scraper while it was running left its log file behind (460c916, milestone 2A).
- A scheduled run that overlapped the previous one pushed the next run time forward and could skip a run (460c916, milestone 2A).

### In progress, NOT committed (milestone 2E, interrupted by a PC shutdown on 2026-12-16)

- JSON / API extraction: GET requests, request headers and query parameters, nested JSON read with JMESPath paths, JSON-LD in HTML pages, page / offset / cursor pagination, auto-detect and preview, a "JSON/API" choice in the wizard.
- API header and parameter values are hidden in logs and error messages and shown masked in the edit form.
- Web addresses that are literal private-network IP addresses are rejected when a scraper is saved (hostname lookups and redirects are not checked yet).
- New files: `app/engine/api_extract.py`, `app/engine/api_spider.py`, `tests/test_api_extract.py`. New demo API endpoints `/demo/api/businesses` and `/demo/api/businesses-cursor`.
- Not done yet: POST requests and request bodies, GraphQL, JSON tree viewer, response status and time, rate-limit waiting.

### Documentation

- Added `DEVELOPMENT_PLAN.md` (the project roadmap) and `PROGRESS.md` (current state, tests, open problems, next step) during the recovery on 2026-12-16.

## [1.0.0] - 2026-12-16, commit 6eecf77 "ScrapeDesk first version"

First working version, 43 automated tests.

- Dashboard with a scraper wizard: address, auto-detect of tables and lists, fields, preview, save.
- Fast mode (Scrapy) and Browser mode (Playwright / Chromium), scrolling and "Load more".
- Background runs with a queue (2 at a time), live progress, stop button and logs.
- Schedules, and change detection between two runs (added, removed and changed rows).
- Export to CSV, JSON and Excel, with protection against spreadsheet formula injection.
- robots.txt obeyed by default; blocks and CAPTCHAs are reported, never bypassed; no logins.
- Optional AI field suggestions and optional proxy (DataImpulse), both configured in `.env`.
- Built-in demo website used by the tests; Windows and Linux launchers.
