# TASK 7.8.1-R1 — Verification Appendix

Raw logs: `r1_appendices/D2_classification.txt`, `D3_baseline.txt`,
`B1_git_status.txt`, `B2_git_diffstat.txt`.

## IntegrityError classification (F-AUD-3)

```
CASE 1: duplicate (name, organization)
DomainValidationError: A project with this name and organization already exists.
CASE 2: FOREIGN KEY violation during membership insert
IntegrityError: (builtins.Exception) fk
projects rows after rollback = 0
CASE 3: CHECK/NOT NULL violation during audit insert
IntegrityError: (builtins.Exception) check
projects rows after rollback = 0
CASE 4: caller ownership - service must not commit/rollback
service called commit/rollback = []
```

Only the projects unique violation becomes a duplicate-project
`DomainValidationError`; FK and audit integrity errors propagate unchanged and
the caller rollback restores a consistent database.

## Baseline (F-AUD-4)

```
git log --oneline:
6616788 chore: exclude task reports from project checkpoint
...
git status of TASK 7.8.1 files:
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/services/project_service.py
?? tests/integration/services/test_project_integrity.py

httpx installed: False
streamlit installed: False
ruff installed: False
```

No pre-change commit exists; pre-existing status is **UNVERIFIED**. Cause of the
8 failures / 27 errors is missing optional dependencies.

## Git preservation

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Status lines | 230 | 230 |
| Diffstat | 40 files, +7324/−3803 | 40 files, +7324/−3803 |

No commit, push, reset, clean, checkout or stash.

## Concurrency (F-AUD-5)

Three rounds, each with a fresh file-backed SQLite database, two independent
sessions synchronised by `threading.Barrier(2)`. Each round asserts exactly one
`created`, exactly one `rejected`, no `error`, and a final row count of one.

Documented limits: SQLite only; WAL + `busy_timeout=5000` from the connection
layer; `check_same_thread=False`, `timeout=10` in the test. No PostgreSQL/MySQL,
multi-process or production-load claim.

## Taxonomy (F-AUD-7)

`MILESTONE_7_8_VERIFICATION_STRATEGY.md` §1 now lists the approved eight-status
vocabulary and records the correction of the "seven-class" label. Historical
audit records are unchanged.