# Optional services

## RentCast sale listings

Open Properties → New area search · RentCast. Supply a case-sensitive city
and two-letter state or a five-digit ZIP. Optional filters cover property
type and inclusive price limits. A separate RentCast API key is required.
It is encrypted with the saved scraper. Saving alone makes no provider call.
Select Start now to run, or rerun from Scrapers. Successful API requests
count toward provider usage. Begin with one page. Each page requests 100
records and offset advances by 100. A page limit is not a billing cap.

Select a finished run in Properties → Listing source and confirm permission
to review it. Data and exports are also available from the run. Listings
are active sale records, not verified FSBO results. The integration selects
property fields only and does not populate the local Zillow review queue.

[Sale endpoint](https://developers.rentcast.io/reference/sale-listings)
and [search syntax](https://developers.rentcast.io/reference/search-queries).

## Scrape.do account checks

Restart ScrapeDesk and open General settings. Paste the token into the masked
Scrape.do field. Test connection checks the typed token without saving it.
Verify and save token performs its own check before encrypting the token
in the local vault. Refresh credits uses the stored token. Remove saved
token clears the local value without revoking it at the provider.

The [usage endpoint](https://scrape.do/documentation/api-response/usage-stats/)
receives the token in its HTTPS query. ScrapeDesk refuses redirects, suppresses
HTTP client request logging for the check and limits checks to ten per minute
per server process. Usage is fetched on demand. The settings panel does not
send listing requests or change the transport used by existing jobs.

## Sending selected rows

In a completed run, search and choose columns under **Export matching rows
and choose columns**. Open **Send to an external service**. Confirm the
recipient and your right to share those rows. The app accepts a one-time
bearer token and clears the token field on submission. Re-enter it after
a test. Keep webhook URLs private. Tests disclose the destination path
and supplied authorization to the service.

For Google Sheets, enable the Sheets API in your own project and obtain
a short-lived OAuth access token with permission to edit the target.
Enter the spreadsheet ID from its URL. [Testing reads metadata](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/get).
The [append request](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/append)
adds a header and text rows to the table at A1 on the first visible tab.
Use a dedicated blank sheet. Every submission includes headers. Check the
destination before retrying an uncertain delivery to avoid duplicates.

For a webhook or REST receiver, use a public HTTPS URL on port 443.
Testing uses HEAD. Some recipients reject HEAD even when POST works.
Verify support for the JSON format in [the API guide](API_DOCUMENTATION.md).
For a CRM that requires a file, use the local CSV export and map fields
in the CRM import wizard.

Start with the [offline practice workflow](USER_GUIDE.md). It needs no
service keys. Chat subscriptions do not supply application credentials.
Do not assume that an API request or proxy transfer is free.

## Proxy settings

Choose the existing environment route, direct only, a public HTTP or HTTPS
proxy, or DataImpulse. Use only authorized routes. Prefer HTTPS. Plain HTTP
can expose proxy credentials. DataImpulse uses its documented HTTP gateway
and requires explicit acknowledgement. See [protocols](https://docs.dataimpulse.com/proxies/protocols),
[country targeting](https://docs.dataimpulse.com/proxies/targeting) and
[session IDs](https://docs.dataimpulse.com/proxies/parameters/session-id).
The app accepts an optional fixed session ID and country code. Never use
these to bypass restrictions. Saving replaces the encrypted dashboard
profile, so re-enter the login and session each time.

## Public API connectors

Open **API connectors**, enter search inputs and select **Review in editor**.
The editor starts a fresh draft without credentials or a schedule. All
presets default to one page. Inspect the endpoint before entering any key.
The initial public queries require no paid account. Check current quotas,
attribution and redistribution terms before running or exporting data.

![The API connectors page: five starting points, none of which sends anything until a run is started](docs/screenshots/connectors.png)

| Source and contract | Request and limits |
| --- | --- |
| [OpenStreetMap Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL) | Nearby library nodes only. No automatic paging. Include [attribution and licence](https://www.openstreetmap.org/copyright) with redistributed results. |
| [MediaWiki search](https://www.mediawiki.org/wiki/API:Search) | English Wikipedia. Set USER_AGENT with a project contact and restart. Increasing page count follows continue.sroffset. |
| [GitHub repositories](https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user) | Public user repositories. Link header paging. Optional bearer token through Authentication. |
| [USGS earthquakes](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) | A single rolling day of GeoJSON features. No paging. |
| Generic REST | Bring an authorized HTTPS endpoint. Add parameters and authentication separately. Review paths, limits and costs against your provider agreement. |

These are editable starting points. Changing hosts or parameters can change
permissions, billing and response format. The run history tracks jobs and
results. Provider account quotas and charges are not reconciled here.

## Optional provider assessment

### Bright Data datasets

Consider a licensed snapshot when an authorized business directory or
property inventory needs more coverage than a public API offers. Request
a sample and compare field coverage, geographic scope and freshness with
the relevant government open-data portal or OpenStreetMap first. Neither
alternative guarantees equivalent coverage or rights.

Before approval, obtain the [dataset price](https://brightdata.com/pricing/datasets)
for the record count and delivery frequency. Budget for each refresh.
Automated access requires a provider account and a protected
[bearer token](https://docs.brightdata.com/api-reference/authentication).
Check the [acceptable use policy](https://brightdata.com/acceptable-use-policy)
and obtain explicit rights for the intended storage period, derivative
datasets, exports and recipients. Exclude personal contact details and
honor suppression requests. Decline datasets without a clear license.

### Google Places

An official option for interactive place lookup when open map coverage
is insufficient. A project with billing enabled and a restricted API key
would be needed. Estimate costs by requested fields, SKU and expected
volume using the [billing guide](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing).
The [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies)
restrict caching and require attribution. The place ID exception does
not grant general permission to save or export other fields. ScrapeDesk
persists rows and run history, so avoid routing Places results through
the generic editor. Any integration needs a separate review of display,
retention, attribution and export controls.

Neither option is enabled or required. Approve terms, scope and budget
before implementation. No account or subscription is created by setup.

## AI settings

Use **AI settings** to select local suggestions only, a local Ollama
installation, Gemini, OpenAI, Claude or a compatible service. Enter an
available model ID. The app never downloads a model or buys credits.
Host a local model separately before choosing Ollama. The custom endpoint
is read only from AI_BASE_URL. Use HTTPS outside loopback.

Saving replaces the dashboard profile. Its key is encrypted in the local
vault and bound to the endpoint. A blank key preserves an existing key
for the same provider. Selecting local suggestions only and saving clears
the dashboard key. Existing .env files stay unchanged. Before dashboard
settings are saved the app uses the AI_PROVIDER, AI_MODEL, AI_BASE_URL
and AI_API_KEY environment settings. Use compatible for an existing custom
endpoint. The dashboard profile takes precedence after saving.

The connection check sends a synthetic list and counts against today's
request limit. The default allowance is 25 calls per UTC day across
providers. Set zero to disable new calls. API failures count. Cached
suggestions expire after 15 minutes or restart. The server keeps at most
32 entries in memory. Identical simplified structures and descriptions
can reuse selectors, which are checked on the current page.

Enter your own input and output prices in USD per million tokens. The
estimate sums reported input and output token counts multiplied by their
respective rates and divided by a million. Missing usage or rates exclude
that reply from the estimate. Specials, additional fees and failed calls
can cause provider billing to differ. A request limit is not a spending cap.

Adapter references are the [Ollama compatibility API](https://docs.ollama.com/api/openai-compatibility),
[Gemini compatibility API](https://ai.google.dev/gemini-api/docs/openai),
[OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)
and [Claude Messages](https://platform.claude.com/docs/en/api/messages/create).
The adapters have been tested with synthetic responses and a local service.
Provider availability and billing were not tested with live accounts.

## Other settings

1. Decide whether the page or dataset permits processing by the provider.
   Keep private content, signed-in pages and sensitive identifiers local.
2. Open settings.bat privately. Keep the local .env out of Git. Leave
   unused services blank. Restart after editing.
3. For selector suggestions, AI_BASE_URL and AI_MODEL enable the existing
   compatible chat client. AI_API_KEY supplies a credential if needed.
   Verify the base address, model access, billing and retention policy
   with your chosen service before enabling it. A simplified HTML sample
   can still reveal text and links. Inspect proposed selectors in Preview.
4. For permitted geographic research only, configure PROXY_URL using the
   provider's documented connection settings and opt in on the scraper.
   The provider can observe connection metadata. Respect aggregate limits
   and stop on access denial. Leave proxies off for browser sessions.
5. Confirm configuration through GET /api/meta. Its flags indicate
   configuration only. They do not prove remote connectivity or available
   credit. Clear the settings and restart to disable the services.

Use the API editor's authentication fields for an authorized data source.
Never put a secret in a source URL, workflow, prompt or exported dataset.
The local .env is separate from the encrypted saved scraper values.
See TEST_REPORT for the latest verification scope.

## Optional managed datasets

Bright Data offers curated collections and recurring deliveries through its
[dataset marketplace](https://brightdata.com/pricing/datasets). This can
reduce maintenance when a licensed dataset already covers a source whose
layout changes frequently. Evaluate [sample coverage](https://brightdata.com/products/datasets/samples),
freshness, required fields and permitted retention before considering a
purchase. Compare the publisher's official REST endpoint and government
open data first. For example, a municipal open-data table can provide
licensed building records without maintaining a page selector.

Full datasets and refresh plans can require payment. Request a quote
for the intended volume and delivery schedule. Programmatic access uses
an [API credential](https://docs.brightdata.com/api-reference/authentication).
Check the [license agreement](https://brightdata.com/license) and specific
order for authorized users, redistribution and retention before using any
records. Exclude private contacts. No order, account provisioning, API
call or paid connector implementation was performed for this evaluation.

## FSBO dataset import
Set APIFY_TOKEN and APIFY_DATASET_ID in the private project .env and restart with start.bat.
Use Properties > FSBO Pull with a completed, authorized owner-only dataset.
Location matches consecutive address words. Only the first 500 items (16 MiB maximum)
are checked. Max results limits unique matches. Ownership is unverified.
The latest status resets on restart. Files remain in data/fsbo under separate IDs.
