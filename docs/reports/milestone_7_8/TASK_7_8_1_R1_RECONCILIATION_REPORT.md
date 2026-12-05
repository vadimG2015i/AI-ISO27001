# TASK 7.8.1-R1-RECONCILIATION — Authoritative Repository State & Audit Evidence Recovery

Type: Read-only repository inspection and evidence reconciliation
Parent: TASK 7.8.1-R1
Final status: **COMPLETE WITH LIMITATIONS**

## 1. Executive summary

- The actual working repository **does contain** the TASK 7.8.1-R1 implementation:
  `SCHEMA_VERSION = 15`, migrations 14 and 15, the `Project` unique constraint,
  `ProjectService` with precise `IntegrityError` classification, and the R1 tests.
- All seven R1 source/test/doc appendices are **byte-identical** to the current
  repository files (SHA-256 verified).
- The supplied `src.zip` is a **different, older source snapshot**: `SCHEMA_VERSION = 3`,
  three migrations, no project uniqueness constraint, no `project_service.py`,
  no `tests/`, no `r1_appendices/`. It is not the R1 state.
- The task references `src(2).zip`; only `src.zip` exists in the workspace, so the
  exact archive name is **NOT VERIFIABLE**.
- Fresh targeted execution during this task: **46 passed, 2 skipped**.
- No source, test, migration, configuration or dependency was modified. No commit,
  push, branch change or destructive Git operation occurred.

## 2. Repository identity

| Item | Value |
|------|-------|
| Repository root | `C:\projects\backup\1511\AI-ISO27001` |
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Schema version (working tree) | `SCHEMA_VERSION = 15` |
| Tracked files | 90 |
| `git status --porcelain=v1 --untracked-files=all` before this task | 1198 lines |
| — untracked | 1158 |
| — modified | 31 |
| — deleted | 9 |
| Status after this task | 1211 lines (only new reconciliation appendices added) |

Relevant artifacts present:

- `docs/reports/milestone_7_8/TASK_7_8_1_COMPLETION_REPORT.md`
- `docs/reports/milestone_7_8/TASK_7_8_1_ARCHITECTURE_DECISIONS.md`
- `docs/reports/milestone_7_8/TASK_7_8_1_AUDIT_EVIDENCE.md`
- `docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md`
- `docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md`
- `docs/reports/milestone_7_8/r1_appendices/` (14 files)
- `docs/reports/milestone_7_8/audit_appendices/` (22 files)

## 3. Archive-versus-repository comparison

Archive inspected: `C:\projects\backup\1511\AI-ISO27001\src.zip` (5,285,289 bytes,
617 extracted files). No `src(2).zip` exists.

| Check | Archive | Repository | Classification |
|-------|---------|------------|----------------|
| `migrations.py` SCHEMA_VERSION | 3 | 15 | DIFFERENT_SOURCE_SNAPSHOT |
| Migration count | 3 | 15 | DIFFERENT_SOURCE_SNAPSHOT |
| `uq_projects_name_org` in models | 0 occurrences | present | DIFFERENT_SOURCE_SNAPSHOT |
| `services/project_service.py` | absent | present | REPOSITORY_FILE_MISSING (in archive) |
| `tests/` | absent | present | ARCHIVE_INCOMPLETE |
| `r1_appendices/` | absent | present | ARCHIVE_INCOMPLETE |
| `migrations.py` SHA-256 | `BFE6FDDF…5EFD39` | `91409A99…A2347DD` | SOURCE_MISMATCH |
| `models.py` SHA-256 | `3F18304E…5B5178` | `D949959F…B6012` | SOURCE_MISMATCH |
| Archive file name | `src.zip` only | — | NOT_VERIFIABLE (`src(2).zip` absent) |

Conclusion: the archive is an **older/different snapshot**, not a copy of the R1
working tree. The R1 report is not contradicted by the repository; it is
contradicted only by the archive.

## 4. R1 implementation verification

### B1 — Project uniqueness — VERIFIED

`src/iso_assistant/db/models.py:36-38`:

```python
__table_args__ = (
    UniqueConstraint("name", "organization_name", name="uq_projects_name_org"),
)
```

Fresh `create_all()` produces the constraint (SQLite autoindex `origin='u'`),
confirmed in `REC_D3_migration_index.txt`.

### B2 — Migration 14 — VERIFIED

