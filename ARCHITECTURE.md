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
    D -->|starts one process per run| W[Worker]
    W -->|Fast mode: HTTP| SITE[Website]
    W -->|Browser mode| PW[Playwright + Chromium] --> SITE
    W -->|JSON / API mode| SRC[Public or official API]
    W -->|Data file mode| FILES[Uploaded file or file address]
    W -->|rows, progress, page picture| DB
    NG[Network guard<br/>which addresses, how big] -.checks every request.-> W
    API -.optional.-> AI[AI service<br/>suggests selectors]
    W -.optional.-> PROXY[Proxy] -.-> SITE
```

The dashboard talks only to the server. The server stores everything in SQLite and starts a separate
worker process for each run, so a crash in a scraper cannot take the dashboard down. All four ways of
collecting (Fast, Browser, JSON / API and Data file) save their rows the same way, so everything after
the run (exploring, cleaning, exporting, comparing) does not care where the rows came from.

**Server and storage**

| File | Responsibility |
|------|----------------|
| `app/main.py` | REST API, dashboard files, the practice site, security headers |
| `app/models.py` | The validated shape of everything the API accepts |
| `app/db.py` | [SQLite tables and recovery](DATABASE_SCHEMA.md); used by the server and by every worker |
| `app/migrations.py` | One-time changes to existing data when a new version needs them |
| `app/config.py` | Settings from the environment and the optional `.env` file, kept inside safe bounds |
| `app/jobs.py` | The job queue and schedule; starting and stopping runs |
| `app/processes.py` | Starting workers, and stopping them completely, browser included |
| `launch.py`, `run.py`, `start.bat`, `start.sh` | First-time setup; starting the server on a free port; refusing to listen on a network address |

**Keeping it safe**

| File | Responsibility |
|------|----------------|
| `app/netguard.py` | The one place that decides which addresses ScrapeDesk may contact |
| `app/engine/guard.py` | The scraping engine's side of those rules |
| `app/engine/browserguard.py`, `browsercap.py`, `browser_handler.py`, `rendered.py` | Chromium may only connect through a small local proxy that applies the same rules and a size limit to every response |
| `app/tls.py` | Which certificate authorities are trusted when a website's HTTPS certificate is checked |
| `app/scrapedo.py` | Encrypted account settings and guarded Scrape.do usage checks without redirects |
| `app/vault.py` | Encrypted storage for API keys and other secrets |
| `app/redact.py` | Hides secrets in anything that is logged, stored or shown |
| `app/profiles.py`, `app/login.py` | Encrypted cookie profiles tied to one origin; one manual sign-in window at a time |

**Collecting**

| File | Responsibility |
|------|----------------|
| `app/engine/worker.py` | Entry point of a worker process; picks the right collector for the run's mode |
| `app/engine/spider.py` | The Scrapy spider: loads pages by plain HTTP or a real browser, follows pagination, stays polite, reports errors |
| `app/engine/extract.py` | Applies the person's selectors to HTML |
| `app/engine/detect.py` | Finds lists, tables and field names automatically |
| `app/engine/smart.py` | Smart Mode: looks at a page once, chooses the engine and says why |
| `app/engine/api_spider.py`, `api_extract.py`, `apirequest.py` | JSON / API mode: the request, the repeating list in the reply, how the next page is asked for |
| `app/engine/workflow.py`, `button_pages.py` | Bounded browser steps before extraction; pages reached by a Next button |
| `app/engine/details.py` | Opening each item's own page and merging its fields into the row |
| `app/engine/ratelimit.py`, `proxy.py` | What to do on "too many requests"; telling proxy problems from website problems |
| `app/engine/picker.py`, `snapshot.py`, `meter.py` | The visual column picker; the Browser view picture; per-run counters |
| `app/engine/ai.py`, `assistant.py` | Optional selector suggestions from a language model; deterministic suggestions and advice that need no AI |
| `app/files/` | Data file mode: `sniff.py` decides what a file really is, `prepare.py` and `importer.py` read it, with one reader per kind (`csvfile`, `xlsxfile`, `jsonfile`, `xmlfile`, `pdffile`, `safezip`), `fetch.py` and `discover.py` for files that sit behind a web address, `guards.py` and `limits.py` for the memory, time and size budget |

**After the run**

| File | Responsibility |
|------|----------------|
| `app/explorer.py`, `app/itemquery.py` | The dataset view: search, filter, sort, completeness |
| `app/export.py` | CSV, Excel, JSON, JSON Lines, XML and SQLite, written in one pass |
| `app/compare.py` | What changed between two runs: new, gone, changed |
| `app/clean.py` | Cleaning rules applied to a copy of a run's rows |
| `app/workspace.py` | Merging runs into a business or property list; CRM column names |
| `app/delivery.py`, `app/diagnostics.py` | Confirmed one-time transfers; a diagnostics file made only of fixed text and counters |

**The dashboard and the practice site**

| Folder | Responsibility |
|------|----------------|
| `app/static/` | The dashboard: plain JavaScript, no build step (`app.js` and one file per larger page) |
| `app/demo/` | The practice site the examples, demonstrations and tests run against |

### The dashboard

The dashboard is one page (`app/static/index.html`) and plain JavaScript files loaded with ordinary
script tags: no framework, no bundler, no build step. `app.js` holds the shared helpers and the page
table (`ROUTES`): the part of the address after `#` picks a page function, which fetches what it needs from
`/api/...` and fills the `#view` area. Elements are made by a small helper, `h()`, that sets scraped
text as text (never as HTML), which is why a row containing markup shows up as characters, not as
a page. The larger pages live in their own files (`explorer.js`, `workspace.js`, `workflow.js`,
`imports.js`, `connectors.js`, `sessions.js`, `clean.js` and so on). Every change request carries a
custom header and the Host name is checked, so another website open in the same browser cannot drive
the API. The menu is read from `index.html`, which is also what the navigation test reads.

