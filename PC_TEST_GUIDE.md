# Checks that only your PC can do

Part of the automated suite has been run on Windows by earlier sessions on your PC, at the commits named in
`TEST_REPORT.md`. Everything newer, and everything run in the cloud workspace, ran on Linux against local servers
and ScrapeDesk's own practice website. This file lists the checks that need your PC, with the exact steps and what
a good result looks like. Run them when you have a few minutes, and tell me what you see (a short description or a
screenshot is enough; **never paste a password or key**).

Nothing here is required for the work to continue. The results are written into `PROGRESS.md` when you report them.

Each section says which part of the program it checks. New sections are added at the end of every milestone.

## A. The automated suite on Windows (about 10 minutes)

Checks: everything, on Windows with your Python 3.14.

1. Open PowerShell in the project folder: `cd C:\Users\dvd\Projects\scrapedesk`
2. `.venv\Scripts\activate`
3. `pip install -r requirements-dev.txt`
4. `python -m pytest -q -p no:cacheprovider`

Good result: a last line such as `500 passed in 600s`. If something fails, send me the failing test names and the
last 20 lines. Failures on Windows that do not happen on Linux are exactly what this check is for.

## B. Start, update and credential store (milestones 2A, certificates, 2E)

Checks: `start.bat` installs the new packages (`certifi`, `graphql-core`), the encrypted key store on Windows.

1. Double-click `start.bat`. The first start after this update installs two small packages and then opens the dashboard.
2. Open **New scraper**, choose **JSON / API**, enter `http://127.0.0.1:8000/demo/api/search`, set **Method** to
   "POST: send a search or a query", tick "I am allowed to send this request...", set **Kind of body** to JSON and type
   `{"query": "", "page": 1, "page_size": 3}` in **Body**, set **Login** to "Bearer token" and type
   `demo-bearer-token` in **Token** (this practice token is public), then press **Send request**.
   Good result: "HTTP 200 OK", a time, a size and a tree with `hits`.
3. Press **Save**. Open **Windows Credential Manager** (Start menu, type "Credential Manager"), then **Windows
   Credentials**. Good result: an entry whose name contains `ScrapeDesk`. Edit the scraper: the token box shows `********`.

## C. Certificates on a real website (Fast mode)

Checks: Fast mode refuses broken HTTPS certificates and accepts normal ones. These addresses are public test servers
made for exactly this purpose; each check sends a few requests.

For each address, create a scraper in **Fast** mode and press **Find data** or **Test on first page**.

| Address | Good result |
|---|---|
| `https://books.toscrape.com/` | Works, finds the book list. |
| `https://expired.badssl.com/` | Refused, with a message that the certificate has expired. |
| `https://self-signed.badssl.com/` | Refused, with a message that the certificate is not trusted. |
| `https://wrong.host.badssl.com/` | Refused, with a message that the certificate is for another name. |

If `books.toscrape.com` is refused with "security certificate could not be verified", your network inspects HTTPS
(many university and company networks do). Follow the `CA_BUNDLE` / `TRUST_SYSTEM_CERTIFICATES` steps in `.env`
(described in `.env.example`) and try again.

## D. Browser mode and cleanup on Windows

Checks: that Chromium is started, used and cleaned up on Windows.

1. New scraper, **Browser** mode, address `https://quotes.toscrape.com/js/`, **Find data**. Good result: the list of quotes.
2. Run a Browser-mode scraper with 20 pages and press **Stop** after a few seconds.
3. In PowerShell run:
   `Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.ExecutablePath -like '*ms-playwright*' } | Select-Object ProcessId`
   Good result: no rows (any Chrome you use yourself is not in that folder and is never touched).
4. Close ScrapeDesk with `Ctrl+C` while a Browser-mode run is going, then run the same command. Good result: no rows.

## E. A real public API (JSON / API mode)

Checks: GET, a list at the top of the answer, status/time/size, and the rate-limit headers, against GitHub's public API.
GitHub allows 60 requests an hour without a key; this check sends fewer than 10.

1. New scraper, **JSON / API**, address `https://api.github.com/repos/scrapy/scrapy/releases?per_page=10`, **Send request**.
2. Good result: "HTTP 200 OK", **Response headers** include `x-ratelimit-remaining`, the tree shows a list at the top, and
   **Use as list of items** followed by **Add as column** on `tag_name` and `published_at` gives columns.
3. **Test on first page**, **Save and run**. Good result: 10 rows, exported with **Download** as CSV.

## F. Data files (milestone 2F)

