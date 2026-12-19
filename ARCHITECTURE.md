# How ScrapeDesk works

Notes for the project report and the defense.

## Goal

Let someone who does not program a scraper collect structured data from a public list or
table page, keep a history of it, and see what changed.

## Parts

```mermaid
flowchart LR
    UI[Dashboard<br/>HTML, CSS, JavaScript] <-->|REST / JSON| API[FastAPI server]
    API <--> DB[(SQLite)]
    API --> D[Dispatcher thread<br/>queue and schedule]
    D -->|starts one process per run| W[Worker<br/>Scrapy spider]
    W -->|Fast mode: HTTP| SITE[Website]
    W -->|Browser mode| PW[Playwright + Chromium] --> SITE
    W -->|rows, progress| DB
    API -.optional.-> AI[AI service<br/>suggests selectors]
    W -.optional.-> PROXY[Proxy] -.-> SITE
```

| File | Responsibility |
|------|----------------|
| `app/main.py` | REST API, security headers |
| `app/jobs.py` | Job queue, schedule, starting and stopping processes |
| `app/engine/spider.py` | Loading pages, pagination, politeness, error reporting |
| `app/engine/extract.py` | Applying selectors to HTML |
| `app/engine/proxy.py` | Telling proxy problems apart from website problems |
| `app/engine/detect.py` | Finding lists, tables and field names automatically |
| `app/engine/ai.py` | Optional selector suggestions from a language model |
| `app/db.py` | [SQLite tables and recovery](DATABASE_SCHEMA.md) |
| `app/profiles.py`, `app/login.py`, `app/vault.py` | Manual sign-in, session scope and encryption |
| `app/engine/api_spider.py` | API extraction and pagination |
| `app/compare.py`, `app/export.py` | Change detection; CSV, Excel, JSON |
| `app/static/` | The dashboard |
| `launch.py`, `run.py` | First-time setup; starting the server on a free port |

## What happens in a run

1. The dashboard calls `POST /api/scrapers/{id}/run`, which adds a *queued* run.
2. The dispatcher starts a worker process (at most two at a time).
3. The worker loads the source and extracts fields. Eligible sequential HTTP and API
   jobs commit each page with an encrypted continuation. Other jobs store individual rows.
4. The spider follows pagination until the source ends, a limit applies or a guard stops it.
5. A terminal result can be completed, partial, failed, blocked or stopped.
   Resumable states retain the run ID and require explicit action.

```mermaid
sequenceDiagram
    actor User
    participant Dashboard
    participant Server
    participant Worker
    participant SQLite
    User->>Dashboard: Start saved scraper
    Dashboard->>Server: Request run
    Server->>SQLite: Queue configuration snapshot
    Server-->>Dashboard: Return run ID
    Server->>Worker: Launch isolated process
    loop Eligible pages
        Worker->>SQLite: Commit rows and encrypted checkpoint
        Dashboard->>Server: Read status and results
    end
    User->>Dashboard: Pause
    Dashboard->>Server: Pause run
    Server->>SQLite: Guard against late writes
    Server->>Worker: Retire process
    User->>Dashboard: Confirm resume
    Dashboard->>Server: Resume run
    Server->>SQLite: Requeue same ID
    Server->>Worker: Launch fresh process
    Worker->>SQLite: Read last committed checkpoint
```

## Design decisions

- **One process per run.** Scrapy's event loop can only start once in a process, and a
  crash in a scraper cannot bring down the dashboard.
- **Engine choice.** Plain HTTP handles static HTML. The API spider reads structured
  responses. Playwright handles JavaScript and interaction with configurable resource limits.
- **Selectors, not AI, for every page.** A language model is asked at most once, to propose
  selectors. Runs are then free, fast and repeatable, and the output can be checked.
- **SQLite.** No database server to install. WAL mode lets the dashboard read while a
  worker writes.
- **No front-end framework.** No build step, and every line can be explained.

## Auto-detection

A listing page repeats one structure many times. `detect.py`:

1. Builds candidate selectors from tags and class names that occur at least three times.
2. Ignores menus, headers and footers.
3. Scores each candidate by number of items, pieces of information per item, amount of text,
   and how similar the items' structure is.
4. Looks inside the items for headings, links, images, prices and labelled text. It keeps a
   field if most items have it and its value differs between items.
5. Treats a table with a header row as a special, high-confidence case.

It is a heuristic: it guesses well on regular layouts and the user can correct it.

## Change detection

Each row is matched to the previous successful run by a key column (the link, by default).
A key that is only in the new run is **new**, only in the old one is **gone**, and in both
with different values is **changed**.

## Security and ethics

| Risk | What the app does |
|------|-------------------|
| Scraped text containing HTML or scripts | The dashboard inserts it as text only, plus a Content Security Policy |
| `javascript:` links in scraped data | Only `http` and `https` links are kept |
| Spreadsheet formula injection in exports | Cells are forced to text; risky CSV values are escaped |
| Another website calling the local API | A custom header is required and the Host name is checked |
| Passwords showing up on screen | The proxy password and API key are removed from logs and errors |
| Overloading a site | Delay between requests, automatic throttling, page limits |
| Ignoring a site's wishes | `robots.txt` is followed by default; blocks and CAPTCHAs are reported, not bypassed |

## Testing

Automated tests cover extraction, detection, comparison, export and validation, and run the
whole system against the built-in demo site: both loading modes, pagination, "Load more",
scheduling, stopping, deleting, blocked and disallowed pages, the proxy (with a fake proxy,
over HTTP and HTTPS) and AI suggestions (with a fake AI service). Real websites, a real proxy provider and a real
language model are **not** part of the automated tests. Add your own results from real sites
to the report.

## Limitations and future work

- Manual login supports HTTPS cookies on one origin. Cross-site sign-in and
  storage-based tokens remain unsupported. Verification requires user action.
  A repeated challenge after a verification resume blocks the run.
- Detail extraction follows one link per level for up to three levels.
  The listing worker and preview share scope and merge rules in
  `app/engine/details.py`. HTTP middleware checks redirect origins.
  Browser detail pages also intercept document navigations through CDP.
  Subresources still pass through the network guard. Different field
  sets for each level and branching detail paths are not supported.
- One user, one computer. Multi-user use would need accounts and a job queue such as Celery.
- Possible additions: email or Telegram alerts on changes, charts of a value over time,
  importing and exporting scraper settings.

## Questions an examiner may ask

- **Why Scrapy and not just `requests`?** It already provides scheduling, retries,
  throttling, `robots.txt` handling and pipelines.
- **Can it scrape any website?** No. It handles public list and table pages. Logins, CAPTCHAs
  and unusual layouts are limits.
- **What if the site changes its design?** The run reports that nothing matched. The user
  runs "Find data" again or edits the selectors.
- **Is scraping legal?** It depends on the site's terms, the kind of data and the local law,
  so each use has to be checked.