## What happens in a run

1. The dashboard calls `POST /api/scrapers/{id}/run`, which adds a *queued* run.
2. The dispatcher starts a worker process (at most two at a time).
3. The worker loads the source and extracts fields: a web page (Fast or Browser mode), a
   JSON / API reply, or a data file read from disk. Eligible sequential HTTP and API
   jobs commit each page with an encrypted continuation. Other jobs store individual rows.
   A Browser run also keeps a small picture of the page it last saw for the run page.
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
- **One place for the address rules.** What a scraper may contact is decided in
  `app/netguard.py` and nowhere else; Fast mode, API mode, data files and the browser's
  local proxy all ask it. A rule that is fixed or tightened there applies to all of them.
- **No login, so no network.** The dashboard is a single-user tool with no accounts. It
  therefore listens only on this computer, and the launcher refuses a `HOST` that is a
  network address unless the owner opts in with `SCRAPEDESK_ALLOW_REMOTE=1`.
- **Secrets are never plain settings.** API keys and cookie profiles go into an encrypted
  store (`app/vault.py`), the person types them into the dashboard rather than a file, and
  `app/redact.py` removes them from logs and errors.
- **Every collector ends in the same table.** Rows from a page, an API or a file are saved
  the same way, so exploring, cleaning, comparing and exporting are written once.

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
| A page or redirect sending the scraper to your computer or network | Private, local and link-local addresses are refused when a scraper is saved and again at every connection and redirect; names are looked up by ScrapeDesk itself and only a checked address is connected to |
| Someone else on the network using the dashboard | The launcher refuses to start on a network address unless the owner opts in |
| A hostile data file | The kind of file is decided by its first bytes, not its name; size, time and memory are limited while it is read; ZIP and gzip files are read without trusting them |
| Saved sign-in data | Cookie profiles are encrypted and tied to one website; API keys are kept in an encrypted store |

