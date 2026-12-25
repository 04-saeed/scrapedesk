# Example scrapers

Ready-made settings for ScrapeDesk. Eight of them read the practice site that is built into the application, so they work offline and give the same numbers every time. Three read real public sources and need the internet. Each file is the same set of choices the **New scraper** page saves, so opening one in the dashboard (after loading it) shows what a working setup looks like.

## Load them

Start ScrapeDesk, then in the project folder:

```
.venv\Scripts\python.exe scripts\load_examples.py          (Windows)
.venv/bin/python scripts/load_examples.py                  (Linux and macOS)
```

This saves the eight offline examples. Nothing runs until you press **Run** on the **Scrapers** page. A second try leaves the ones already saved alone. Useful variations:

| Command | Effect |
|---|---|
| `scripts/load_examples.py --list` | Shows the examples and whether each needs the internet. Saves nothing. |
| `scripts/load_examples.py --all` | Also saves the three that need the internet. |
| `scripts/load_examples.py practice-shop` | Saves only the named examples (file names without `.json`). |
| `scripts/load_examples.py --url http://127.0.0.1:8001` | For a ScrapeDesk that listens on another port. |

The loader talks only to this computer: any address that is not `127.0.0.1`, `localhost` or `::1` is refused, because the dashboard has no login.

## What there is

| Example | Mode | What it shows | Internet |
|---|---|---|---|
| `practice-shop` | Fast | One item selector, three columns, the Next link followed for three pages (18 rows) | no |
| `practice-shop-offset` | Fast | A listing with no Next link, counted by position: `offset` with a step of 6 (18 rows) | no |
| `practice-shop-load-more` | Browser | Chromium presses a *Load more* button until the list is complete (18 rows) | no |
| `practice-shop-scroll` | Browser | The page is scrolled so the list keeps growing (18 rows) | no |
| `practice-directory-details` | Fast | Each listing's own page is opened and its phone, email, address and website are added to the row (8 rows) | no |
| `practice-business-listings` | Fast | Every contact column of a business, some of them missing on purpose, for the **Businesses** page (3 rows) | no |
| `practice-api-cursor` | JSON / API | A list inside JSON, columns as paths, the next page from a cursor (8 rows in 3 requests) | no |
| `practice-data-file` | Data file | A CSV of permits read by its address like a table (40 rows) | no |
| `real-books-toscrape` | Fast | The same setup against books.toscrape.com, a shop that exists for scraping practice (2 pages) | yes |
| `real-quotes-toscrape-js` | Browser | quotes.toscrape.com/js, a page whose quotes are drawn by JavaScript, so it needs Browser mode (ten quotes on the page) | yes |
| `real-usgs-earthquakes` | JSON / API | The US Geological Survey's earthquake feed for the last day; the count changes every day | yes |

The three real examples keep `robots.txt` on, wait two seconds between requests and use no proxy. They are checked for shape by the tests but were not run by them: the tests never contact a real website. The books and quotes settings are the ones that passed the live checks recorded in [TEST_REPORT.md](../TEST_REPORT.md) (section "Phase 7B public sources"); the earthquake settings are the ones of the USGS check in the same section.

## How a file is built

```
{
  "_example": { "title": "...", "teaches": "...", "needs_internet": false,
                "expect": { "status": "completed", "pages": 3, "rows": 18 } },
  "name": "Example: practice shop",
  "start_url": "{BASE}/demo/shop",
  "mode": "http",
  ...the other settings of the New scraper page...
}
```

- `_example` describes the file. The loader removes it before saving, and the tests use `expect` to check that each offline example still gives what it promises.
- `{BASE}` stands for the address of your own ScrapeDesk (http://127.0.0.1:8000, for instance); the loader fills it in. The practice site is served by ScrapeDesk itself, which is why it works on any port.
- Never put a real key, token or password in a file like this. The practice API key in `practice-api-cursor` works only on the practice API and is public on purpose. For a real key use the key boxes in the dashboard, which store it encrypted.

## Check them

`tests/test_examples.py` checks that every file is a valid scraper, that the real-site examples are polite (robots.txt on, a pause of at least two seconds, no proxy) and name only the three public sources they were written for, that no example holds a secret, and that each offline example runs through the real application and gives its promised numbers. The offline numbers were checked on Linux. [DEMO_WORKFLOWS.md](../DEMO_WORKFLOWS.md) uses these examples as a demonstration script.
