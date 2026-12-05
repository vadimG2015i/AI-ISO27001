# TASK 7.8.1-R1 — Completion Report

Task: 7.8.1-R1 Database Integrity Hardening & Audit Remediation
Parent: TASK 7.8.1
Audit reference: `TASK_7_8_1_AUDIT_EVIDENCE.md`
Architecture decisions: `TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md`
Final status: **COMPLETE WITH LIMITATIONS**

## 1. Finding closure table

| Finding | Original status | Action | Evidence | Final status |
|---------|-----------------|--------|----------|--------------|
| F-AUD-1 | OPEN | Rebuilt legacy fixture via migrations 1–13 + temporary-table rebuild; test now reaches migration 14 | `R1_TEST_APPENDIX` C1; `tests/integration/services/test_project_integrity.py::test_migration_rejects_legacy_duplicates` | CLOSED |
| F-AUD-2 | OPEN | Added migration 15 `project_index_dedup`; single effective unique index on both paths | `R1_MIGRATION_APPENDIX` D1; `test_migration_creates_single_unique_index_on_fresh_db`, `test_migration_applies_to_clean_legacy_db` | CLOSED |
| F-AUD-3 | OPEN | Added `_is_project_duplicate_integrity_error`; only projects unique violation translated; others re-raised | `R1_VERIFICATION_APPENDIX` D2; `tests/unit/services/test_project_service.py` cases A–D | CLOSED |
| F-AUD-4 | OPEN | No pre-change commit exists (7.8.1 files untracked); retained UNVERIFIED with dependency evidence | `R1_VERIFICATION_APPENDIX` D3; §5 below | CLOSED AS DOCUMENTED LIMITATION |
| F-AUD-5 | LIMITATION | Three barrier rounds, no `"error"` outcome, documented SQLite/WAL/busy-timeout boundaries | `R1_TEST_APPENDIX` C1; test docstring | CLOSED WITH DOCUMENTED LIMITATION |
| F-AUD-6 | ACCEPTED | No change | `migrations.py::apply_migrations` downgrade guard | ACCEPTED (unchanged) |
| F-AUD-7 | OPEN | Corrected "seven-class" label to the approved eight-status vocabulary; definitions preserved | `MILESTONE_7_8_VERIFICATION_STRATEGY.md` §1 | CLOSED |

No finding is marked closed without supporting evidence. Implementation defects
(F-AUD-1, F-AUD-2, F-AUD-3) are distinguished from accepted limitations
(F-AUD-4, F-AUD-5, F-AUD-6).

## 2. Source changes

| File | Change |
|------|--------|
| `src/iso_assistant/services/project_service.py` | Added `_is_project_duplicate_integrity_error`; `except IntegrityError` now translates only the projects unique violation and re-raises all other integrity errors with chaining. |
| `src/iso_assistant/db/migrations.py` | `SCHEMA_VERSION` 14 → 15; added `_remove_redundant_project_index`; registered `Migration(version=15, name="project_index_dedup")`. Migration 14 left unchanged. |

No model, configuration or dependency change.

## 3. Test changes

| File | Change |
|------|--------|
| `tests/unit/services/test_project_service.py` | Duplicate test asserts message; new race-path chaining test; membership FK, audit integrity, transaction-ownership and post-rollback recovery tests. |
| `tests/integration/services/test_project_integrity.py` | Realistic legacy fixture (1–13 + rebuild); migration-14 assertions; clean-legacy upgrade test; single-index assertions via PRAGMA; three-round concurrency test. |

## 4. Verification output

Targeted (`R1_TEST_APPENDIX` C1):

```
python -m pytest tests/unit/services/test_project_service.py \
  tests/integration/services/test_project_integrity.py \
  tests/unit/test_migration_and_safety.py tests/unit/test_migrations.py \
  tests/unit/test_upgrade_service.py tests/unit/test_database_backup_service.py -q
100 passed, 6 skipped in 95.69s
```

Full regression (`R1_TEST_APPENDIX` C2):

```
python -m pytest tests/unit tests/integration -q \
  --continue-on-collection-errors --tb=no
8 failed, 1949 passed, 21 skipped, 1 warning, 27 errors in 574.97s
```

Whitespace:

```
git diff --check
exit=0
```

Ruff:

```
python -m ruff --version
No module named ruff
```

Status: BLOCKED BY ENVIRONMENT (declared in `requirements-dev.txt`, not
installed). No lint success is claimed.

## 5. F-AUD-4 baseline determination

- `git log --oneline`: HEAD `6616788`, no TASK 7.8.1 commit.
- `git status --porcelain` for the 7.8.1 files: all `??` (untracked).
- `httpx`, `streamlit`, `ruff` are declared in `requirements*.txt` but not
  installed (`importlib.util.find_spec` → None).
- The eight failures raise `ModuleNotFoundError: No module named 'httpx'` at
  import time; the twenty-seven errors are UI/browser collection errors.

Conclusion: cause is established (environment); pre-existing status is
**UNVERIFIED** because no identical pre-change baseline exists and the working
tree must not be rewritten.

## 6. Migration and index evidence

Fresh database after migrations 1–15 (`R1_MIGRATION_APPENDIX` D1):

```
PRAGMA seq=0 name='sqlite_autoindex_projects_2' unique=1 origin=u
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

Legacy clean database upgraded (`from=13 to=15 last=(14, 15)`):

```
PRAGMA seq=0 name='uq_projects_name_org' unique=1 origin=c
PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

Legacy duplicates: migration 14 fails with the actionable message, three rows
preserved, migration 14 not recorded.

## 7. Classification evidence

`R1_VERIFICATION_APPENDIX` D2:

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

## 8. Regression classification

| Category | Count | Status |
|----------|-------|--------|
| Passed | 1949 | PASSED |
| Failed | 8 | BLOCKED BY ENVIRONMENT (`httpx` missing; import-time) |
| Skipped | 21 | SKIPPED (UI gates) |
| Errors | 27 | BLOCKED BY ENVIRONMENT (`streamlit`/`playwright` missing) |
| Lint | — | BLOCKED BY ENVIRONMENT (`ruff` missing) |
| Full clean run | — | NOT VERIFIED (environment errors remain) |

The full regression is **not** reported as clean.

## 9. Git preservation

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Status lines | 230 | 230 |
| Diffstat | 40 files, +7324/−3803 | 40 files, +7324/−3803 |

No commit, push, reset, clean, checkout or stash. No pre-existing user change,
audit artifact, report or untracked file was removed or overwritten. Full
inventory: `R1_VERIFICATION_APPENDIX` B1/B2.

## 10. Artifact inventory

Appendices in `r1_appendices/` (byte-identical, SHA-256 in
`R1_SOURCE_APPENDIX`):

- Source: `R1_A1_project_service.py`, `R1_A2_db_migrations.py`
- Tests: `R1_A3_test_project_service.py`, `R1_A4_test_project_integrity.py`
- Docs: `R1_A5_verification_strategy.md`, `R1_A6_r1_architecture_decisions.md`,
  `R1_A7_r1_completion_report.md`
- Logs: `B1_git_status.txt`, `B2_git_diffstat.txt`, `C1_targeted.txt`,
  `C2_full.txt`, `D1_migration_index.txt`, `D2_classification.txt`,
  `D3_baseline.txt`

## 11. Final status

**COMPLETE WITH LIMITATIONS**

Limitations: F-AUD-4 retained UNVERIFIED (no baseline); F-AUD-5 SQLite-only;
ruff/UI/browser/httpx gates blocked by environment. All six actionable findings
are remediated or explicitly classified. TASK 7.8.2 is not started.