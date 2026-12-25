# Local data model

The schema in `app/db.py` stores each source definition separately from
its executions. A saved scraper can change while an older job is running.
The worker reads the run's configuration snapshot. Resuming a verification
pause can attach a session ID to that snapshot without editing the scraper.

```mermaid
erDiagram
    scrapers ||--o{ runs : launches
    scrapers ||--o{ secrets : owns
    runs ||--o{ items : collects
    scrapers {
        INTEGER id PK
        TEXT config
        TEXT created_at
        TEXT updated_at
        TEXT next_run_at
    }
    runs {
        INTEGER id PK
        INTEGER scraper_id FK
        TEXT config
        TEXT source
        TEXT status
        TEXT created_at
        TEXT started_at
        TEXT finished_at
        INTEGER pages
        INTEGER items
        TEXT message
    }
    items {
        INTEGER id PK
        INTEGER run_id FK
        TEXT data
        TEXT hash
    }
    secrets {
        INTEGER scraper_id PK,FK
        TEXT slot PK
        BLOB ciphertext
        TEXT created_at
    }
    files {
        TEXT id PK
        TEXT name
        INTEGER size
        TEXT sha256
        TEXT created_at
    }
    meta {
        TEXT key PK
        TEXT value
    }
```

`files` lists uploaded data files. The file itself is `data/uploads/<id>`,
with a random id that is also the primary key. A scraper refers to it by
`file_id` inside its config, with no foreign key, so deleting a scraper
never deletes an upload. The table was added without touching another
table and without a migration step.

The Browser view of a run is not in the database either. It is one small JPEG per Browser-mode run, `data/screens/run_<run id>.jpg`;
each new picture replaces the last, a run that uses a saved sign-in session is never photographed, and the file is removed when
the scraper is deleted. A restored database snapshot does not bring the pictures back (nothing depends on them), and the
pictures are not part of any export or diagnostic report.

## Constraints and retention

- Times use UTC ISO strings. A null next run means no pending schedule.
  A null finish time can also indicate a paused or interrupted job.
- The index on runs by scraper and ID supports history lookups. Each item
  stores a JSON object. The unique pair of run ID and row hash prevents
  identical records from accumulating during replay. An edited record can
  still produce a second row with the same business identifier.
- The secrets table stores encrypted API values by scraper and slot.
  Configurations refer to saved values through markers. The database also
  stores ordinary readable fields, including collected data. Protect it
  and all backups as sensitive files.
- The meta table has no foreign keys. It stores vault and migration state,
  encrypted browser profiles keyed by profile ID, encrypted checkpoints
  and a verification retry marker keyed by run ID. Sanitized failure
  entries use a run ID and digest to deduplicate URLs and reasons. They
  remain with results until scraper deletion. The ai-settings entry includes
  an encrypted, endpoint-bound provider credential when configured.
  Daily ai-usage entries contain aggregate counts and estimated costs only.
  Profiles can be reused
  across compatible jobs and have a separate deletion control.
- Deleting a scraper cascades to runs, items and secret slots. The application
  removes the corresponding checkpoint and verification entries explicitly.
  Terminal run transitions discard those entries but keep results.

## Consistency and recovery

Initialization selects SQLite WAL mode. Connections enable foreign keys
and use a 30-second busy timeout. For eligible runs the worker encrypts the
next request and commits the token, rows and counters in one transaction.
The writer checks that the run is still running under a write lock.
A failed insert rolls back the entire page. Browser interaction state
cannot be reconstructed from a URL, so browser jobs replay.

Before a migration, close the application and workers. Use SQLite's backup
API to create a separate private snapshot, check the snapshot and retain
the original credential store. Copying a live main file alone risks missing
committed WAL pages. Test restoration in an isolated directory before
changing the original. Never add a snapshot or key to Git.

For a read-only check on an existing database from the project root, run

```powershell
.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('file:data/scrapedesk.db?mode=ro',uri=True); print(c.execute('PRAGMA integrity_check').fetchone()==('ok',), c.execute('PRAGMA foreign_key_check').fetchone() is None); c.close()"
```

Both results should be true. A successful check describes this snapshot.
It cannot rule out errors during concurrent writes. Preserve a failing
snapshot and investigate in a separate copy before attempting repair.

## Cleaning recipes

Cleaning rules use the existing meta key `clean-recipe:{scraper_id}`.
The encrypted payload includes its owner ID, recipe and file format.
Deleting a scraper removes this key within the same transaction.