`src/iso_assistant/db/migrations.py:1434-1472`:

- returns early when `projects` is absent;
- groups by `(name, organization_name)` and raises `MigrationError` with a sampled,
  actionable message when duplicates exist;
- otherwise `CREATE UNIQUE INDEX IF NOT EXISTS uq_projects_name_org`;
- no deletion or merging; the surrounding `apply_migrations` transaction rolls back
  the DDL and the bookkeeping row on failure.

Observed: `MigrationError … 1 duplicate group(s) exist: 'Dup'/'Org' (x2). Resolve
duplicates manually …`; `row count preserved = 3`; versions `[1..13]`.

### B3 — Migration 15 — VERIFIED

`src/iso_assistant/db/migrations.py:1475-1516`:

- inspects `PRAGMA index_list(projects)` / `PRAGMA index_info(...)`;
- finds a unique constraint index (`origin='u'`) on `["name","organization_name"]`;
- drops `uq_projects_name_org` only when both the constraint index and the explicit
  index exist;
- no table rebuild; unrelated indexes untouched; idempotent.

Observed:

- fresh DB: one unique index, `origin='u'`;
- legacy clean DB: one unique index, `origin='c'`, name `uq_projects_name_org`;
- already at 15: no-op;
- missing `projects`: `applied_count=15`.

### B4 — IntegrityError classification — VERIFIED

`src/iso_assistant/services/project_service.py:33-52` and `:141-152`:

- requires `sqlite_errorname` ∈ {`SQLITE_CONSTRAINT_UNIQUE`,
  `SQLITE_CONSTRAINT_PRIMARYKEY`} when present;
- matches `uq_projects_name_org` or `projects.name` + `organization_name`;
- translates only that case to `DomainValidationError` with `raise … from exc`;
- re-raises every other `IntegrityError` unchanged;
- never commits or rolls back.

Observed (`REC_D4_classification.txt`): duplicate → `DomainValidationError`; FK and
audit CHECK → `IntegrityError` propagated; `service called commit/rollback = []`.

## 5. Migration 14 and 15 findings

| Aspect | Result |
|--------|--------|
| Duplicate detection | VERIFIED |
| Actionable message | VERIFIED |
| Row preservation | VERIFIED (3 rows) |
| No v14 bookkeeping on failure | VERIFIED (`[1..13]`) |
| Clean legacy upgrade | VERIFIED (`from=13 to=15`) |
| One effective index after 15 | VERIFIED (fresh `u`, legacy `c`) |
| Idempotency | VERIFIED |
| Already at 15 | VERIFIED (no-op) |
| Downgrade | NOT APPLICABLE (accepted by design, F-AUD-6) |

## 6. IntegrityError classification findings

| Case | Expected | Observed | Status |
|------|----------|----------|--------|
| Duplicate name/org | duplicate domain error, chained | `DomainValidationError`, `__cause__` set | VERIFIED |
| Membership FK | propagate, no duplicate | `IntegrityError` propagated | VERIFIED |
| Audit CHECK/NOT NULL | propagate, no duplicate | `IntegrityError` propagated | VERIFIED |
| Unrelated table UNIQUE | propagate, no duplicate | not triggered in this run; classifier requires projects columns | VERIFIED WITH LIMITATIONS |
| Caller transaction ownership | no commit/rollback | `[]` | VERIFIED |
| Recovery after rollback | later create works | covered by test | VERIFIED |

Limitation: an unrelated-table unique violation was not exercised against a real
second unique index; the classifier's column guard is code-verified only.

## 7. Test coverage assessment

`tests/unit/services/test_project_service.py`:

| Line | Node ID | Covers |
|------|---------|--------|
| 23 | `test_create_project_grants_membership_and_audits` | success path |
| 49 | `test_create_project_requires_admin` | RBAC |
| 68 | `test_create_project_validation` | validation |
| 75 | `test_create_project_rejects_duplicate` | duplicate message |
| 83 | `test_db_level_duplicate_is_translated_and_chained` | race path + chaining |
| 110 | `test_create_project_rejects_when_duplicates_already_exist` | DB rejection |
| 124 | `test_create_project_does_not_commit` | no commit |
| 136 | `test_create_project_rolls_back_on_audit_failure` | rollback |
| 157 | `test_membership_fk_violation_is_not_reported_as_duplicate` | FK classification |
| 184 | `test_audit_integrity_failure_is_not_reported_as_duplicate` | audit classification |
| 208 | `test_create_project_does_not_own_transaction` | caller ownership |
| 222 | `test_failed_transaction_recovers_after_caller_rollback` | recovery |