[SECURITY.md](SECURITY.md) has the full table with the evidence for each row and what is still open.

## Testing

The automated tests cover extraction, detection, comparison, export, validation, the network
guard, the data-file readers, the dashboard pages (driven in a real Chromium) and the documents
themselves, and they run the whole system against the built-in practice site: all four ways of
collecting, pagination, "Load more", scheduling, stopping, crash recovery, deleting, blocked and
disallowed pages, the proxy (with a fake proxy, over HTTP and HTTPS) and AI suggestions (with a fake
AI service). [TEST_REPORT.md](TEST_REPORT.md) gives the counts of each recorded run and the
operating system it ran on; most of the newest work ran on Linux only, and the checks to repeat on
Windows are in [PC_TEST_GUIDE.md](PC_TEST_GUIDE.md). Real websites, a real proxy provider and a real
language model are **not** part of the automated tests: a few opt-in checks against public sources
(`tests/live_sources.py`) were run by hand where the report says so.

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
- A SOCKS proxy is not supported (HTTP and HTTPS proxies are): a SOCKS proxy looks names up
  itself, which would bypass the address checks, so it needs its own review first.
- No licensed provider (Google Places, Yelp, Meta, paid datasets) is built in; the public
  connectors on the **API connectors** page and the data-file import cover open data.
- Possible additions: email or Telegram alerts on changes, charts of a value over time, a
  button to import scraper settings from a file (the example files in `examples/` are loaded
  by a script today).

## Questions an examiner may ask

- **Why Scrapy and not just `requests`?** It already provides scheduling, retries,
  throttling, `robots.txt` handling and pipelines.
- **Can it scrape any website?** No. It handles public list and table pages. Logins, CAPTCHAs
  and unusual layouts are limits.
- **What if the site changes its design?** The run reports that nothing matched. The user
  runs "Find data" again or edits the selectors.
- **Is scraping legal?** It depends on the site's terms, the kind of data and the local law,
  so each use has to be checked.
- **Could a web page make it attack your own network?** Not through the scraper: every address,
  redirect and browser connection goes through `app/netguard.py`, which refuses private and local
  addresses and connects only to an address it checked itself.
- **What happens if the computer is switched off in the middle of a run?** On the next start the
  run is marked interrupted and keeps the rows of the pages it had committed; an eligible
  sequential run can be resumed from its last checkpoint after the person confirms.
- **Why does it refuse to start on `0.0.0.0`?** Because the dashboard has no login. Anyone who
  could reach the port could start scrapers and read their data.


## Browser component snapshots

After the page methods have run, `GuardedHandler` captures the composed document while Chromium still owns the
page. `rendered.py` imports nodes into an inert document (`importNode`, no browsing context), writes every open
shadow root into its host and replaces each `<slot>` with its assigned nodes, and bounds depth, node count and
encoded size. The original document is also checked for challenge markers. A page without open roots, or one
that cannot be read at that moment (it is navigating), keeps its ordinary response. The same extraction pipeline
(`extract.py`, `detect.py`, `picker.py`, `details.py`) then handles listings, the visual sample, previews and
detail pages; in-place Next pagination takes a fresh snapshot per batch.

Two selector worlds meet here. Item, column, wait-for-item and Load more selectors are matched against the
composed copy (in the page, through `find()` in `spider.py`, or in `parsel` afterwards), so what detection
suggests is what a run finds. Workflow steps and Next buttons use Playwright locators, which pierce open roots
and follow the real tree; a wait needs one visible match (`.first`), an interaction needs exactly one, and when
a step fails `workflow.explain()` says whether nothing matched, nothing was visible or too many matched.

`/demo/components` (`app/demo/routes.py`) is the practice page for all of this, and `tests/test_component_pages.py`
drives it through the API with a real browser.

app/fsbo_router.py reads a completed Apify dataset in one background thread per server, with in-memory status and separate CSV folders.
