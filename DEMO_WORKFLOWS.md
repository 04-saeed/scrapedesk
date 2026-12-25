# Demonstration script

A walk through ScrapeDesk for an examiner or a first-time viewer, about fifteen minutes if every scene is shown. It runs entirely on the practice site that ships inside the application, so it needs no internet, no account and no key, and the numbers are the same each time. [`tests/test_demo_workflows.py`](tests/test_demo_workflows.py) repeats each scene through the real application and fails when a number on this page stops being true.

The pictures were taken from the running dashboard by [`scripts/make_screenshots.py`](scripts/make_screenshots.py) on Linux, in Chromium, from a throw-away data folder that held only practice data.

## Before you start

1. Start ScrapeDesk: `start.bat` on Windows, `./start.sh` on Linux and macOS. The dashboard opens in the browser; the address is in the start-up message (usually http://127.0.0.1:8000).
2. Save the example scrapers: `.venv\Scripts\python.exe scripts\load_examples.py` on Windows, `.venv/bin/python scripts/load_examples.py` elsewhere. It only creates eight scrapers whose names start with "Example:"; nothing runs until you press Run. The scenes that use one say which. See [examples/README.md](examples/README.md).
3. Your own scrapers and runs are untouched, but the Overview numbers then include them. For a clean slate, start with a new data folder (`DATA_DIR` in the `.env` file).

## The numbers to expect

| Scene | Example | Pages | Rows |
|---|---|---|---|
| 3. Run it | `practice-shop` | 3 | 18 |
| 4. A listing counted by position | `practice-shop-offset` | 3 | 18 |
| 5. A page that needs a browser | `practice-shop-load-more` | – | 18 |
| 5. A page that loads as you scroll | `practice-shop-scroll` | – | 18 |
| 6. Detail pages | `practice-directory-details` | 2 | 8 |
| 7. Business data | `practice-business-listings` | 1 | 3 |
| 8. A JSON API with a cursor | `practice-api-cursor` | 3 | 8 |
| 9. A data file | `practice-data-file` | – | 40 |

A dash means the engine does not count pages that way. For a Browser run the number that matters is the rows.

## Scene 1. What it is (1 minute)

Open **Overview**. The address box at the top is the whole idea: paste the address of a page that holds a list or a table and ScrapeDesk looks for the data. Point out the menu: **Collection** is where scrapers are made, **Data** is where results are explored and exported, **Settings** holds the optional proxy, AI and browser-session pages. The dashboard has no login, so it listens only on this computer.

![Overview](docs/screenshots/overview.png)

## Scene 2. Let ScrapeDesk find the data (2 minutes)

Open **New scraper**, press **Shop** under *Practice pages*, then **Find data**. ScrapeDesk reads the page and reports *Repeating list with 6 items* with six columns it worked out itself: title, link, price, image, rating and category. It also tests the result: six rows appear under **Test on first page** before anything is saved (the button runs the test again after you change a column).

![Find data](docs/screenshots/find-data.png)

## Scene 3. Run it and take the data (2 minutes)

Press **Save and run**. The live monitor opens and follows the run: it follows the Next link by itself, so there are 3 pages and 18 rows. (Each page waits one second by default, which is why it takes a few seconds.) Download the result as CSV or Excel from the buttons above the table.

## Scene 4. A listing with no Next link (1 minute)

Some sites count by position (`?offset=6`) instead of linking to the next page. Run the example **Example: shop paged by offset**. It says which parameter counts (`offset`) and how far each page moves (6). Result: 3 pages, 18 rows.

## Scene 5. A page that needs a browser (2 minutes)

Run **Example: shop with Load more**. The page builds its list with JavaScript and shows a *Load more* button, so ScrapeDesk uses Chromium and presses the button until the list is complete: 18 rows. The run page shows a **Browser view**, the page as the browser last saw it. Images are not loaded in this mode, which is why they appear as empty boxes. **Example: shop that loads on scroll** does the same with scrolling.

![A Browser mode run](docs/screenshots/run-browser.png)

## Scene 6. Detail pages (2 minutes)

Run **Example: directory with detail pages**. The listing page has only a name and a category; ScrapeDesk opens each business's own page and adds its phone, email, address and website to the same row. Result: 2 pages, 8 rows, and **Check column completeness** shows no empty cell in any column.

![A run with detail pages](docs/screenshots/run-details.png)

## Scene 7. Business data (2 minutes)

Run **Example: business listings**, then open **Businesses**. Choose the run under *Source run*, press **Add source**, tick the permission box and press **Preview records**. All 3 of 3 records are kept, none is a duplicate. Look at the table: two of the three businesses have no website, one has no phone and one has no email. Those cells stay empty. ScrapeDesk never guesses a value. Under *Column names* choose **HubSpot companies** and press **Export records** for a file whose columns are HubSpot's own (the file is never sent anywhere; you import it yourself).

![Business data](docs/screenshots/businesses.png)

## Scene 8. A JSON API with a cursor (1 minute)

Run **Example: practice API with a cursor**. There is no page to read: ScrapeDesk asks a JSON address, takes the list called `results`, picks three values from each item and follows the `next_cursor` it is given. Three requests, 8 rows. The key in this file works only on the practice API and is public on purpose; real keys go in the dashboard's own key boxes, which store them encrypted.

## Scene 9. A data file (1 minute)

Run **Example: practice permits file**: a CSV of 40 permits on the practice portal, read like a table. To do the same with your own file, open **Data imports**, upload it and press **New scraper from this file**. CSV, Excel, JSON, XML, ZIP and PDF are supported; scanned PDFs need Tesseract.

![Data imports](docs/screenshots/imports.png)

## Scene 10. What ScrapeDesk refuses (2 minutes)

These are as much a part of the project as the scraping.

| Try | What happens |
|---|---|
| Open the practice site (link at the bottom of the menu) and use *A page robots.txt disallows* | The run fails and says the site's robots.txt asks scrapers not to load the page. |
| Use *A page that refuses scrapers* | The run ends as **blocked** and says that ScrapeDesk does not get around a refusal or a CAPTCHA. |
| Save a scraper for `http://10.0.0.1/` or `http://169.254.169.254/` | It is not saved: the address is a private network address, not a public website. |
| Start with `HOST=0.0.0.0` | The launcher stops before it creates anything: the dashboard has no login. An opt-in exists for people who know what that means. |

## What this demonstration does not show

- **Real websites.** Everything above is the practice site. Examples for three real sources are in [examples/README.md](examples/README.md); what was run on real sites, and when, is in [TEST_REPORT.md](TEST_REPORT.md).
- **Windows.** The numbers were checked by the tests on Linux. The Windows checks to run are in [PC_TEST_GUIDE.md](PC_TEST_GUIDE.md).
- **Optional parts.** Saved browser sessions, the AI helper, the proxy and schedules are described in [USER_GUIDE.md](USER_GUIDE.md) and are not needed for this script.

## If a number differs

The practice shop reads `app/demo/products.json`; if that file or `DEMO_PRODUCTS` was changed, the shop counts change with it. A port that was busy changes the address in the pictures but not the numbers. The Overview totals include every run in the data folder, not just these.
