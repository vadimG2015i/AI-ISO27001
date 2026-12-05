# TASK 7.8.1-R1-RECONCILIATION — Verification Appendix

Raw artifacts in `reconciliation_appendices/`:

- `REC_B1_git_status_before.txt`, `REC_B2_git_status_after.txt`, `REC_B3_git_status_final.txt`
- `REC_C1_targeted_rerun.txt`
- `REC_D1_archive_inventory.txt`, `REC_D2_archive_hashes.txt`
- `REC_D3_migration_index.txt`, `REC_D4_classification.txt`

## Classification (independently reproduced)

```
CASE 1: duplicate (name, organization)
DomainValidationError: A project with this name and organization already exists.
CASE 2: FOREIGN KEY violation during membership insert
IntegrityError: (builtins.Exception) fk
CASE 3: CHECK/NOT NULL violation during audit insert
IntegrityError: (builtins.Exception) check
CASE 4: caller ownership - service must not commit/rollback
service called commit/rollback = []
```

## Archive comparison

| Check | Archive | Repository | Classification |
|-------|---------|------------|----------------|
| SCHEMA_VERSION | 3 | 15 | DIFFERENT_SOURCE_SNAPSHOT |
| Migrations | 3 | 15 | DIFFERENT_SOURCE_SNAPSHOT |
| `uq_projects_name_org` | absent | present | DIFFERENT_SOURCE_SNAPSHOT |
| `project_service.py` | absent | present | REPOSITORY_FILE_MISSING (archive) |
| `tests/`, `r1_appendices/` | absent | present | ARCHIVE_INCOMPLETE |
| `migrations.py` hash | `BFE6FDDF…` | `91409A99…` | SOURCE_MISMATCH |
| `models.py` hash | `3F18304E…` | `D949959F…` | SOURCE_MISMATCH |
| `src(2).zip` | absent | — | NOT_VERIFIABLE |

## Git preservation

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c…` | `6616788c…` |
| Status lines | 1198 | 1211 |
| Delta | — | only new reconciliation appendices |

No commit, push, branch change, deletion, overwrite, reset, clean, checkout or
stash. No source/test modification.

## Baseline

Pre-change regression baseline: **NOT VERIFIED** (no pre-change commit; 7.8.1 files
are untracked). Missing optional dependencies (`httpx`, `streamlit`, `playwright`,
`ruff`) are BLOCKED BY ENVIRONMENT.