# Scope of the development build

| Area | Current boundary |
|---|---|
| Deployment | Local, single user. No server account isolation. Scheduling needs a running app |
| Access | Permitted manual verification only. Cookie profiles cover one HTTPS origin. Cross-site sign-in and local storage tokens are unsupported |
| Recovery | Sequential HTTP listings and APIs can checkpoint pages. Browser and detail jobs replay with exact-row deduplication. Changed rows can recur |
| Selection | Visual samples omit active content. Dynamic layout changes can invalidate rules. Detail extraction follows one path up to three levels |
| Scale | Comparisons rebuild temporary SQLite indexes per page. Allow free disk space for baseline and changed records. Exports use iterators and temporary disk space. TEST_REPORT covers controlled worker and SQLite benchmarks. File import performance remains unverified |
| Import | The reported Claude file importer and Data file interface remain unverified and absent in this checkout. Recovery is pending |
| Integrations | AI provider settings and usage estimates have mock coverage. Live provider compatibility, proxy accounting and several external connectors still need verification |
| Release | Development build. No final acceptance, production security certification or release tag |

See [progress](PROGRESS.md) for open work and [test evidence](TEST_REPORT.md)
for the exact scope of verification. Synthetic fixtures cannot establish
compatibility with every site, identity provider or paid service.
