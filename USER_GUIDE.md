# First extraction and recovery

## Property card extractor

Open Properties → Property card extractor. Use only pages you have
permission to extract and reuse. Enter the full filtered URL, then choose
Static HTML or Browser for a live source. Browser renders JavaScript.
Online runs follow same-site Next links up to the page limit. The preview
and the subsequent run each load the first page. Avoid URLs with secrets.

For offline processing select Local HTML file and a UTF-8 snapshot under
3 MB. The original URL resolves relative links. Scripts are not executed.
The file must already contain the rendered card markup. Up to 1,000 unique
cards can be imported from one snapshot. Import stores extracted JSON.

Under Adjust card and field selectors, use CSS relative to each card.
Check authorization and preview the first five matches. The owner filter
accepts only FSBO, For sale by owner or Owner posted in the listing label.
Verify ambiguous labels before making decisions. Start scraping or import
the extracted cards, then use the run's Excel or CSV downloads. Review the
finished source under Properties for deduplication and manual FSBO review.

## Check FSBO status

In Properties choose a finished listing source, authorize review and show
listings. New RentCast searches store agent and office presence plus MLS
metadata. Old saved scraper definitions keep their original fields. Create
a new search for the new columns. An agent or office signal yields Agent-listed.
Two negative checks yield Possible FSBO. Missing checks yield Unknown.
MLS numbers and Standard listing type do not establish representation.

Use Review FSBO only after checking a current authorized listing. For
Confirmed FSBO the evidence must explicitly identify a sale by owner.
Record a public source name and reference without private information.
Conflicting representation evidence yields Unknown. Manual reviews apply
to that run and listing only, or the local workbook ID and address. They
do not automatically expire. Recheck before use or remove the manual review.
Select a status and Show listings before exporting Excel or CSV from
Properties. Excluding agent-listed properties alone also keeps Unknown rows.

## Review saved property listings

Open **Properties** and choose the saved FSBO workbook or a compatible
finished run under **Listing source**. Confirm authorization and select
**Show listings**. The initial filter selects Multi Family from $150,000
through $1,500,000 inclusive. **Clear filters** then **Show listings**
includes all home types and unknown prices. Location searches the address.
**Review queue only** matches listing IDs in the saved queue. Exports
contain all matches, including those beyond the current page.

The workbook and queue are read from the configured data folder as
`zillow_fsbo.xlsx` and `skip_trace_queue.csv`. They stay unchanged.
For new authorized files, use **Data imports**, finish a run with columns
`zpid`, `address`, `price`, `home_type` and optionally `detail_url`, then
return to Properties. The selector lists compatible runs among the most
recent 100. Use the existing run mapping tools for other property schemas.
The listing browser supports 10,000 rows per source. It omits contact fields
and does not refresh listings from external websites.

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

## Pages with web components

Some pages are built from web components: custom tags such as `arcgis-hub-card` that keep what they show in
a hidden "shadow" tree. Chrome's developer tools label it `#shadow-root (open)`. The source of such a page
(and a plain copy of it) stops at that boundary, so a scraper that reads only the source sees empty tags and
finds no records. This was the reason automatic detection found nothing on
<https://data.wake.gov/search?collection=dataset&source=Wake%20County>, although the browser drew its cards.

The Browser engine now reads the page the way it is drawn. Every open shadow root, however deeply nested,
is written into one inert copy of the page, with slotted content placed where the component shows it.
Smart Mode, Find data, the visual sample, CSS and XPath columns, Test on first page, Load more, JavaScript
Next buttons, deep scraping and the waits of a browser workflow all work from that copy. Nothing in the copy
runs and nothing is fetched to make it.

- **Choose the item first.** Use Smart Mode or Browser mode and press Find data, or type the component as the
  item selector (for the Wake County search page `arcgis-hub-card`) and test the columns on the first page:
  `h3 a` as the title and as a link column, `.snippet` for the description.
- **A wait step needs one visible match, not exactly one.** `wait` for `arcgis-hub-card` is correct even
  though the page has twelve of them. `click`, `fill`, `select`, `check` and `uncheck` act on a control, so
  their selector must name exactly one.
- **A failed step says why.** *No element matched this selector within N seconds* means the selector
  describes nothing on the page (or the page needs longer). Compare it with the visual sample, which shows
  what ScrapeDesk can read, before raising the wait time. When the Wake County page was checked on
  2026-12-25 its headline links started with `/maps/`, so a wait for `a[href*="/datasets/"]` matched
  nothing even though the cards were there (the catalogue changes, so look at the links you actually get).
  *N elements matched ... but none became visible* and *N elements match this selector, but this step needs
  exactly one* are the other two answers.
- **Try it offline.** `/demo/components` on your own ScrapeDesk is a catalogue of eighteen made-up datasets
  drawn three shadow roots deep, with a Load more button inside a component, optional late drawing
  (`/demo/components?delay=2000`) and a detail page for each dataset that is made of components too. Smart
  Mode finds the six cards of the first batch; set the page limit to three or more to collect all eighteen.
  `/demo/components?paging=next` shows the same catalogue with a Next button that replaces the six cards.
  A note on the page sits in a *closed* component on purpose: ScrapeDesk does not read it.
- **What is not read.** Closed shadow roots and the inside of frames (`iframe`) are not read, and nothing is
  done to open them. A component's own content that it never shows (light content it does not slot) is not
  read either. Lists that keep only the rows in view mounted give only those rows. A page with more than
  250,000 elements, or components nested more than 250 levels deep, is refused with a message.