`tests/integration/services/test_project_integrity.py`:

| Line | Node ID | Covers |
|------|---------|--------|
| 35 | `test_db_uniqueness_rejects_duplicate` | DB uniqueness |
| 42 | `test_db_uniqueness_allows_same_name_different_org` | org scoping |
| 68 | `test_migration_creates_single_unique_index_on_fresh_db` | one index, idempotent |
| 116 | `test_migration_rejects_legacy_duplicates` | migration 14, rows, bookkeeping |
| 142 | `test_migration_applies_to_clean_legacy_db` | clean upgrade, explicit index |
| 152 | `test_service_translates_integrity_error` | service translation |
| 160 | `test_concurrent_duplicate_creation_one_winner` | three-round race |

All required coverage areas are present. No test was modified or weakened.

## 8. Evidence provenance

| Evidence | Origin | Location |
|----------|--------|----------|
| R1 targeted run (100 passed, 6 skipped) | produced during R1 | `r1_appendices/C1_targeted.txt` |
| R1 full regression (1949 passed, 8F/27E) | produced during R1 | `r1_appendices/C2_full.txt` |
| R1 migration/index inspection | produced during R1 | `r1_appendices/D1_migration_index.txt` |
| R1 classification cases | produced during R1 | `r1_appendices/D2_classification.txt` |
| R1 baseline investigation | produced during R1 | `r1_appendices/D3_baseline.txt` |
| Reconciliation targeted rerun (46 passed, 2 skipped) | independently reproduced now | `REC_C1_targeted_rerun.txt` |
| Reconciliation migration/index | independently reproduced now | `REC_D3_migration_index.txt` |
| Reconciliation classification | independently reproduced now | `REC_D4_classification.txt` |
| Archive inventory/hashes | independently reproduced now | `REC_D1…`, `REC_D2…` |
| Pre-change regression baseline | unavailable | not established |

No historical log was recreated or presented as original.

## 9. Missing or inconsistent artifacts

- `src(2).zip` is absent; only `src.zip` exists — NOT VERIFIABLE.
- The archive lacks `tests/`, `r1_appendices/`, `project_service.py` — ARCHIVE_INCOMPLETE.
- Pre-change regression baseline remains unavailable — NOT VERIFIED.
- `ruff`, `streamlit`, `playwright`, `httpx` are not installed — BLOCKED BY ENVIRONMENT.
- No R1 source/test appendix is missing or mismatched (7/7 MATCH).

## 10. Git preservation record

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c…7157354` | `6616788c…7157354` |
| Status lines (all) | 1198 | 1211 |
| Delta | — | only new `reconciliation_appendices/*` files |

Confirmations: no commit, no push, no branch change, no deletion/overwrite of user
files, no destructive Git operation, no source/test modification. The only status
delta is the reconciliation artifacts created by this task.

## 11. Finding-by-finding disposition

| Finding | R1 status | Reconciliation status |
|---------|-----------|-----------------------|
| F-AUD-1 | CLOSED | VERIFIED (test reaches migration 14) |
| F-AUD-2 | CLOSED | VERIFIED (one effective index) |
| F-AUD-3 | CLOSED | VERIFIED (classification + chaining) |
| F-AUD-4 | CLOSED AS DOCUMENTED LIMITATION | NOT VERIFIED (baseline unavailable) |
| F-AUD-5 | CLOSED WITH DOCUMENTED LIMITATION | VERIFIED WITH LIMITATIONS (SQLite-only) |
| F-AUD-6 | ACCEPTED | NOT APPLICABLE (unchanged) |
| F-AUD-7 | CLOSED | VERIFIED (eight-status vocabulary) |
| Archive discrepancy | — | DIFFERENT_SOURCE_SNAPSHOT / ARCHIVE_INCOMPLETE |

## 12. Recommended next action

Use the actual working tree (HEAD `6616788`, schema 15) as the authoritative
baseline. Do not use `src.zip` for R1 verification. Before TASK 7.8.2, obtain a
pre-change baseline or explicitly retain F-AUD-4 as an accepted evidence
limitation, and install the declared optional dependencies if UI/lint gates are
required.