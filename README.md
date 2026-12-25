# ScrapeDesk

A web scraper with a dashboard. Paste the address of a page, let ScrapeDesk find the
list or table on it, run it, and download the data as Excel, CSV or JSON.

Built with Scrapy, Playwright, FastAPI, SQLite and plain JavaScript.

See the [user guide](USER_GUIDE.md), [installation instructions](INSTALLATION.md),
[security review](SECURITY.md), [graduation report](GRADUATION_REPORT.md) and
[independent review guide](REVIEW_GUIDE.md). This is a development build.
Check [limitations](LIMITATIONS.md), [test evidence](TEST_REPORT.md) and the
[final report](FINAL_REPORT.md), which says what is not finished, before use.

## Start it

You need **Python 3.11 or newer** (from python.org; on Windows tick "Add Python to PATH").

| System  | Do this                                   |
|---------|-------------------------------------------|
| Windows | Double-click `start.bat`                  |
| macOS   | In Terminal, in this folder: `bash start.sh` |
| Linux   | `bash start.sh` (if the browser fails: `.venv/bin/python -m playwright install --with-deps chromium`) |

The first start downloads the libraries (about 60 MB) and a Chromium browser (a few hundred
MB), so it needs the internet and takes a few minutes. Later starts take seconds. Then the
dashboard opens at <http://127.0.0.1:8000> (if another program uses that port, the next free
one). Press `Ctrl+C` in the black window to stop it.

If it does not start, everything the window showed is also in `data/logs/setup.log`.
ScrapeDesk has no login, so it listens on this computer only. If `.env` sets `HOST` to any
other address it stops and says why; see [security](SECURITY.md) before changing that.

<details><summary>Manual setup</summary>

```
python -m venv .venv
.venv\Scripts\activate          (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m playwright install chromium
python run.py
```
</details>

## Use it

1. On **New scraper**, paste a page address and press **Find data**.
2. Pick the suggestion that matches, then rename, add or remove columns.
3. Press **Test on first page** to check the result.
4. Set the page limit and schedule, then **Save and run**.
5. On the run page, search the rows, download them, and after a second run open **Changes**
   to see what is new, gone or different.

**Fast or Browser?** Try Fast first. Use Browser when Fast finds nothing because the page
builds its content with JavaScript, or when more items appear on scrolling or a "Load more"
button.

**Selectors.** If auto-detect misses something, right-click it in Chrome, choose *Inspect*,
and write a CSS selector for it (for example `h2.title`). XPath works too.

## What it looks like

Pictures of the running dashboard, taken on Linux in Chromium with the built-in practice data
(`scripts/make_screenshots.py`; on Windows the fonts and window borders may look a little different). More are in
[USER_GUIDE.md](USER_GUIDE.md) and [DEMO_WORKFLOWS.md](DEMO_WORKFLOWS.md).

![The Overview: totals, a chart of rows collected and the address box that starts everything](docs/screenshots/overview.png)

![Find data on the practice shop: ScrapeDesk filled in the item selector and six columns itself](docs/screenshots/find-data.png)

![A Browser mode run with its Browser view, the page as the browser last saw it](docs/screenshots/run-browser.png)

![Business data: a finished run merged into a business list with the empty cells left empty](docs/screenshots/businesses.png)

## Smart Mode

Choose **Smart** and press **Find data**. A directly returned JSON list
opens the JSON tree using the first response. When HTML has no usable
listing, Smart Mode also checks for repeated records in JSON-LD and
embedded data before trying a browser. It can flag navigation pages,
download directories and publisher links to API documentation. Check
the suggested columns against the preview. Choose JSON/API manually
for configured credentials or POST requests.

A data file address (CSV, Excel, JSON, XML, ZIP or PDF), or a page that mostly links to data
files, switches to Data file mode and the screen says why. Smart Mode never switches engines to
get past a block.

## JSON and API sources

Choose **JSON / API** instead of Fast or Browser when the data comes from an API, or is hidden in
a page as JSON. Press **Send request**: ScrapeDesk shows the status, the time and the size of the
answer, and the answer as a tree. Click **Use as list of items** on the list that holds the rows,
then **Add as column** on the values you want.

- **Method.** GET asks for data. POST sends a search or a query in a body (JSON, form fields or a
  read-only GraphQL query). A POST is only sent after you tick the box that says it only asks for
  data. GraphQL text that contains a mutation or subscription is refused.
- **Login.** Pick bearer token, API key (in a header or in the address) or user name and password.
  The value is stored encrypted like any other key and never shown again. It is only sent to the
  site you typed, never to another site after a redirect.