- **Selectors.** Descendant selectors (`arcgis-hub-card h3 a`) mean the same for waits and for columns. Waits
  and clicks use the browser's own selector engine, in which `>` follows the real page; columns use the
  copy, in which slotted content sits where it is shown. A column written with `>` across a slot may need to
  become a descendant selector.

For news listings, ask for the title, URL, author, points, age and comments. A story's headline address is
preferred to its vote, hide, flag or site links, relative addresses are made absolute against the page (or its
`<base>`), and facts that sit in the table row below the headline are read as part of the same record.

### When a requested column is missing

Find data with a description says which requested columns it could not identify and why: *Not identified in
this sample — price.* means no repeating value in the records is named, labelled or marked like that, so
nothing was guessed. It then suggests picking the value with the visual sample or reading each item's own
page. *Not filled in for every record* lists columns that have a value in some records and not in others (for
example a job post on a news page has no author or points), counted over the records on the page (the
first 500). **Test on
first page** adds the same kind of note under the preview: columns with no value at all, and columns with
values in only some of the items.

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

## Counting pages by number or by offset

Some sites count pages (`?page=2`), others count records (`?offset=20`, then
`?offset=40`). Under **Page number parameter** enter the name of that address
parameter. Leave **Page parameter step** at 1 for page numbers. For an offset,
enter how many records one page holds: with a step of 20 the second page is
`offset=20`, then 40, 60 and so on, and an address without the parameter counts as
offset 0. The step only changes the address. Other kinds of paging, such as a
Next link or a button, are not affected by it. Try the practice page
`/demo/shop-offset` to see it work.

## Workflow map

The **Workflow map** on the scraper form lists what a run will do, in order:
open the page, browser steps, extract listings, follow detail links, extract
details, go to the next page, download a dataset, transform and export. Each
stage says Ready, Missing, Off or After the run, and has a button that takes
you to the setting. It changes as you fill in the form. It summarizes the
settings; it is not a second editor.

![The Workflow builder after Find data was pressed for the practice shop: the first and third stages are Ready, and the page opens on the map](docs/screenshots/workflow.png)

## Watching a browser run

A run in Browser mode shows a **Browser view** on its page: the page as the
browser last saw it, with the time of the picture. It is a small JPEG kept on
this computer. A new picture replaces the old one, at most every two seconds,
and the picture is deleted with the scraper. Use it to see why a run is stuck
on a cookie banner, a sign-in page or an empty list. A fast (HTTP) run has no
browser and so no picture, and a run that uses a saved sign-in session never
takes one. The picture shows whatever was on the page, so look at it before
you share it.

## Overview and the run page

**Overview** shows what the saved history gives: scrapers, runs, rows stored
and runs that succeeded; runs that are queued or running, completed and
failed, and the average duration; a 14-day chart with **Show as a table**;
which engines were used; recorded service usage; and recent runs. A run's page
shows its status, rows, pages, engine, the origin of the last request (never
the full address), stage, successful responses, failed requests, duplicate
rows, bytes received, requests per second, time to the page limit and time
taken. While a run is going these numbers update without reloading. The
**Log** tab is the raw crawler log.

The **Scrapers** page lists every saved scraper with its engine, its last run and the
buttons **Run**, **Edit**, **Duplicate** and **Delete**.

![The Scrapers page with five saved example scrapers, each finished](docs/screenshots/scrapers.png)

The pages fit a phone-sized window: the menu folds away behind **Menu** and the numbers
stack in two columns.

![The Overview in a window 390 pixels wide](docs/screenshots/overview-phone.png)

The pictures in this guide were taken from the running dashboard on Linux, in Chromium,
with practice data only (`scripts/make_screenshots.py`). On Windows and macOS the fonts and
window borders may look a little different.

## When a page has no records

Auto-detect and the suggestions need a repeating list. If the page is only a
navigation menu or a list of links to other pages, ScrapeDesk says "This page
looks like a navigation menu or an index of links, not a list of records. Open
the page that lists the items you want." Open that page and try again. For any
other page without repeating items it says "No repeated records found. Try a
results page or an authorized API."

## Saved sign-in sessions

**Browser sessions** shows each saved session with one of these states.
**Active**: the cookies are valid and a run can use the session. **Expired**:
use Sign in again. **Authentication required**: the site asked for a sign-in or
a check by a person; sign in again and finish any verification yourself.
**Permission denied**: the site refused the session and ScrapeDesk stops
there; ask the site for permission or use its official API. **Key
unavailable**: the key that protects saved sessions is not available on this
computer.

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

To load the businesses into a customer system, choose **Column names**
before downloading: ScrapeDesk column names (the default), **Generic CRM
import** or **HubSpot companies**. A customer-system layout downloads as
Excel, so phone numbers stay exactly as collected. HubSpot needs a company name
or a website to create a company. Industry and category are left out of the
HubSpot layout, because HubSpot accepts only its own list of industries.
ScrapeDesk has not imported a file into HubSpot, so try a few rows first.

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

## Data imports page

Choose **Data imports** in the menu. **Upload a file** takes a CSV, Excel,
JSON, XML, ZIP, .gz or PDF file by drag and drop or from a file chooser. A
file over the size limit is refused before it is sent. **Uploaded files**
lists each file with its size, the time and the scrapers that read it.
**New scraper from this file** opens Data file mode with the file chosen.
**Delete** removes the file from this computer after you confirm, and is
disabled while a scraper still reads it. **Scrapers that read a data file**
shows each one with its last run and a **Run** button. Guided setup can start
from an uploaded file too.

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
