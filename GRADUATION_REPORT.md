# ScrapeDesk 2.0 — local extraction and reproducible data preparation

## Research problem and objective

Collecting a recurring table by hand loses the connection between each
value and its source. A page redesign can silently change what a selector
captures. Dynamic results require more work than a simple HTTP fetch, and
an interrupted job can leave an incomplete dataset that looks finished.

ScrapeDesk investigates whether one desktop application can help a beginner
choose an extraction engine, inspect a sample, keep the original records
and compare separate runs. Its scope is authorized collection on one
computer. Service accounts, permission and source licenses remain the
operator's responsibility.

## Requirements and observable evidence

| Requirement | Evidence an examiner can request |
|---|---|
| Choose a suitable engine and fields | Start the practice shop in Smart Mode. Compare the proposed fields with the first page |
| Handle structured and dynamic sources | Compare API cursor tests with the browser Next and Load More fixtures |
| Follow details and retain listing data | Inspect the directory preview and a missing-detail fixture |
| Preserve an interrupted job | Pause and resume. Verify the run ID and row count with test_recovery |
| Support repeat analysis | Schedule once, compare completed snapshots and filter by price |
| Prepare data without losing provenance | Clean, map, suppress and export. Open the original run again |
| Respect access boundaries | Demonstrate controlled denials, rate limits and cross-origin credential checks |
| Import data files you are allowed to use | Open Data imports, upload a practice CSV, Excel, JSON or ZIP file and compare the rows with the file. Hostile archives and XML are refused (test_files_safezip, test_files_xml). Tested on Linux; a Windows run is still to do |

Non-functional goals include bounded network consumption, recoverability,
local confidentiality, responsive interaction and operation without paid
credentials. The relevant evidence includes response-limit tests, rollback
tests, secret-flow tests, Chromium checks and local-only suggestions. The
suite cannot establish the policies or availability of a third-party site.

## Use cases

```mermaid
flowchart LR
    Researcher((Researcher))
    Reviewer((Reviewer))
    subgraph ScrapeDesk
      Configure([Choose source and preview fields])
      SignIn([Complete permitted manual login])
      Collect([Run or schedule collection])
      Resume([Recover interrupted job])
      Compare([Compare snapshots])
      Clean([Prepare and export a copy])
      Verify([Inspect provenance and run status])
    end
    Researcher --> Configure
    Researcher --> SignIn
    Researcher --> Collect
    Researcher --> Resume
    Researcher --> Clean
    Reviewer --> Verify
    Reviewer --> Compare
```

These are roles in a demonstration. The application does not enforce
separate reviewer accounts. A reviewer should use a sanitized test copy.

## Activity diagram

```mermaid
flowchart TD
    Start([Choose authorized source]) --> Permit{Permitted?}
    Permit -->|No| End([Stop])
    Permit -->|Yes| Inspect[Inspect source and candidate engine]
    Inspect --> Preview[Preview rows]
    Preview --> Good{Fields correct?}
    Good -->|No| Adjust[Edit selectors or paths]
    Adjust --> Preview
    Good -->|Yes| Job[Queue run]
    Job --> Result{Run outcome}
    Result -->|Completed| Review[Check count and provenance]
    Result -->|Paused or interrupted| Confirm{Explicit resume?}
    Confirm -->|Yes| Job
    Confirm -->|No| End
    Result -->|Blocked| End
    Result -->|Partial or failed| Diagnose[Inspect saved rows and log]
    Diagnose --> End
    Review --> Prepare[Clean a copy and compare]
    Prepare --> Export([Export selected data])
```

## Data flow and trust boundaries

```mermaid
flowchart LR
    User[Local operator] -->|Source and rules| UI[Dashboard]
    UI -->|Validated requests| API[Local API]
    API -->|Configuration snapshot| DB[(SQLite)]
    API -->|Queue claim| Worker[Worker process]
    Vault[(Credential store)] -->|Unlock secret slots| API
    API -->|Worker input| Worker
    Worker -->|Guarded requests| Site[Authorized source]
    Site -->|Untrusted markup or JSON| Worker
    Worker -->|Rows and job state| DB
    DB -->|Original results| Transform[Temporary workspace]
    Transform -->|Selected fields| Output[User download]
    API -.->|Optional structural sample| Model[Configured model service]
    Model -.->|Validated selector candidates| API
```

The [component and sequence diagrams](ARCHITECTURE.md) show process
ownership and recovery. The [entity relationship diagram](DATABASE_SCHEMA.md)
explains snapshots, uniqueness and cascade deletion. A configuration change
cannot silently rewrite prior records. For example, comparing by a product
link preserves identity when a product title changes.

## Technology choices

Python provides access to Scrapy, Playwright and SQLite in one runtime.
Scrapy handles request scheduling, parsing and middleware. Chromium can
execute the same JavaScript a visitor needs to reveal listings. Its process
cost makes it unsuitable as the default for every page. A separate worker
isolates the crawler lifecycle and allows cancellation. SQLite transactions
bind records to checkpoints without an external database service. Its
single-writer behavior is a limit when concurrency grows. FastAPI and
Pydantic validate inputs before dispatch. Plain JavaScript keeps the
Windows setup independent of a frontend build chain.

## Testing, evaluation and ethics

Unit tests separate parsing, rules and comparison from network behavior.
Integration tests use local fixtures with synthetic credentials, temporary
databases and controlled failures. Browser tests check gestures and actual
downloads. A real provider test requires separate authority and reporting.
See [test results](TEST_REPORT.md) for measured performance and the revision
under test. A writer benchmark measures serialization only. It cannot
predict how quickly a remote page responds.

The [security review](SECURITY.md) describes untrusted input, local access,
credential storage and responsible collection. The operator must consider
purpose, licensing, permission, minimal collection, retention and disclosure
before any export. A populated business field does not establish consent.
Automated selectors and quality scores require human review.

## Remaining evaluation

The Windows evaluation now includes clean installation, data imports,
crash recovery, browser workflows and public datasets. The [live results](LIVE_RESULTS.md)
include government data and classifications from NYC Open Data with identifying fields
excluded. The [test report](TEST_REPORT.md) separates Windows results from earlier
Linux observations. Remaining evaluation includes screen-reader testing, macOS,
and authorized external accounts. See
[limitations](LIMITATIONS.md) and the [independent review guide](REVIEW_GUIDE.md)
for the open checks, [test results](TEST_REPORT.md) for each figure and the
[final report](FINAL_REPORT.md) for everything that is still open. This
report describes a development revision.
