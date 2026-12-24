# First extraction and recovery

## Checking for missing values

Open the data for a finished run and choose **Check column completeness**.
The report scans all pages matching the current search and applied filter,
including hidden columns. Selecting rows for download does not narrow it.
Use **Filter, sort and display** to show rows with missing values in a
particular column. A filled value can still be incorrect.

## Estimating API costs

In JSON/API mode, expand **Headers, parameters and pagination**. Enter
your provider's flat USD rate per 1,000 requests. Leave it blank if unknown.
Use zero only for a known free rate. The run monitor counts API downloader
attempts, including retries and redirects, separately from robots checks.
It uses the rate saved when that run started, even after later edits.

These figures exclude previews and can miss activity between the last
statistics update and an interrupted worker. A provider may charge by
record, credit or tier, or waive failed requests. Check its billing report
for actual charges. The estimate does not enforce a spending limit.

## Choosing columns with local suggestions

Enter the page address and describe the columns, then choose **Suggest
locally**. For example, try “business names and addresses without phone
numbers or emails”. Put exclusions last, after “without”, “except” or
“excluding”. The assistant recognizes compound names such as businessName
and distinguishes emailAddress from streetAddress.

Review the selected fields before saving. This is a keyword-based suggestion
tool. The original JSON tree can still show other fields, and unmatched
requests can show remaining columns for review. Exclusions are not a privacy
filter for the underlying source or existing datasets.

In **Changes**, choose an earlier completed run and optionally select
fields such as price. Each page contains up to 200 entries per group.
Repeated keys pair in collection order, so choose a unique identifier
when possible. **Download changed rows** covers all changed records
matching the comparison, including those on other pages.

In Businesses or Properties, **Load older runs** extends the source list
by up to 100 eligible datasets. Use **Next records** and **Previous
records** to review the merge in groups of 25. Each page recomputes the
merge. **Export records** includes every retained row across pages.

Under **Scrapers**, choose **Duplicate** to create an editable copy of
an HTTP, Browser or API configuration. Review the source, proxy choice
and workflow steps. Supply any required query parameters, headers,
request body, session, permissions and schedule again. The original
scraper and its run history remain separate.

## Reuse cleaning rules

In **Clean**, preview a transformation and choose the download format,
then **Save recipe**. Each scraper holds one encrypted recipe. It includes
search and filter text, sort order, missing-value rules and column mappings.
Avoid entering credentials. On another run of that scraper choose **Load
recipe** and preview again. If the source columns changed, rebuild the
recipe. **Delete recipe** leaves source records and current controls intact.
Recipes never trigger automatic transfers.

**Workflow builder** starts a new Browser job with the step editor open.
Use **Wait for page load** for the document load event. For data that
arrives later use **Wait for element** with a visible CSS selector.
**Clear checkbox filter** unchecks a checkbox. Reconfirm authorization
after edits. Test through a step before launching the job. Forms with
submit overrides or password controls are excluded.

**Visual selector** opens the editor with **Open visual sample** beside
the source controls. Enter an authorized address, load the sample and
choose a repeated value. Review the highlighted matches before adding
the column.

Open **General settings** to choose a default Data tab download format
and 25, 50, 100 or 200 rows per page. Preferences are local to this
browser. **Documentation** includes a downloadable copy of this guide.

## Explore a dataset

Open **Datasets**, choose **Explore rows**, then **Filter, sort and display**.
Search covers all columns. A column filter narrows that search. **Apply
view** runs the filter and alphabetical sort across the dataset. Equal
values stay in collection order. Numbers sort as text unless you tick
**Sort numbers by value**, which orders cells such as 1,512.50, $825.00
and 20% as numbers and puts anything else after them. **Filled** counts
nonblank extracted fields, excluding source URL and collection time.
It does not check accuracy.

Adjust widths and visibility for reading. Export columns are independent.
After a run stops, select up to 100 records across pages. A selection
limits downloads and external transfers to those records. Clear selection
to include all matches. Applying filters or changing search clears the
selection. **Clean** and **Changes** operate separately on the run.

If a job stops, open its run to see a likely cause and a suggested
next step. **Download diagnostics** creates a JSON report containing
the local run number, app version, engine, status, counters and fixed
guidance. Review before sharing. Keep raw logs and configuration private.

The monitor shows the last request origin without paths or parameters.
Request rate uses active worker time. Time to page limit projects the
average pace after two pages. It cannot predict early stops or extra
detail requests. Snapshots update about once a second and can miss
traffic around a pause, forced stop or busy database. Duplicate counts
track repeated rows rejected at storage, including replayed rows.

