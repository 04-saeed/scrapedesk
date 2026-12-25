# Dashboard API

GET /api/runs/{id}/completeness returns total and a columns list containing
name, present and missing counts. It accepts the items search, filter and
selected IDs. It scans all matching rows without paging or sorting. Absent
keys, nulls, empty strings and ASCII whitespace alone count as missing.
Zero and false count as present. No cell values are returned.

Scraper configuration accepts optional api_usd_per_1000 from 0 through
1,000,000. GET /api/runs/{id} includes meter.api_attempts for newly metered
runs and meter.api_estimated_usd when an attempt and a rate are present.
The estimate is attempts multiplied by the run's rate divided by 1,000.
Missing estimates indicate unavailable data. Older runs may lack these fields.

POST /api/runs/{id}/retry queues a fresh manual job for a failed run.
The response contains run_id. Supply confirmed=true only after confirming
permission to repeat POST requests or workflow actions. A nonfailed run,
missing confirmation, changed configuration or active job returns 409.
Configuration comparison includes schedule settings. Credentials come
from the current store. No historical credentials are restored.

GET /api/runs/{id}/changes accepts offset for paging the added, removed
and changed groups together. Counts cover the entire comparison. Each
group returns up to 200 entries. The changes/export endpoint streams
all changed rows for the selected baseline and fields.

PUT /api/runs/{run_id}/clean/recipe?format=csv replaces the scraper’s
saved recipe with a validated cleaning request. The editor supports one
filter. GET on the same path returns recipe and format for a compatible
run, or 404 when absent and 409 if inaccessible or incompatible. DELETE
removes the recipe across the scraper’s runs. No records are modified.

GET /api/runs/{id}/items returns ids in row order alongside rows, columns
and total. Both items and export accept field, match (contains, equals,
empty, present), value, sort, direction (asc or desc), and up to 100
repeated selected record IDs. Filters combine with q. Comparisons use
SQLite text ordering with ASCII case folding and stable ID tie breaking.
The deliver endpoint accepts the same options in a nested view object
with selected as an array. All IDs are scoped to the requested run.

GET /api/runs/{id}/diagnostics downloads a no-store JSON report.
diagnosis is null or a three-part list of issue, explanation and next
action. Reports exclude raw messages, URLs, logs, row content and
configuration. Only known engine and status values are included.

GET /api/runs/{id} includes nullable meter snapshots. Requests count
Scrapy downloader attempts including retries and site rules. Success counts
2xx responses. Failures include 4xx, 5xx and downloader exceptions. Browser
subresources are outside these counts. Bytes use the engine download
budget. Active runs may include recent, the latest three rows limited
to the first four selected columns and 160 characters per value.

GET /api/run-index returns rows and a more flag. Use datasets=true to
exclude empty runs and search for a literal substring in the saved name.
Results descend by run ID. Pass the last ID as before to fetch the next
50 entries. Entries omit scraper settings and row contents.

GET /api/stats uses a single SQLite read transaction. by_status counts
all retained runs. engines counts started runs and stored page counters
by configured mode. API pages exclude previews and are not billable
request counts. average_seconds measures elapsed start-to-finish time
including pauses. usage contains proxy_bytes from retained runs,
ai_requests from retained daily counters, api_attempts from metered API
runs, api_unpriced_attempts for attempts without a rate, and
api_estimated_usd for the priced API subtotal. priced_usd combines priced
API, AI and proxy estimates. Null means no recorded price. An explicit
zero rate counts as priced. Success rate counts completed
runs among completed, partial, failed and blocked outcomes.

POST /api/runs/{run_id}/deliver requires X-ScrapeDesk: 1 and JSON with
kind (rest, webhook or sheets), action (test or send), destination,
optional token and confirmed=true. Sheets requires an OAuth token.
For send, include columns, search string q and expected_rows matching
the completed run. Limits are 1,000 rows and 1,000,000 encoded bytes.
REST receives an array of objects. Webhooks receive
`{"event":"export","rows":[...]}`. Sheets receives a RAW values matrix.
Treat incoming strings as untrusted text in downstream applications.
The response reports recipient HTTP status and submitted data row count.
Acceptance does not establish downstream processing. No automatic retry.
HTTP 409 indicates missing confirmation, locked credentials or stale count,
422 invalid selection or blocked destination and 502 recipient or transport failure.

GET /api/proxy/settings returns sanitized settings and last test status.
PUT replaces the profile with mode environment, direct, custom or dataimpulse.
Custom routes require a public host and authorization. Plain HTTP logins
require allow_plain_http. POST /api/proxy/test?confirmed=true performs a
potentially billable CONNECT check. GET /api/runs/{id} includes proxy_usage
for proxy jobs, with bytes, budget_mb and nullable estimated_usd when measured.

