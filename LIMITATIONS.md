# Scope of the development build

| Area | Current boundary |
|---|---|
| Deployment | Local, single user. No server account isolation. Scheduling needs a running app |
| Access | Permitted manual verification only. Cookie profiles cover one HTTPS origin. Cross-site sign-in and local storage tokens are unsupported |
| Recovery | Sequential HTTP listings and APIs can checkpoint pages. Browser and detail jobs replay with exact-row deduplication. Changed rows can recur |
| Selection | Visual samples omit active content. Dynamic layout changes can invalidate rules. Detail extraction follows one path up to three levels |
| Scale | Comparisons rebuild temporary SQLite indexes per page. Allow free disk space for baseline and changed records. Exports use iterators and temporary disk space. TEST_REPORT covers controlled worker and SQLite benchmarks. File import was timed only on the 40-row practice files and on generated files in tests |
| Import | Data file mode reads CSV, TSV, Excel (.xlsx), JSON, JSON Lines, XML, ZIP, .gz and PDF files, from an upload or an address. Old .xls, Word and OpenDocument files, password-protected files and scanned PDFs without Tesseract are not read. Tested on Linux against the practice portal only: not on Windows, with OCR installed, or on a live data portal |
| Integrations | AI provider settings and usage estimates have mock coverage. Live provider compatibility, proxy accounting and several external connectors still need verification |
| Release | Development build. No final acceptance, production security certification or release tag |

See [progress](PROGRESS.md) for open work and [test evidence](TEST_REPORT.md)
for the exact scope of verification. Synthetic fixtures cannot establish
compatibility with every site, identity provider or paid service.
