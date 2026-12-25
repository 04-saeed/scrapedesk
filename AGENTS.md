# ScrapeDesk development

Read CODEX_CONTINUATION.md and DEVELOPMENT_PLAN.md, then PROGRESS.md,
FINAL_REPORT.md (what is still open), CHANGELOG.md, README.md, ARCHITECTURE.md
and any CONTINUATION_PLAN.md.
Check git status, history, code and tests on feature/scrapedesk-v2.
Preserve untracked work, local data and secrets. Back up before migrations.
Keep tests isolated from data/ and real credential stores.

Continue independent milestones without routine approval. After each task
update PROGRESS.md with phase, milestone, changes, files, tests, issues,
blockers and next step. Run targeted tests during development and full
pytest at meaningful boundaries. Fix regressions, update CHANGELOG.md
and commit only intended files locally. Never push or publish.