**Datasets** lists runs with saved rows. **Logs** includes runs without
results. Search either by scraper name and use Older or Newer to page
through history. A log follows new entries until you scroll up.
**Schedules** lists upcoming runs in local time. Select Edit schedule,
change Repeat, then Save to update a schedule without launching a run.

## Guided setup

1. Choose **Guided setup**. Describe the columns you need, then choose
   **Shop** for local practice. For an authorized URL, select a loading
   mode and choose **Find data** or **Send request**. Review suggestions.
2. Choose **Choose fields**. Edit columns, detail links and pagination.
   API paging is under **Headers, parameters and pagination**. Select
   **Test on first page** after changes. Check sample values before
   choosing **Review limits**. A successful sample does not guarantee
   later pages will use the same layout.
3. Set page, row and time limits. Set a schedule if needed. **Save and run**
   starts immediately and opens the monitor. Use **Save** to skip the
   immediate run. Open **Clean** or select columns in **Data** for export.

For manual controls on one page choose **New scraper**. Choosing an API
connector opens a fresh manual draft. Choosing a data file address opens Data file mode.

Use **Menu** to expand or collapse navigation. Escape closes the menu
when focus is inside. On small screens the menu starts closed. **Theme**
follows your system unless you choose Light or Dark. This browser remembers
the theme and desktop menu preference when local storage is available.

Use **Proxy settings** only for authorized jobs. After saving, the optional
test asks the proxy for a tunnel to example.org on port 443. Acceptance
does not verify the destination or geographic location. Enable proxy use
in the scraper. A missing route stops that job. Run details estimate
incoming bytes and optional cost per decimal GB. The MiB limit can overshoot
by a response or chunk. Browser tunnels include overhead. Uploads, checks
and previews are outside job totals. Abrupt termination can lose the most
recent count. Consult the provider for actual charges.

## Practice without an external account

1. [Start the app](INSTALLATION.md). Open the practice shop by adding
   `/demo/shop` to the dashboard origin. Copy the full address.
2. Open a new scraper and enter the address. Use Find data. For a manual
   configuration use HTTP, set the item selector to `article` and add a
   text field called title with selector `h3`.
3. Try **Pick a column visually**. Select a value and check which other
   records match. The picker shows an inert sample. It cannot submit
   forms on the target site. Choose CSS or XPath and name the column.
4. Test on the first page. Check six titles and inspect the first and last
   records. Set the page limit to three and allow several seconds between
   requests. Save and start the scraper.
5. Watch the counters in the run. Pause after the first page and resume.
   With default shop data and distinct titles, expect 18 records in total.
   Check the log if a page fails. Stop permanently cancels that run.
6. Search the Data tab and open the Changes tab after a second successful
   run. Prefer a stable link or product ID as the comparison key. A changed
   title used as a key may appear as a removal and an addition.
7. The top CSV, JSON and Excel links download the entire saved result.
   For a subset, search the Data tab first. Expand **Export matching rows
   and choose columns** after the worker stops. Pick fields and a format.
   This includes all matching pages. A new search resets field choices.

## Clean a copy

Open **Clean** on a paused or finished run. Expand each output column to
change its name, choose a transformation or supply a missing-value default.
Select the same source twice with different part numbers to split a column.
Merge combines two original values. Keep phone region blank for international
numbers or enter the appropriate two-letter region. Use ISO dates or
YYYY/MM/DD. Number conversion expects a decimal point and optional comma
grouping. Currency formatting preserves the unit and does no conversion.

Choose whether to drop empty rows before defaults and remove duplicates
after transformation. Search and filter apply to output values. Identical
rows retain the first source URL and timestamp. Preview shows up to 25 rows
and counts unconvertible inputs. Check these before downloading. Email
validation checks syntax only. Original values remain on conversion errors.
Edits require a new preview. Leaving the run discards the recipe. The
database keeps the original run intact.

## Business and property workspaces

Choose Businesses or Properties. Add up to 20 finished runs. Map the
columns for each source independently. Leave irrelevant fields unmapped.
Use authorized public business contacts only and exclude all owner and
personal details from property sources. Check the maps yourself because
column names alone cannot determine whether a value is private.

Filters match normalized text exactly. Businesses also supports missing
or present email, website and phone filters. For exclusions, import a
UTF-8 text file up to 500 KB, one value per line without a header. The
list replaces the contents of the box. Matching checks each original
non-metadata field, including unmapped values. Case and spacing are
normalized, phone punctuation is ignored and web URLs match by host.
Use the same international dialing prefix as in the source. Reapply lists
when reopening the page. They are not stored or applied to ordinary runs.

With duplicate removal on, the first matching row wins. Business matching
uses the name, address and location when available. Property matching
uses parcel, county, state and country. Missing identifying information
falls back to comparing all mapped fields. Review duplicate counts before
downloading. Choosing CSV produces a flat table for CRM field mapping.
Keep the source URL, run ID and collection time for audit purposes.

