# Checks that only your PC can do

Everything in the automated test suite runs on Linux in the cloud workspace, against local servers and ScrapeDesk's
own practice website. Nothing there has touched Windows or a real website. This file lists the checks that need
your PC, with the exact steps and what a good result looks like. Run them when you have a few minutes, and tell me
what you see (a short description or a screenshot is enough; **never paste a password or key**).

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