Use the loopback address printed by the launcher. The routes below are relative
to `/api`. Include `X-ScrapeDesk: 1` for every write and send JSON bodies
with `Content-Type: application/json`. The header protects against ordinary
cross-site browser submissions. Any local process can supply it. Keep the
server private. Never put credentials in URLs.

## Try a local preview

Run this PowerShell example from the project root with the dashboard open.
It reads the built-in shop without saving a scraper.

```powershell
$port = [int](Get-Content data/port.txt)
$root = "http://127.0.0.1:$port"
$source = @{
    start_url = "$root/demo/shop"
    mode = "http"
    item_selector = "article"
    fields = @(@{name="title"; selector="h3"})
    max_pages = 1
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri "$root/api/preview" -Headers @{"X-ScrapeDesk"="1"} -ContentType "application/json" -Body $source
```

## Configure and save

| Method and path | Purpose |
|---|---|
| GET /meta | Version, optional service availability and credential store type |
| GET /stats | Database statistics |
| POST /detect | Find candidate records. Mode auto allows engine selection. Optional wanted text requests local ranking, advice and possible detail selectors |
| POST /pick | Return inert HTML field samples for a source and item selector |
| POST /workflow/test | Run the submitted browser steps and return completed step count, HTTP status and match count. A failed step answers 422 with the step number and the reason: no element matched, none became visible, or too many matched for a step that needs one |
| POST /preview | Extract sample rows from a complete configuration. Besides `count` and `rows` it returns `empty_columns` (columns with no value in any row read) and `partly_empty_columns` (`name`, `empty`, `of`). Detail columns are judged only on the rows whose detail page was read |
| POST /ai-suggest | Request optional selector assistance |
| GET /scrapers | List saved configurations |
| POST /scrapers | Save a configuration and return the created record with HTTP 201 |
| GET /scrapers/{id} | Read a saved scraper |
| PUT /scrapers/{id} | Replace its configuration |
| DELETE /scrapers/{id} | Delete the scraper, saved API secrets, runs and rows. Returns 204 |
| POST /scrapers/{id}/run | Return a run_id with HTTP 202. An existing active run can be returned |

The request models in `app/models.py` define field limits. Save a concrete
mode of http, browser or api. HTML records use item_selector and fields
with relative selectors. API fields use names and JSON paths. Use the
dashboard's credential controls for authenticated sources. Treat previews
and workflow tests as real requests to the source.

For a listing with no Next link, html_page_param names the address parameter
that holds the page. html_page_step (1 to 10000, default 1) says how far it
moves each page: 1 for page numbers (page=2, 3), or the number of records one
page holds for an offset (offset=20, 40). The first address counts as the
first page. A step other than 1 needs html_page_param. A start address in
which the parameter appears twice, or holds something other than a whole
number of up to 12 digits, is refused with 422 when the configuration is
saved or previewed.

For one execution, set schedule_once to a future ISO timestamp with a UTC
offset and schedule_minutes to zero. For recurring jobs leave schedule_once
null and use 15 to 43,200 minutes. Zero minutes and null disable scheduling.

## Monitor and recover

| Method and path | Purpose |
|---|---|
| GET /runs | Optional scraper_id and limit from 1 to 500, default 100 |
| GET /runs/{id} | Run snapshot, state, message and counters. Running jobs include a resource sample when available |
| POST /runs/{id}/pause | Pause a queued or running job |
| POST /runs/{id}/resume | Requeue a recoverable job. Workflows, POSTs and waiting states require explicit confirmed=true |
| POST /runs/{id}/stop | Cancel, retaining committed rows |
| GET /runs/{id}/items | Search with q and zero-based offset. Limit defaults to 50 and cannot exceed 500. Returns total, columns and rows |
| GET /runs/{id}/changes | Compare to the previous completed run. Returns counts and up to 200 added, removed and changed entries each. Null previous_run means comparison unavailable |
| GET /runs/{id}/log | Redacted log tail of up to 20,000 characters |
| GET /runs/{id}/screenshot | The latest picture the browser took of a Browser-mode run, as image/jpeg with no-store caching. Returns 404 when none was kept: a fast run has no browser, a run that uses a saved sign-in session is never photographed, and deleting the scraper removes the picture. The run object's screenshot_at holds the time of the picture, or null |
| GET /runs/{id}/export | Download all saved rows or use q for search and repeat column for an ordered subset |
| GET /runs/{id}/changes/export | Current versions of modified records, with the same baseline and field options as changes |
| GET /runs/{id}/failures | Distinct recorded request failures with sanitized URL and reason |
| GET /runs/{id}/configuration | Sanitized JSON template of extraction rules for this run |