Checks: the **Data file** screen on Windows with your own files, and one real public dataset. The
importer was tested on Linux against the practice open-data portal only; nothing in this section has
run on Windows or on a real website yet.

First start ScrapeDesk with `start.bat`. This update adds four small packages (`pdfplumber`,
`pillow`, `defusedxml`, `charset-normalizer`), so the first start takes a minute longer.

**F1. The practice files (no internet needed).**
1. **New scraper**, choose **Data file: CSV, Excel, JSON, XML, ZIP or PDF**.
2. Press **Permits (CSV)** under "Practice data files", then **Look at the file**.
3. Good result: "Delimited text (CSV, TSV or similar)", about 40 rows, nine columns with examples,
   and a preview table. Untick one column, rename another, add a filter such as `value` is greater
   than `1000`, press **Test on the first rows**, then **Save and run**. The run has the rows that
   pass the filter and shows a **File** fact (not "Pages"). Under **Filter, sort and display**
   choose `value`, tick **Sort numbers by value** and press **Apply view**: 1,512.50 now comes
   after 825.00. **Export matching rows and choose columns** downloads the same rows in that order.
4. Repeat with **Permits (Excel)** and **Permits (PDF)**. Good result: the same permits, found as
   an Excel workbook and as a table inside a PDF.

**F2. Your own file, uploaded from Windows.**
1. In Excel, type a few rows with Arabic or accented text (for example a column of names), and
   save it twice: as **CSV UTF-8** and as **CSV (Comma delimited)** (Windows saves the second one
   in an older encoding).
2. Drop each file on the box on the **Data file** screen. Good result: both show the text
   correctly. The **Text encoding** box shows ScrapeDesk's guess in grey (for the second file
   usually Windows-1256 for Arabic); if letters look wrong, type an encoding such as
   `windows-1256` in that box and the preview follows.
3. Drop an Excel workbook (`.xlsx`) with two sheets. Good result: a **Sheet** menu appears.
4. Drop a ZIP that holds a CSV and a text file. Good result: a **File inside the ZIP** menu appears.
5. Try a picture or a web page saved as `.html`. Good result: refused, with a plain reason, and no
   file is kept.
6. **Earlier uploads** (under the file box) lists your uploads. Delete one: it asks first, then it
   is gone.

**F3. One real public dataset, by address.** Our World in Data publishes a data address for every
chart, meant to be loaded by programs. Paste this into the web address field of the **Data file**
screen (choose "A file on the web") and press **Look at the file**:
`https://ourworldindata.org/grapher/population.csv?v=1&csvType=full&useColumnShortNames=false`
Good result: columns such as `Entity`, `Code`, `Year` and the population, and many thousands of
rows. If the site's `robots.txt` does not allow it, ScrapeDesk says so and does not download it:
that is also a correct result, and the message is what to send back.