Business contact completeness gives 25 points each for presence of phone,
email, website and address. Quality reports the rounded percentage of six
checks covering name, address, attribution, phone shape, email syntax and
website shape. These checks cannot establish validity or consent.

## More downloads

- JSON Lines writes one object per line. XML and SQLite support other
  tools. Excel uses text cells and repeats headers on additional sheets.
  Choose JSON for long text because Excel cells here use at most 32,000
  characters. Allow free local disk space for the temporary download.
- **Download changed rows** on Changes includes current values of modified
  records for the applied comparison, including those beyond the display
  limit. New and removed records are excluded.
- **Failed URLs** exports recorded HTTP and request failures. Query strings
  and fragments are removed. Signed-in addresses show only the origin.
  Earlier jobs without failure tracking can return a header alone.
- **Export rules** downloads a reusable extraction template. It excludes
  authentication, query strings, workflow inputs, request bodies and
  schedules. Review paths, selectors and collected fields before sharing.

## Compare prices or other fields

Open a completed run, select Changes and choose an earlier successful run
of the same scraper. The menu lists up to 500 earlier runs. Select price
or any combination of columns and press **Compare fields**. Clear all
checkboxes to compare everything. Choosing another baseline resets the
selection. Added and removed records remain visible. Price differences
use the collected values, so formatting changes count too. Check that
both snapshots use the same stable key and currency before drawing conclusions.

## Describe fields

In New scraper, enter the page address and a short description such as
“business names, emails and addresses”. Choose **Suggest locally**. The
app reads the source, matches English field names and common synonyms,
and suggests steps using the structures it actually detects. Unmatched
fields may need a detail page or manual selection. A suggested link is a
candidate only. Check permission and preview the detail selectors.

**Suggest with AI** is optional. It sends a cleaned description and page
structure including simple class names to your configured service. Avoid
private data. Suggestions accept a restricted set of CSS selectors and
cannot supply executable steps. Use local mode for signed-in pages, API
sources and workflows.

## Choose a source

Use Smart Mode when unsure. A regular listing can use HTTP. Choose Browser
when records require permitted interaction. For structured APIs use the JSON
tree, select the repeating array and choose paths relative to a single row.
Test pagination on a small sample. Avoid mixing page numbers and cursor
rules. See [source examples](README.md) for details.

## Load a data file

Choose **Data file** on **New scraper** when the data already sits in a
CSV, Excel, JSON, XML, ZIP or PDF file. Drop the file on the box or paste
the address of a file. ScrapeDesk shows what it found: kind, size, rows,
columns with examples and the first rows. Change a guess (encoding,
separator, header row, sheet, ZIP member, PDF pages) and the preview
follows. Keep, rename and reorder columns, add up to ten filters (a row
must pass all of them), pick how repeated rows are treated and a row
limit, then **Test on the first rows** and **Save and run**.

A page that only links to files lists them; choose one. Pictures, web
pages, old `.xls` workbooks and password-protected files are refused
with a reason, and nothing is kept. Scanned PDFs need the optional
Tesseract program. **Earlier uploads** lists files in `data/uploads`
and deletes those no scraper uses; nothing is deleted automatically.
Limits and their `.env` names are in `.env.example`.

## When a job needs attention

| State | Action |
|---|---|
| Paused or interrupted | Review the log and resume the same job. Browser and detail runs can repeat earlier requests |
| Sign-in required | Renew the original profile in Browser sessions and return to the run |
| Manual verification required | Complete permitted verification yourself, save the session and resume once |
| Blocked | Stop. Check permission and look for an authorized dataset |
| Partial or failed | Inspect the message and saved rows before deciding whether to retry |
| Stopped | Saved records remain available. A new run starts separately |

## Schedule a collection

Under Repeat select a preset, a custom interval of 15 to 43,200 minutes,
or a single future local time. Use **Save** to wait for that time. **Save
and run** also starts a manual job immediately. One-time schedules are
stored in UTC and clear when queued. Recurring intervals count from each
enqueue, so a delayed start can shift the next run. A missed interval
queues once when the app next becomes available.

Leave the server running for schedules. Paused runs can defer scheduled
work for the same scraper. Deleting a scraper also deletes its historical
results. Export anything you need to retain first.

## Retrying a failed job

Open the failed run and choose **Retry** to start from the beginning
with current credentials. The original run and its records stay in history.
Confirm permission before repeating a workflow or POST request. If another
job is active, finish it first. If settings changed, review **Edit scraper**
and start a new run with the intended settings. For a paused or interrupted
job, use **Resume** to continue the existing run instead.