Row, change and failure downloads accept format values csv (default),
xlsx, json, jsonl, xml or sqlite. SQLite files contain records(id, data)
with JSON objects and columns(position, name) in display order. XML uses
record elements with named field children. A private temporary file is
written before transfer and removed when the response closes.

Items, export and completeness accept one view: field (a column), match
(contains, equals, empty or present), value, sort (a column), direction
(asc or desc), numeric and selected row ids. `numeric=true` sorts cells
such as 1,512.50, $825.00 and 20% by their number, with other cells after
the numbers in saved order. Without it values sort as text.

For historical comparisons use `GET /runs/42/changes?baseline=15&field=price&field=stock`.
The baseline must be an earlier completed run of the same scraper.
Omit field to compare all non-metadata columns. The response includes
columns and up to 500 earlier history entries. Added and removed counts
are independent of the selected fields.

## Data files

A scraper whose mode is `file` reads a data file instead of loading pages.
Set `file_id` (an upload) or `start_url` (a file address or a page of
download links). Optional choices are `file_member` (ZIP member),
`file_sheet`, `file_encoding`, `file_delimiter`, `file_header`,
`file_skip_rows`, `file_item_path`, `file_pdf_mode`, `file_pdf_strategy`,
`file_pages`, `file_ocr`, `file_columns`, `file_filters` (up to 10 of
column, op and value), `file_dedupe` (none, exact or key with
`file_dedupe_keys`) and `file_row_limit`. Rows are saved only while the run
is running, so a recovered run takes no more rows from an import.

| Method and path | Purpose |
|---|---|
| POST /files/upload?name= | Body is the file. It is counted while it arrives. Over MAX_UPLOAD_MB the answer is 413 and nothing is kept. A page, picture or unreadable kind is refused with 415 and not kept. Returns id, name, size, sha256 and kind |
| GET /files | Uploads, each with the scrapers that use it |
| DELETE /files/{id} | Deletes an upload. 409 while a scraper uses it, 404 if unknown |
| POST /files/inspect | Kind, size, choices, columns with examples and first rows of an upload or file address. A page of download links answers page true with its links. Nothing is saved |
| GET /files/ocr | Whether the optional Tesseract program is installed, and its languages |

## Cleaning a copy

POST /runs/{id}/clean accepts a recipe for paused or finished runs. For example

```json
{
  "columns": [
    {"source":"title","name":"Product","operation":"normalize"},
    {"source":"price","name":"Amount","operation":"currency"}
  ],
  "filters":[{"name":"Amount","test":"present"}],
  "sort":"Product", "distinct":true, "skip_empty":true
}
```

Preview returns columns, rows, counts and invalid conversion counts. Use
offset and limit (1–100) to page through it. Supplying format downloads
all matching rows. The source URL and timestamp are always included.
See app/clean.py for validated operations and options.

## AI controls

GET /ai/settings reports configuration without credentials and today's
aggregate usage. PUT /ai/settings accepts provider, model, api_key, limit,
input_rate and output_rate. Use eight asterisks to preserve a key on the
same endpoint. Supported providers are off, ollama, gemini, openai, claude
and compatible. POST /ai/test?confirmed=true uses one real provider request
with synthetic input. HTTP 429 indicates local quota exhaustion.

## Authorized workspaces

GET /workspaces/business and /workspaces/property return target fields and
eligible sources among the latest 500 runs. POST to the same path for a
preview. Use format for downloads or offset and limit for preview pages.
For example, after checking authorization and actual source column names,

```json
{
  "authorized": true,
  "sources": [{"run_id": 12, "mapping": {"business_name":"name","city":"city"}}],
  "filters": [{"name":"city","test":"equals","value":"Amman"}],
  "distinct": true
}
```

Business requests can include suppression as a newline-separated string.
Up to 20 finished run snapshots can be combined. Each output retains source
metadata. Use the same request body to reproduce a preview or download.

For business data, `crm=generic` or `crm=hubspot` renames the downloaded
columns for a customer-system import and requires `format=csv` or `format=xlsx`;
any other combination returns 422. The HubSpot layout drops industry and
category. Without `crm` the downloaded columns keep the ScrapeDesk names.

## Manual sessions

GET /profiles returns profile metadata. POST /profiles/login accepts a
name, HTTPS address, authorized flag and optional profile_id for renewal.
The user signs in directly in a separate browser. Keep the returned ticket
private. POST /profiles/login/{ticket}/save saves first-party cookies.
DELETE /profiles/login/{ticket} cancels. DELETE /profiles/{identity}
removes a profile. Resume an unsigned waiting_verification job with
profile_id only after permission and same-origin verification. Renew an
existing profile in place.

Errors include a detail field. Check the custom header on 403, refresh
missing resources on 404, reload state on 409 and correct validation
issues on 422. A successful queue response does not guarantee extraction.
Check the final job status before relying on totals.
