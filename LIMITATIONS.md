# Scope of the development build

| Area | Current boundary |
|---|---|
| Deployment | Local, single user. No server account isolation. Scheduling needs a running app |
| Access | Permitted manual verification only. Cookie profiles cover one HTTPS origin. Cross-site sign-in and local storage tokens are unsupported |
| Recovery | Sequential HTTP listings and APIs can checkpoint pages. Browser and detail jobs replay with exact-row deduplication. Changed rows can recur |
| Selection | Visual samples omit active content. Dynamic layout changes can invalidate rules. Detail extraction follows one path up to three levels |
| Scale | Comparisons rebuild temporary SQLite indexes per page. Allow free disk space for baseline and changed records. Exports use iterators and temporary disk space. TEST_REPORT covers controlled worker and SQLite benchmarks. File import was timed only on the 40-row practice files and on generated files in tests |
| Import | Data file mode reads CSV, TSV, Excel (.xlsx), JSON, JSON Lines, XML, ZIP, .gz and PDF files, from an upload or an address. Old .xls, Word and OpenDocument files, password-protected files and scanned PDFs without Tesseract are not read. Windows verified uploads and public CSV, ZIP and PDF sources. OCR requires Tesseract. |
| Integrations | AI provider settings and usage estimates have mock coverage. Live provider compatibility, proxy accounting and several external connectors still need verification |
| Release | Development build. No final acceptance, production security certification or release tag |

## Not built, on purpose or not yet

- No login for the dashboard. It listens on this computer only and refuses to
  start on any other address unless `SCRAPEDESK_ALLOW_REMOTE=1` is set (see
  [security](SECURITY.md)). More than one person cannot share it.
- No CAPTCHA solving, fingerprint spoofing, rotation of proxies to avoid a
  block, or paywall bypass. A block, a robots rule or a rate limit ends the
  run with an explanation. A test keeps such code out of the application.
- Proxies must be HTTP or HTTPS. SOCKS proxies are not supported.
- No container image. The Dockerfile was left out because it could not be
  built or run where this work was done, and an untested one would be a guess.
- Only these services have a connector draft: OpenStreetMap Overpass,
  Wikipedia search, GitHub public repositories, USGS earthquakes and a generic
  REST template. Google Places, Yelp, Meta and licensed business or property
  data providers are not connected. They need an account or an agreement that
  has not been made. See [service setup](SERVICE_SETUP.md).
- Scheduled runs happen only while the application is open. A data file is
  read when a run starts, never watched.
- Old .xls, Word and OpenDocument files and password-protected files are not
  read. Excel macros and formulas are never run.

## Where the helpers can be wrong

- Web components: open shadow roots are read, closed ones and frames are not, and nothing is done to open them.
  Content a component never shows is not read. A list that mounts only the rows in view gives only those rows.
  A page with more than 250,000 elements, or components nested more than 250 levels deep, is refused with a
  message. Waits and clicks use the browser's selector rules, columns use the rendered copy; they agree for
  descendant selectors and can differ for `>` across a slot. A Next-button selector that Find data builds from the
  copy may not match when the button is slotted content that needs ancestors in its selector; enter it by hand.
  Smart Mode chooses Browser mode for any page without a repeating list that holds an empty component and a
  script, even when the component only draws an icon.
- Auto-detect and the AI field suggestions are first guesses. A page that is
  only a menu or an index of links is called that, and it is not turned into
  records. Check the preview before saving.
- The visual picker finds the same field in each card by its position inside
  the card. Cards of different shapes can give a shifted or empty column.
- The page-number step changes only the web address of a listing that counts
  pages by number or by offset. Other kinds of paging are not affected by it.
- CSV exports put an apostrophe in front of text that starts with `=`, `+`, `-`
  or `@` (or with a tab or a line break), unless the whole value is a plain
  number, so a spreadsheet never runs it. Some programs show that apostrophe.
- The customer-system export uses the column names of a HubSpot import as
  HubSpot documents them. No file was imported into HubSpot, and there is no
  Salesforce layout.
- A browser picture of a run is a small JPEG kept on this computer, taken at
  most every two seconds. It can show private information that is visible on
  the page. No picture is taken for a run that uses a saved sign-in session.

## Checked less than the rest

- See [Windows package evaluation](TEST_REPORT.md) for the recovered build.
- The start script for Linux was run once in a clean folder on Ubuntu 24.04
  with Python 3.14.6 and the browser that was already installed there. The
  download of Chromium, other Linux systems and macOS were not tried.
- Real sign-in sites, DataImpulse, an AI service of your own, a customer
  system were never used in an automated test. Controlled
  local servers stand in for them.
- OCR of scanned PDFs and pictures was tested with a stand-in, never with a
  real Tesseract installation.
- Live runs on public sites are listed in the test report with their date and
  commit. GitHub passed. Overpass was skipped under its robots rules.
- Accessibility was checked by test (every control on every page has a name
  and no page scrolls sideways in a phone-sized window) but not with a screen
  reader, and the colour contrast was not measured.
- Codex reviewed the recovered package. This does not establish a separate
  human security certification. See [the review guide](REVIEW_GUIDE.md).

See [progress](PROGRESS.md) for open work and [test evidence](TEST_REPORT.md)
for the exact scope of verification. Synthetic fixtures cannot establish
compatibility with every site, identity provider or paid service.