- **Where the JSON is.** The answer itself, the JSON-LD of a web page, or the JSON hidden in a
  script (`__NEXT_DATA__`, `window.X = {...}`). ScrapeDesk reads the text of such a script; it
  never runs it.
- **More pages.** A page number, an offset, a cursor or the `Link` header, put in the address or in
  the body, with an optional "there is a next page" path so no empty last request is made.
- **Too many requests.** On HTTP 429 (or 503 with Retry-After) ScrapeDesk waits as long as the
  site asks, up to `RATE_LIMIT_MAX_WAIT_SECONDS`, slows down, and stops after
  `RATE_LIMIT_RETRIES` tries with a plain message.

## Data files

Choose **Data file** when the data is already in a file: a CSV or TSV, an Excel workbook, JSON,
XML, a ZIP that holds one of those, or a PDF with a table in it. **Upload** a file from your
computer (drop it on the box), or paste the address of a file that a site offers for download
(open-data portals, government and university sites). ScrapeDesk looks at the file and shows its
columns and first rows. You choose which columns to keep, rename and reorder, which rows to keep
(up to ten filters), how to treat repeated rows and, if you want, how many rows to take. Then
**Save and run**: the result has the same search, filter and sort view, downloads and **Changes**
tab as any other run (tick **Sort numbers by value** for columns of amounts or dates in numbers).

- **What the file is** is decided by what is inside it, not by its name. HTML pages and pictures
  are refused. Old Excel (`.xls`), OpenDocument and Word files are not read; the screen says how
  to save them as `.xlsx` or CSV.
- **Guesses you can change.** The text encoding, the separator of a CSV, the sheet of a workbook,
  the file inside a ZIP, the pages and the table of a PDF. The preview follows each change.
- **A page that only links to files.** If you paste the address of a download page, ScrapeDesk
  lists the files it found there, and you pick one. It does not scrape the page as if it were a
  list of items.
