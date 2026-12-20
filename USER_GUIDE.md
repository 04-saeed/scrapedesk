# First extraction and recovery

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

## Choose a source

Use Smart Mode when unsure. A regular listing can use HTTP. Choose Browser
when records require permitted interaction. For structured APIs use the JSON
tree, select the repeating array and choose paths relative to a single row.
Test pagination on a small sample. Avoid mixing page numbers and cursor
rules. See [source examples](README.md) for details.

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