**F4. Scanned PDFs (optional).** Only if you want to test OCR: install the free Tesseract program
for Windows (<https://github.com/UB-Mannheim/tesseract/wiki>), restart ScrapeDesk, then in
**Data file** choose "A file on the web" and enter `http://127.0.0.1:8000/demo/data/scan.pdf` (a
practice PDF that is only a picture of text), or use a scanned PDF of your own. Without Tesseract,
ScrapeDesk says that OCR needs it and that nothing else is affected; with it, a button **Read the
pictures with OCR** appears and the text of the scan shows in the preview ("PERMIT 4471 APPROVED"
and two more lines for the practice file). Set `TESSERACT_PATH` in `.env` if ScrapeDesk does not
find it.

## G. Checks added after the last Windows run (Phase 7)

Checks: the whole suite and the newer features on Windows, the opt-in rehearsals, Git itself, the
dependency list and a few real public sources. Use the project's own virtual environment (`.venv`),
never the global Python. Open PowerShell in the project folder first.

**G1. The whole suite.**
`.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` then
`.venv\Scripts\python.exe -m pytest -q --tb=line -rs`
Good result: no failures. Skips are listed with their reasons (a forced-kill test and a Unix
permissions test are skipped on Windows). Send me the last lines and any failing test name. This is the
first Windows run of the data file importer and of everything added since the last Windows regression.

**G2. Git and the ignore rules.** `git status --short` should list only files you expect (no `.env`, no
`data\`, no `.venv`). The security tests include a check that runs only inside a Git checkout:
`.venv\Scripts\python.exe -m pytest -q tests/test_security_basics.py -rs`
Good result: no failures and no skip that says "needs a Git checkout".

**G3. Clean installation.**
`.venv\Scripts\python.exe -m pytest -q tests/windows_install.py`
This needs the internet and takes a few minutes. It builds a second environment in a temporary folder and does not
touch your data. Good result: both tests pass. (A Linux version, `tests/linux_install.py`, passed once in the
cloud on Ubuntu 24.04.)

**G4. Dependency check.**
`.venv\Scripts\python.exe scripts\check_advisories.py --installed`
The script could not reach the internet from the cloud workspace, so it has not been run on the current list.
Good result: no flagged version, except possibly Pillow 13.0.0 (advisory GHSA-rr9w-vmjp-9cg9, no fixed release, only
`PIL.ImageMath`, which nothing here uses; see `SECURITY.md`). Send me the output.

**G5. The refusal to start on a network address.** This does not change your files:
```
$env:HOST = "0.0.0.0"
.venv\Scripts\python.exe run.py
Remove-Item Env:HOST
```
Good result: the second line prints "ScrapeDesk will not start with HOST=0.0.0.0..." and returns to the prompt without
opening a window. The third line restores your session.

**G6. Public sources, one request at a time.**
```
$env:SCRAPEDESK_LIVE_REPORT = "live-results.md"
.venv\Scripts\python.exe -m pytest -q tests/live_sources.py -rs
```
Each case reads the site's `robots.txt` first and is skipped, not forced, when it is not allowed; requests are two
seconds apart. The sites are books.toscrape.com, quotes.toscrape.com, the USGS earthquake feed, the GitHub API and
OpenStreetMap's Overpass service. Send me `live-results.md` (it holds addresses without their query parts, counts and
timings, no secrets). Cases that cannot run are written as "not run", never as a pass. Delete the file afterwards if you like.

**G6b. Web components and a news front page, real sites (slow on purpose).**
```
$env:SCRAPEDESK_LIVE_REPORT = "live-results.md"
.venv\Scripts\python.exe -m pytest -q -s -rs tests/live_shadow.py
```
Two cases: the Wake County open-data search page (its `robots.txt` asks for 60 seconds between requests, so the case waits
61 seconds, loads that one page and opens no dataset page) and the Hacker News front page (one request after a 31-second
pause). Allow about four minutes and do other work later. Good result: two passes, or a skip with its reason when a site's
`robots.txt` does not allow the request. A case that cannot run is written as "not run", never as a pass.

**G6c. Web components on your own computer.**
```
.venv\Scripts\python.exe -m pytest -q tests/test_components.py tests/test_component_pages.py tests/test_adjacent_rows.py
```
Good result: every test passes (about four minutes on the Linux test machine; Windows may take longer). These use the
practice page `/demo/components` and need no internet.

**G7. Browser view.** Run a Browser-mode scraper on a practice page (for example **Shop (JavaScript)** from
Guided setup), open the run and look for **Browser view**. Good result: a picture of the shop page with the time
under the heading. Run an ordinary fast scraper: it has no **Browser view**.

**G8. The saved examples.** With ScrapeDesk running (`start.bat`), open a second PowerShell in the project folder:
```
.venv\Scripts\python.exe scripts\load_examples.py --list
.venv\Scripts\python.exe scripts\load_examples.py
```
Good result: the list shows eleven examples, the second command saves the eight that read the practice site
("Saved: practice-shop ..." and so on) and refuses nothing. Running it again says "already saved" for each and
changes nothing. In the dashboard, open **Scrapers**, run **Practice: shop** and compare with the table in
`DEMO_WORKFLOWS.md` (3 pages, 18 rows). To try the three public-source examples (they need the internet and keep
`robots.txt` on), run `.venv\Scripts\python.exe scripts\load_examples.py --all`, then run `real-books-toscrape`
(2 pages, 40 rows) and `real-quotes-toscrape-js` (1 page, 10 rows). The examples are checked for shape by the tests,
but no test has run the three public ones. Not run on Windows yet.

**G9. The demonstration pictures.**
`.venv\Scripts\python.exe scripts\make_screenshots.py --out screenshots-check`
This starts a throw-away copy of ScrapeDesk on its own port with its own empty data folder (yours is not read or
changed), runs five practice scrapers and takes ten pictures with the Chromium that Playwright installed. Good
result: ten PNG files in `screenshots-check` and the last line says so. The ten pictures in `docs\screenshots`
were taken on Linux; Windows pictures will differ in fonts and scrollbars, which is expected. Delete
`screenshots-check` afterwards if you like. Not run on Windows yet.