- **Scanned PDFs** need the free Tesseract program for OCR
  (<https://github.com/UB-Mannheim/tesseract/wiki>). Without it, ScrapeDesk says so; everything
  else works.
- **Safety.** A file is checked before it is read. ZIP files that unpack into something huge or
  hold paths such as `../../x` are refused, XML that tries to load other files is refused, a size
  limit applies while a file uploads or downloads, and an import that uses too much memory or time
  is stopped (limits in `.env.example`). In downloads, a cell that starts with `=`, `+`, `-` or
  `@` is always text, never a formula. A file from a web address goes through the same address
  checks as every other page, including robots.txt. Uploaded files stay on your computer in
  `data/uploads`; **Earlier uploads** on the scraper page lists them and deletes the ones you no
  longer need.

## Practice pages (work offline)

The app includes a small website at <http://127.0.0.1:8000/demo>: a shop with several pages,
a JavaScript shop, a job table, a page that `robots.txt` disallows and a page that refuses
scrapers. To demonstrate **Changes**, run the shop, edit a price in
`app/demo/products.json`, and run it again.

It also has practice APIs under `/demo/api/...` and `/demo/graphql`, for trying JSON / API mode
without a real service. Their logins are public on purpose and only work here: API key
`demo-secret-key` (header `X-Demo-Key`, or `?api_key=`), bearer token `demo-bearer-token`
(`/demo/api/search`, a POST search) and user `demo` with password `demo-password`
(`/demo/api/basic`). `/demo/api/nested` has awkward names, `/demo/embedded` hides its data in a
script and `/demo/api/limited` answers "too many requests" on purpose.

`/demo/shop-offset` is a shop that counts by position instead of page (`?offset=0`, `?offset=6`)
with no Next link, for the page parameter step, and `/demo/places` lists businesses with every
contact column, some of them missing, for the Businesses page.

`/demo/components` is a catalogue drawn by web components with open Shadow DOM three levels deep, a
Load more button inside a component (or, with `?paging=next`, a Next button that replaces the cards),
optional late drawing (`?delay=2000`) and detail pages made of components too. Use it to try Smart Mode, the visual sample, Load more and deep scraping on pages
whose content is not in the page source (see "Pages with web components" in the user guide).

`examples/` holds eleven ready-made scrapers: eight for these practice pages and three for real public
sources. `scripts/load_examples.py` saves them in a running ScrapeDesk (only on this computer,
and it runs nothing). [DEMO_WORKFLOWS.md](DEMO_WORKFLOWS.md) is a fifteen-minute demonstration
script built on them, with the numbers each scene should give; [examples/README.md](examples/README.md)
describes the files.

`/demo/data` is a practice open-data portal: permits as CSV, Excel, JSON, XML, ZIP and PDF, a
scanned PDF, a file that needs a key, a page of download links and a few files that are broken
on purpose. The **Data file** screen has buttons that fill in the addresses.

## Optional extras

Settings live in a file called `.env`. On Windows, double-click `settings.bat`; elsewhere,
open `.env` in a text editor (it is created on the first start). Save, then restart
ScrapeDesk. That file holds your passwords, so never share it.

**Optional proxy.** Leave PROXY_URL empty for normal use. For permitted
regional research with an existing provider, see [Service setup](SERVICE_SETUP.md).
Observe the same site limits across all requests. Stop on access denial.

**AI suggestions.** Adds a "Suggest with AI" box where you describe the data in words. A
simplified copy of the page is sent to the service you choose.

Review the provider's data-use policy and costs first. See [Service setup](SERVICE_SETUP.md).

**Saved API keys.** In API mode you can add request headers and parameters such as an API key.
Saved values are encrypted; the key that protects them lives in your operating system's
credential store (on Windows, Credential Manager), or in `data/.secret_key` if the computer
has none. After saving, a value shows as `********` and cannot be read back: leave it alone to
keep it, or type a new one. `SECRET_STORE` in `.env` chooses where the key lives.

**Limits.** `.env` also sets the biggest response, download and run size and the time a
request may take (see the "Limits and safety" part of `.env.example`). The defaults are
fine for most sites.

## Picking a column visually

Enter a listing address and click **Pick a column visually**. If you
already have an item selector, the picker uses it. Otherwise it tries
the top detected listing. Choose a whole item, text, table cell, link
or image. Matching positions in up to six sample items light up. Change
the field type, choose CSS or XPath, and give the column a unique name.
Click **Add to columns**, then **Test on first page**. If layouts vary,
edit the selector and test it again.

The sample is a structured view of source elements, not a screenshot.
It omits form elements, scripts and explicitly hidden content. External
styles can change what is visible on the original page. Image addresses
appear as text. Highlighting covers generated positions in the sample.
Use the preview to check manual edits and the full page.

## Following detail links

In the wizard, enable **Also open each item’s own page**. Choose the
link inside a listing card, then add columns for the detail pages.
For the practice directory at `/demo/directory`, try these settings.

| Setting | Value |
|---|---|
| Item selector | `article.listing` |
| Listing name | `h3` |
| Detail-page link selector | `h3 a` |
| Detail levels | 2 |
| Link on each detail page | `a.location` |
| Detail email | `a[href^="mailto"]` |
| Detail city | `.city` |

The first link selects one detail page per listing. At levels two and
three, the first matching link on the previous page continues the chain.
The same detail columns are checked at every level. A later nonempty
value replaces an earlier one. A missing link or failed detail request
keeps fields already collected. Test previews follow up to three listings.

By default links must use the starting scheme, hostname and port. Enter
only exact external HTTPS origins you have permission to visit. A redirect
cannot move a detail document to another origin, even another approved one.
The detail page limit counts selected detail links across all listings,
separately from the listing page limit. Set a time limit for slow sites.

## Limiting a run

In **How to run it**, set **Time limit in seconds** from 1 to 604800
(one week), or leave it at 0 for no overall time limit. The timer starts
when the worker launches and includes waits between requests. The
dispatcher requests a stop on its next check. Cleanup can take a few
more seconds. Rows already saved remain available in the stopped run.

## Pausing and recovering a run

Open the run and select **Pause** to release its worker. **Resume** continues
the same run. **Stop** cancels it permanently and retains saved rows. A paused
or interrupted run holds its scraper's place, including scheduled starts.
After restarting ScrapeDesk, review interrupted runs before resuming.

With a working credential store, multi-page HTTP listings without detail
links and paginated APIs save the next request encrypted alongside each
committed page. Keep the original encryption key and API credentials.
Browser and detail jobs and runs without checkpoints replay from the start.
Identical rows are skipped. Changed records may appear again. Searches
and read-only POSTs may repeat. Only continue with authorization.

If a browser run requests verification, use **Browser sessions** to complete
the site's permitted manual steps and save or renew a session on the same
HTTPS origin. Return to the run, select the session if prompted and resume.
A second challenge blocks the run. Stop if verification is unavailable or
the site denies access.

## Browser sessions

Use **Browser sessions** to open a separate sign-in window for a site
you are authorized to use. Supply a profile name and a direct HTTPS
sign-in URL without query parameters. Complete login and MFA yourself.
Keep the window open, return to ScrapeDesk and press **Save session**
within ten minutes. In Browser mode select that profile for the same
HTTPS origin and keep robots.txt enabled. Use **Sign in again** when a
session expires. Deleting a profile removes saved access for future runs.
Stop active runs first. Sign out at the website to revoke access there.

ScrapeDesk encrypts first-party cookies in SQLite using the API key vault.
Keep the data folder private, especially if it also holds the fallback
encryption key. A saved cookie is not proof that a site still accepts
the login. Profiles do not retain local storage, IndexedDB or passwords.
Sites requiring multiple origins, external identity providers or separate
asset hosts may not work. Signed-in runs disable proxies, external detail
origins, AI suggestions and raw worker logs. Only collect permitted fields.

## Browser workflows

Choose Browser mode and expand **Browser workflow**. Steps run on the
first listing page before extraction. Try the practice page at
`/demo/search` on your local ScrapeDesk server.

1. Enter search text using `#query` and the value `Mouse`.
2. Select option `6` using `#limit`.
3. Submit search on `#query` and wait for `article.shown`.
4. Confirm permission, then test through the last step. Testing repeats
   the preceding steps in a fresh browser.
5. Use `article.shown` for the item and `h3` for its name. Test the
   preview, then save. Use **Duplicate** under Scrapers to edit a copy.

Use only public queries and permitted read-only controls. Step values
are saved as ordinary settings. Never enter credentials or private data.
Button labels and form checks cannot guarantee a site's scripts have no
side effects. Check the target yourself before enabling a workflow.
Use up to 20 steps. The test worker also has an overall timeout.
Pagination, details and exports use their own wizard or run controls.

## Browser settings

Smart and Browser modes expose **Browser settings**. Turn off individual
resource skips if a page needs images, media or fonts. Choose one browser
page at a time for a slow site or two for independent detail pages.
Set a shorter navigation timeout in seconds, or use 0 for the app's
`REQUEST_TIMEOUT` limit. A visible window is optional. Closing it can
interrupt extraction. These options do not create a login profile.

During a run, open the run page to see the worker process count, summed
resident memory and CPU seconds for the current process tree. Memory
can include shared pages counted by more than one process. Finished
child processes drop out of the sample. These readings are not stored.

## JavaScript Next buttons

Choose the **Next button** practice page to try a listing that replaces
its rows in place. Browser mode suggests an unambiguous Next button.
Check its CSS selector in **How to run it**. Use this option alone for
permitted page changes. Buttons inside forms are excluded. For ordinary
links use the Next page selector. For rows appended to a growing list use
Load more. The Next button worker buffers extracted rows until paging
ends, subject to the response size cap. Cancelling during that stage can
lose the buffered rows. The worker waits up to five seconds for changes.

## Paging by number

If a listing uses addresses like `?page=2` without a Next link, enter
`page` in **Page number parameter** under **How to run it**. Leave the
Next and Load More selectors empty. The first address counts as page 1
unless it includes a number for that parameter. Other filters stay in
the address. Set a page limit because the site may return an error after
its last page. Leave the parameter blank for automatic link detection.

If the address counts records instead (`?offset=20`, then `40`), enter the parameter name
and set **Page parameter step** to the number of records on one page. The default, 1, means
page numbers.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

## What it does not do

- It does not solve or get around CAPTCHAs and bot checks.
- It does not enter passwords for you. Manual sign-in supports first-party cookie sessions.
  API keys, bearer tokens and Basic logins for APIs are supported.
- It does not send POST requests that could change data: a POST needs your confirmation, and
  GraphQL mutations are refused.
- It never accepts a broken HTTPS certificate. There is no setting for it. A site with a bad
  certificate stops with an explanation; on a company or university network see `CA_BUNDLE`
  in `.env.example`.
- It does not load addresses on your own computer or a private network (such as
  `http://localhost/...` or `http://192.168.0.1/...`), and it does not follow a redirect to
  one. This keeps a website from using ScrapeDesk to reach things inside your network. The
  practice pages above are the one exception.
- It reads a data file once, each time the scraper runs. It does not watch a file or a folder for
  changes, and it does not open password-protected files. Excel macros are never run.
- Auto-detect is a good first guess, not a guarantee. Unusual layouts need manual selectors.
- It reads open Shadow DOM, not closed shadow roots or the inside of frames, and it does not try to open them.
- Schedules run only while the app is open.
- It has no user accounts. Keep it on your own computer and do not expose it to the internet.

## Use it responsibly

Check a site's terms and whether it offers an API before scraping it. Keep the delay between
requests, leave "Follow robots.txt" on, and be careful with personal data: collecting it can
be restricted by law even when it is publicly visible.
